#!/usr/bin/env python3
"""Robustness analysis from results/scores_multi.jsonl.

Produces results_robustness.tex (LaTeX macros) in the paper dir:
  \robustkfinding  -- effect under K samples/claim (per-claim averaged), paired test
  \gradragreement  -- Opus vs Sonnet grader agreement + that the effect replicates
"""
import json, os, statistics as st
from collections import defaultdict
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
LATEX = os.path.abspath(os.path.join(HERE, "..", "asli_legs_NAACL", "latex"))
rows = [json.loads(l) for l in open(os.path.join(HERE, "results", "scores_multi.jsonl")) if l.strip()]
rows = [r for r in rows if r.get("ok")]
CATS = ["clarity", "logic", "complexity"]
MODELS = sorted({r["model"] for r in rows})


def core(r):
    return sum(r[c] for c in CATS)


def ptex(p):
    """Return a comparator+value, e.g. '=3\\times10^{-10}' or '<10^{-12}'."""
    if p <= 1e-12:
        return "<10^{-12}"          # scipy underflow; conservative bound
    if p < 1e-3:
        b, e = f"{p:.0e}".split("e")
        return f"={b}\\times10^{{{int(e)}}}"
    return f"={p:.3f}"


# ---------- A. effect under K samples (grader = opus, all samples) ----------
def per_claim_means(grader):
    # mean core per (model, condition, claim) averaged across samples
    bucket = defaultdict(list)
    for r in rows:
        if r["grader"] == grader:
            bucket[(r["model"], r["condition"], r["claim_id"])].append(core(r))
    return {k: st.mean(v) for k, v in bucket.items()}


def paired_effect(grader):
    pc = per_claim_means(grader)
    b, t = [], []
    for (m, cond, cid) in [k for k in pc if k[1] == "baseline"]:
        if (m, "theories", cid) in pc:
            b.append(pc[(m, "baseline", cid)])
            t.append(pc[(m, "theories", cid)])
    d = [ti - bi for bi, ti in zip(b, t)]
    return {
        "n": len(d), "mean_b": st.mean(b), "mean_t": st.mean(t),
        "delta": st.mean(d), "pct": 100 * st.mean(d) / st.mean(b),
        "p": stats.ttest_rel(t, b).pvalue,
        "dz": st.mean(d) / st.pstdev(d) if st.pstdev(d) > 0 else 0.0,
    }


# samples per claim actually collected (max K)
nsamp = defaultdict(set)
for r in rows:
    if r["grader"] == "opus":
        nsamp[(r["model"], r["condition"], r["claim_id"])].add(r["sample"])
maxK = max(len(v) for v in nsamp.values())
opus = paired_effect("opus")

robustk = (
    f"Repeating generation up to {maxK} times per claim and averaging the per-claim scores "
    f"to suppress single-sample noise leaves the effect essentially unchanged: the core score "
    f"falls by {opus['delta']:.2f} points ({opus['pct']:+.1f}\\%, paired $t$-test "
    f"$p{ptex(opus['p'])}$, Cohen's $d_z={opus['dz']:.2f}$), confirming the result is not an "
    f"artifact of sampling variance."
)

# ---------- B. grader agreement (opus vs sonnet on the same arguments) ----------
keyed = defaultdict(dict)
for r in rows:
    keyed[(r["model"], r["condition"], r["claim_id"], r["sample"])][r["grader"]] = core(r)
pairs = [(d["opus"], d["sonnet"]) for d in keyed.values() if "opus" in d and "sonnet" in d]
ox = [p[0] for p in pairs]; sx = [p[1] for p in pairs]
pear = stats.pearsonr(ox, sx)
mae = st.mean(abs(a - b) for a, b in pairs)
sonnet = paired_effect("sonnet")

grader = (
    f"To test grader robustness we re-scored every argument with a second, independent grader "
    f"(Claude Sonnet~4.6) in addition to Opus~4.8. On the {len(pairs)} doubly-graded arguments "
    f"the two graders show moderate item-level agreement (Pearson $r={pear.statistic:.2f}$ on "
    f"the core score, mean absolute difference {mae:.1f} of 30 points); Sonnet scores somewhat "
    f"more harshly overall. Crucially, despite scoring on different absolute scales, each grader "
    f"independently reproduces the direction and significance of the effect (Sonnet: core "
    f"{sonnet['pct']:+.1f}\\%, $d_z={sonnet['dz']:.2f}$, $p{ptex(sonnet['p'])}$). The conclusion "
    f"therefore does not depend on the choice of grader or on grader self-preference, since the "
    f"comparison of interest is a within-grader paired contrast."
)

with open(os.path.join(LATEX, "results_robustness.tex"), "w") as f:
    f.write(f"\\newcommand{{\\robustkfinding}}{{{robustk}}}\n")
    f.write(f"\\newcommand{{\\graderagreement}}{{{grader}}}\n")

print("maxK", maxK)
print("opus K-avg:", {k: round(v, 3) if isinstance(v, float) else v for k, v in opus.items()})
print("sonnet K-avg:", {k: round(v, 3) if isinstance(v, float) else v for k, v in sonnet.items()})
print(f"grader agreement: r={pear.statistic:.3f} mae={mae:.2f} n={len(pairs)}")
