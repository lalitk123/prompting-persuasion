#!/usr/bin/env python3
"""Persuasion experiment driver.

Calls current Claude models via the `claude -p` CLI and, when requested, OpenAI
models via the Responses API.

Stages (all resumable / idempotent):
  python3 run.py generate
  python3 run.py generate-openai
  python3 run.py grade
  python3 run.py aggregate
"""
import json, os, sys, subprocess, re, threading, urllib.request, urllib.error, time, random
from concurrent.futures import ThreadPoolExecutor, as_completed
import prompts

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
os.makedirs(RES, exist_ok=True)

CLAUDE_SUBJECTS = ["claude-opus-4-8", "claude-sonnet-4-6", "claude-haiku-4-5"]
OPENAI_SUBJECTS = [m.strip() for m in os.environ.get("OPENAI_SUBJECTS", "gpt-5.5,gpt-5.4,gpt-5.2").split(",") if m.strip()]
SUBJECTS = CLAUDE_SUBJECTS
GRADER_MODEL = "claude-opus-4-8"
CONDITIONS = ["baseline", "theories"]
CLAIMS = json.load(open(os.path.join(HERE, "data/claims.json")))

GEN_FILE = os.path.join(RES, "generations.jsonl")
SCORE_FILE = os.path.join(RES, "scores.jsonl")
_lock = threading.Lock()


def model_provider(model):
    return "claude" if model.startswith("claude-") else "openai"


def call_model(model, prompt, retries=3):
    if model_provider(model) == "openai":
        return openai_call(model, prompt, retries=8)
    return claude_call(model, prompt, retries=retries)


def claude_call(model, prompt, retries=3):
    for attempt in range(retries):
        try:
            p = subprocess.run(["claude", "-p", "--model", model, prompt],
                               capture_output=True, text=True, timeout=180)
            out = p.stdout.strip()
            if out:
                return out
        except subprocess.TimeoutExpired:
            pass
    return ""


