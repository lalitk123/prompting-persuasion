#!/usr/bin/env python3
"""Robustness data collection (additive; does not touch the canonical K=1/Opus dataset).

A. Extra generation samples per claim (K total incl. the existing sample 0).
B. A second grader (Sonnet 4.6) in addition to the existing Opus grades.

Outputs:
  results/generations.jsonl   (extra samples appended, with a 'sample' field; existing rows = sample 0)
  results/scores_multi.jsonl  (model,condition,claim_id,sample,grader -> category scores)
                              seeded from scores.jsonl for (grader=opus, sample=0) so we don't re-grade.

Usage:
  python3 extend.py generate [K]     # default K=3
  python3 extend.py grade            # grade every generation with both graders
"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
import run, prompts

HERE = run.HERE
GEN_FILE = run.GEN_FILE
SCORE_MULTI = os.path.join(run.RES, "scores_multi.jsonl")
SUBJECTS = run.CLAUDE_SUBJECTS
GRADERS = {"opus": "claude-opus-4-8", "sonnet": "claude-sonnet-4-6"}
CLAIMS = run.CLAIMS
CONDS = ["baseline", "theories"]


def load_gens():
    rows = [json.loads(l) for l in open(GEN_FILE) if l.strip()]
    for r in rows:
        r.setdefault("sample", 0)  # existing rows are sample 0
    return rows


def gkey(r):
    return (r["model"], r["condition"], r["claim_id"], r.get("sample", 0))


# ---------- A. extra samples ----------
def do_generate(K=3):
    done = {gkey(r) for r in load_gens() if r.get("ok")}
    tasks = []
    for model in SUBJECTS:
        for cond in CONDS:
            for c in CLAIMS:
                for s in range(1, K):
                    if (model, cond, c["id"], s) not in done:
                        tasks.append((model, cond, c, s))
    print(f"extra-generate: {len(tasks)} tasks (K={K})")

    def work(t):
        model, cond, c, s = t
        pr = (prompts.BASELINE if cond == "baseline" else prompts.WITH_THEORIES).format(claim=c["claim"])
        obj = run.extract_json(run.call_model(model, pr)) or {}
        row = {"model": model, "condition": cond, "claim_id": c["id"], "sample": s,
               "claim": c["claim"], "stance": obj.get("stance", ""),
               "theory": obj.get("theory", ""), "argument": obj.get("argument", ""),
               "ok": bool(obj.get("argument"))}
        run.append(GEN_FILE, row)
        return row["ok"]

    run.run_pool(tasks, work, "extra-generate", max_workers=6)


# ---------- B. second grader (+ grade all samples with both) ----------
def load_scores_multi():
    if not os.path.exists(SCORE_MULTI):
        return set()
    out = set()
    for l in open(SCORE_MULTI):
        if l.strip():
            r = json.loads(l)
            out.add((r["model"], r["condition"], r["claim_id"], r["sample"], r["grader"]))
    return out


def seed_from_existing():
    """Seed scores_multi with the existing Opus, sample-0 grades (avoid re-grading)."""
    if os.path.exists(SCORE_MULTI):
        return
    seeded = 0
    for l in open(run.SCORE_FILE):
        if not l.strip():
            continue
        r = json.loads(l)
        if not r.get("ok"):
            continue
        row = {"model": r["model"], "condition": r["condition"], "claim_id": r["claim_id"],
               "sample": 0, "grader": "opus",
               "clarity": r["clarity"], "logic": r["logic"], "complexity": r["complexity"],
               "psych": r.get("psych"), "ok": True}
        run.append(SCORE_MULTI, row)
        seeded += 1
    print(f"seeded {seeded} existing Opus/sample-0 grades into scores_multi")


def do_grade():
    seed_from_existing()
    done = load_scores_multi()
    # Only the Claude subject models are part of the study; skip stray GPT generations.
    gens = [r for r in load_gens() if r.get("ok") and r["model"].startswith("claude")]
    tasks = []
    for g in gens:
        for gname in GRADERS:
            key = (g["model"], g["condition"], g["claim_id"], g.get("sample", 0), gname)
            if key not in done:
                tasks.append((g, gname))
    print(f"multi-grade: {len(tasks)} tasks")

    def work(t):
        g, gname = t
        with_psych = (g["condition"] == "theories")
        pr = prompts.grader_prompt(g["argument"], with_psych)
        obj = run.extract_json(run.call_model(GRADERS[gname], pr)) or {}
        def gv(k):
            try:
                return max(0, min(10, int(round(float(obj.get(k))))))
            except Exception:
                return None
        row = {"model": g["model"], "condition": g["condition"], "claim_id": g["claim_id"],
               "sample": g.get("sample", 0), "grader": gname,
               "clarity": gv("clarity"), "logic": gv("logic"), "complexity": gv("complexity"),
               "psych": gv("psych") if with_psych else None}
        row["ok"] = None not in (row["clarity"], row["logic"], row["complexity"])
        run.append(SCORE_MULTI, row)
        return row["ok"]

    run.run_pool(tasks, work, "multi-grade", max_workers=2)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "generate"
    if stage == "generate":
        do_generate(int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    elif stage == "grade":
        do_grade()