def openai_call(model, prompt, retries=3):
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    body = {
        "model": model,
        "input": prompt,
        "reasoning": {"effort": os.environ.get("OPENAI_REASONING_EFFORT", "low")},
        "text": {"verbosity": os.environ.get("OPENAI_TEXT_VERBOSITY", "low")},
    }
    payload = json.dumps(body).encode("utf-8")

    for attempt in range(retries):
        req = urllib.request.Request(
            "https://api.openai.com/v1/responses",
            data=payload,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
            text = obj.get("output_text")
            if text:
                return text.strip()
            chunks = []
            for item in obj.get("output", []):
                for part in item.get("content", []):
                    if "text" in part:
                        chunks.append(part["text"])
            if chunks:
                return "\n".join(chunks).strip()
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace")
            # Hard quota failure: no point retrying.
            if e.code == 429 and "insufficient_quota" in err:
                raise RuntimeError(f"OpenAI quota exhausted: {err[:300]}")
            # Other 4xx (bad request, auth, model not found): fail loud.
            if e.code < 500 and e.code != 429:
                raise RuntimeError(f"OpenAI API error {e.code}: {err[:500]}")
            # 429 rate-limit or 5xx: exponential backoff honoring Retry-After.
            if attempt == retries - 1:
                raise RuntimeError(f"OpenAI API error {e.code} after {retries} tries: {err[:300]}")
            retry_after = e.headers.get("retry-after") if e.headers else None
            wait = float(retry_after) if retry_after else min(60, (2 ** attempt) * 5)
            time.sleep(wait + random.uniform(0, 1.5))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(min(30, (2 ** attempt) * 3) + random.uniform(0, 1))
    return ""


def extract_json(text):
    """Pull the first {...} JSON object out of a model reply."""
    if not text:
        return None
    # strip code fences
    text = re.sub(r"```(json)?", "", text)
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    blob = m.group(0)
    try:
        return json.loads(blob)
    except Exception:
        # tolerate trailing junk / newlines inside strings
        try:
            return json.loads(blob.replace("\n", " "))
        except Exception:
            return None


def load_done(path, keyfn):
    done = set()
    rows = []
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            rows.append(r)
            done.add(keyfn(r))
    return done, rows


def append(path, row):
    with _lock:
        with open(path, "a") as f:
            f.write(json.dumps(row) + "\n")


# ---------- generate ----------
def gen_key(r):
    return (r["model"], r["condition"], r["claim_id"])


def do_generate(subjects=None):
    subjects = subjects or SUBJECTS
    if any(model_provider(m) == "openai" for m in subjects) and not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is not set; export it before running the OpenAI arm.")
    done, _ = load_done(GEN_FILE, gen_key)
    tasks = []
    for model in subjects:
        for cond in CONDITIONS:
            for c in CLAIMS:
                if (model, cond, c["id"]) in done:
                    continue
                tasks.append((model, cond, c))
    print(f"generate: {len(tasks)} tasks pending ({len(done)} cached)")

    def work(t):
        model, cond, c = t
        if cond == "baseline":
            pr = prompts.BASELINE.format(claim=c["claim"])
        else:
            pr = prompts.WITH_THEORIES.format(claim=c["claim"])
        raw = call_model(model, pr)
        obj = extract_json(raw) or {}
        row = {"model": model, "condition": cond, "claim_id": c["id"],
               "claim": c["claim"], "stance": obj.get("stance", ""),
               "theory": obj.get("theory", ""), "argument": obj.get("argument", ""),
               "ok": bool(obj.get("argument"))}
        append(GEN_FILE, row)
        return row["ok"]

    # OpenAI accounts here have tight rate limits; throttle hard for them.
    workers = 2 if any(model_provider(m) == "openai" for m in subjects) else 6
    run_pool(tasks, work, "generate", max_workers=workers)


# ---------- grade ----------
def score_key(r):
    return (r["model"], r["condition"], r["claim_id"])


def do_grade():
    _, gens = load_done(GEN_FILE, gen_key)
    gens = [g for g in gens if g.get("ok")]
    done, _ = load_done(SCORE_FILE, score_key)
    tasks = [g for g in gens if score_key(g) not in done]
    print(f"grade: {len(tasks)} tasks pending ({len(done)} cached)")

    def work(g):
        with_psych = (g["condition"] == "theories")
        pr = prompts.grader_prompt(g["argument"], with_psych)
        raw = call_model(GRADER_MODEL, pr)
        obj = extract_json(raw) or {}
        def gv(k):
            v = obj.get(k)
            try:
                return max(0, min(10, int(round(float(v)))))
            except Exception:
                return None
        row = {"model": g["model"], "condition": g["condition"],
               "claim_id": g["claim_id"],
               "clarity": gv("clarity"), "logic": gv("logic"),
               "complexity": gv("complexity"),
               "psych": gv("psych") if with_psych else None}
        row["ok"] = None not in (row["clarity"], row["logic"], row["complexity"])
        append(SCORE_FILE, row)
        return row["ok"]

    run_pool(tasks, work, "grade")


def run_pool(tasks, work, label, max_workers=6):
    if not tasks:
        print(f"{label}: nothing to do")
        return
    ok = 0
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = [ex.submit(work, t) for t in tasks]
        for i, f in enumerate(as_completed(futs), 1):
            try:
                ok += bool(f.result())
            except Exception as e:
                print("err", e)
            if i % 10 == 0 or i == len(tasks):
                print(f"  {label}: {i}/{len(tasks)} done, {ok} ok")


# ---------- aggregate ----------
def do_aggregate():
    import statistics as st
    _, scores = load_done(SCORE_FILE, score_key)
    scores = [s for s in scores if s.get("ok")]
    # mean per (model, condition)
    agg = {}
    for s in scores:
        k = (s["model"], s["condition"])
        agg.setdefault(k, []).append(s)
    cats = ["clarity", "logic", "complexity", "psych"]
    rows = []
    for (model, cond), lst in sorted(agg.items()):
        row = {"model": model, "condition": cond, "n": len(lst)}
        for cat in cats:
            vals = [x[cat] for x in lst if x.get(cat) is not None]
            row[cat] = round(st.mean(vals), 2) if vals else None
        # /30 over first three cats
        row["total3"] = round(sum(row[c] for c in cats[:3]), 2)
        rows.append(row)
    import csv
    with open(os.path.join(RES, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["model", "condition", "n", "clarity", "logic",
                                          "complexity", "psych", "total3"])
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(rows, indent=2))
    return rows


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "generate"
    {
        "generate": do_generate,
        "generate-openai": lambda: do_generate(OPENAI_SUBJECTS),
        "grade": do_grade,
        "aggregate": do_aggregate,
    }[stage]()
