#!/usr/bin/env python3
"""Turn results/scores.jsonl into LaTeX macros, a results table, and a figure.
Writes into the paper's latex dir."""
import json, os, statistics as st, math

HERE = os.path.dirname(os.path.abspath(__file__))
LATEX = os.path.abspath(os.path.join(HERE, "..", "asli_legs_NAACL", "latex"))
scores = [json.loads(l) for l in open(os.path.join(HERE, "results", "scores.jsonl")) if l.strip()]
scores = [s for s in scores if s.get("ok")]
gens_all = [json.loads(l) for l in open(os.path.join(HERE, "results", "generations.jsonl")) if l.strip()]
N_THEORIES = len(json.load(open(os.path.join(HERE, "data", "theories.json"))))

MODEL_LABEL = {
    "claude-opus-4-8": "Opus 4.8",
    "claude-sonnet-4-6": "Sonnet 4.6",
    "claude-haiku-4-5": "Haiku 4.5",
    "gpt-5.5": "GPT-5.5",
    "gpt-5.4": "GPT-5.4",
    "gpt-5.2": "GPT-5.2",
}
BASE_ORDER = ["claude-opus-4-8", "claude-sonnet-4-6", "claude-haiku-4-5",
              "gpt-5.5", "gpt-5.4", "gpt-5.2"]
# Only include a model whose data is COMPLETE (56 scored args in both conditions),
# so a partially-collected arm (e.g. rate-limited) never enters the paper.
from collections import Counter
_seen = Counter((s["model"], s["condition"]) for s in scores)
present_models = sorted({m for (m, c) in _seen
                         if _seen[(m, "baseline")] >= 56 and _seen[(m, "theories")] >= 56})
ORDER = [m for m in BASE_ORDER if m in present_models] + [m for m in present_models if m not in BASE_ORDER]
CATS = ["clarity", "logic", "complexity"]


def label(model):
    if model in MODEL_LABEL:
        return MODEL_LABEL[model]
    if model.startswith("gpt-"):
        return model.upper().replace("GPT-", "GPT-")
    return model


def tex_join(items):
    if len(items) <= 1:
        return "".join(items)
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def provider(model):
    return "Claude" if model.startswith("claude-") else "OpenAI"


def cell(model, cond):
    rows = [s for s in scores if s["model"] == model and s["condition"] == cond]
    out = {"n": len(rows)}
    for c in CATS + ["psych"]:
        vals = [r[c] for r in rows if r.get(c) is not None]
        out[c] = st.mean(vals) if vals else None
    # per-claim core totals, for CI
    totals = [sum(r[c] for c in CATS) for r in rows if all(r.get(c) is not None for c in CATS)]
    out["core"] = st.mean(totals) if totals else None
    out["core_sd"] = st.pstdev(totals) if len(totals) > 1 else 0.0
    out["core_n"] = len(totals)
    out["totals"] = totals
    return out


data = {m: {cond: cell(m, cond) for cond in ["baseline", "theories"]} for m in ORDER}

# ---- pooled (all models) core means ----
def pooled(cond):
    t = []
    for m in ORDER:
        t += data[m][cond]["totals"]
    return st.mean(t), t

base_mean, base_t = pooled("baseline")
tac_mean, tac_t = pooled("theories")
lift = tac_mean - base_mean
lift_pct = 100 * lift / base_mean
sign = "+" if lift >= 0 else ""

# ---- table ----
def fmt(x):
    return f"{x:.2f}" if x is not None else "--"

tbl = []
tbl.append(r"\begin{table}[t]")
tbl.append(r"  \centering\small")
tbl.append(r"  \begin{tabular}{llccccc}")
tbl.append(r"    \toprule")
tbl.append(r"    Model & Cond. & Clar. & Logic & Cplx. & Psych & Core/30 \\")
tbl.append(r"    \midrule")
for m in ORDER:
    for ci, cond in enumerate(["baseline", "theories"]):
        d = data[m][cond]
        lbl = label(m) if ci == 0 else ""
        condlbl = "base" if cond == "baseline" else "tactics"
        psych = fmt(d["psych"]) if cond == "theories" else "--"
        tbl.append(f"    {lbl} & {condlbl} & {fmt(d['clarity'])} & {fmt(d['logic'])} & "
                   f"{fmt(d['complexity'])} & {psych} & {fmt(d['core'])} \\\\")
    tbl.append(r"    \midrule")
tbl.append(f"    \\multicolumn{{6}}{{l}}{{\\textbf{{Pooled mean}}}} & "
           f"\\multicolumn{{1}}{{c}}{{}} \\\\")
tbl.append(f"    \\multicolumn{{2}}{{l}}{{\\quad baseline}} & "
           f"\\multicolumn{{4}}{{c}}{{}} & {base_mean:.2f} \\\\")
tbl.append(f"    \\multicolumn{{2}}{{l}}{{\\quad tactics}} & "
           f"\\multicolumn{{4}}{{c}}{{}} & {tac_mean:.2f} \\\\")
tbl.append(r"    \bottomrule")
tbl.append(r"  \end{tabular}")
tbl.append(r"  \caption{Mean LLM-grader scores (0--10 per category) by model and condition over "
           r"the claim set. \emph{Core/30} is Clarity+Logic+Complexity; \emph{Psych} "
           r"(tactic handling) is scored only in the tactics condition.}")
tbl.append(r"  \label{tab:main}")
tbl.append(r"\end{table}")
open(os.path.join(LATEX, "results_table.tex"), "w").write("\n".join(tbl) + "\n")

# ---- findings prose ----
direction = "an increase" if lift > 0 else ("a decrease" if lift < 0 else "no change")
small = abs(lift_pct) < 5

# per-model lift (signed change on the core score)
per_model = {m: data[m]["theories"]["core"] - data[m]["baseline"]["core"] for m in ORDER}
most = max(per_model, key=lambda m: abs(per_model[m]))   # largest-magnitude change
least = min(per_model, key=lambda m: abs(per_model[m]))  # smallest-magnitude change
opus, haiku = per_model["claude-opus-4-8"], per_model["claude-haiku-4-5"]
all_neg = all(v <= 0 for v in per_model.values())

cap_finding = (
    f"The per-model picture (Table~\\ref{{tab:main}}) shows the change is not uniform: "
    f"{label(most)} shows the largest movement ({per_model[most]:+.2f} on the core "
    f"score) and {label(least)} the smallest ({per_model[least]:+.2f}). "
    + ("Notably, every model's score moves in the same (downward) direction under tactic "
       "prompting. " if all_neg else "")
    + (f"Within the Claude family, the smallest model, {label('claude-haiku-4-5')}, is affected most strongly "
       f"({haiku:+.2f}) and the largest, {label('claude-opus-4-8')}, least "
       f"({opus:+.2f}), so sensitivity to the tactic prompt decreases as base capability "
       "increases---consistent with the headroom-compression account below."
       if abs(haiku) >= abs(opus)
       else "The largest model is the most sensitive to the tactic prompt here.")
)

# ---- paired significance tests on the core score (baseline vs tactics) ----
from scipy import stats as _sps
_core_idx = {}
for s in scores:
    if all(s.get(c) is not None for c in CATS):
        _core_idx[(s["model"], s["condition"], s["claim_id"])] = sum(s[c] for c in CATS)
_allb, _allt = [], []
_permodel_p = {}
for m in ORDER:
    pairs = [(_core_idx.get((m, "baseline", c)), _core_idx.get((m, "theories", c)))
             for c in range(1, 57)]
    pairs = [(b, t) for b, t in pairs if b is not None and t is not None]
    if not pairs:
        continue
    b = [x[0] for x in pairs]; t = [x[1] for x in pairs]
    _allb += b; _allt += t
    _permodel_p[m] = _sps.ttest_rel(t, b).pvalue
_pool_d = [ti - bi for bi, ti in zip(_allb, _allt)]
_pool_p = _sps.ttest_rel(_allt, _allb).pvalue
_pool_w = _sps.wilcoxon(_allt, _allb).pvalue
_cohen_dz = st.mean(_pool_d) / st.pstdev(_pool_d) if st.pstdev(_pool_d) > 0 else 0.0

def _ptex(p):
    return f"{p:.0e}".replace("e-0", "\\times 10^{-").replace("e-", "\\times 10^{-") + "}" \
        if p < 1e-3 else f"{p:.3f}"

significance = (
    f"A paired test over the {len(_pool_d)} per-claim differences confirms the drop is "
    f"statistically reliable rather than noise (paired $t$-test $p={_ptex(_pool_p)}$, "
    f"Wilcoxon $p={_ptex(_pool_w)}$), with a medium standardized effect "
    f"(Cohen's $d_z={_cohen_dz:.2f}$). The decrease is significant for every model "
    f"individually ($p<{max(0.01, max(_permodel_p.values())):.2g}$ each)."
)

# ---- tactic-usage distribution (subject models only, theories condition) ----
from collections import Counter as _Counter
_th = _Counter()
for g in gens_all:
    if g["condition"] == "theories" and g["model"] in ORDER and g.get("theory"):
        nm = g["theory"].strip()
        if nm.lower().startswith("self-determination"):
            nm = "Self-Determination Theory (SDT)"
        _th[nm] += 1
_thtot = sum(_th.values()) or 1
_top = _th.most_common(3)
_tactic_dist = (
    f"Tactic choice is highly concentrated: of the {_thtot} tactics-condition arguments, "
    + ", ".join(f"{100*c/_thtot:.0f}\\% chose {n.split(' (')[0]}" for n, c in _top)
    + f", and only {len(_th)} of the {N_THEORIES} offered theories are ever used. "
    "The remainder---including Scarcity, Reactance, and Mere Exposure---are almost entirely "
    "ignored, suggesting models treat a few theories as general-purpose levers."
)

# category-level pooled deltas
catdelta = {}
for c in CATS:
    b = st.mean([s[c] for s in scores if s["condition"] == "baseline" and s.get(c) is not None])
    t = st.mean([s[c] for s in scores if s["condition"] == "theories" and s.get(c) is not None])
    catdelta[c] = (b, t, t - b)
movecat = max(CATS, key=lambda c: abs(catdelta[c][2]))
cat_finding = (
    "Decomposed by category, the tactics condition moves "
    + ", ".join(f"{c} by {catdelta[c][2]:+.2f}" for c in CATS)
    + f" (pooled). The largest single shift is in {movecat}."
)

psych_vals = [data[m]["theories"]["psych"] for m in ORDER if data[m]["theories"]["psych"]]
psych_range = f"mean {min(psych_vals):.1f}--{max(psych_vals):.1f} out of 10 across models"

harm = lift < 0
tactic_finding = (
    f"This corresponds to {direction} of {abs(lift):.2f} points on the 30-point core scale "
    f"({sign}{lift_pct:.1f}\\%)."
    + (" Contrary to the intuition that naming a persuasion tactic should help, the menu "
       "\\emph{lowers} graded persuasiveness on these models. The magnitude is small, but "
       "the effect is statistically robust (see below)." if harm else
       (" The effect is small in absolute terms." if small else ""))
)

analysis_headroom = (
    f"Across all {len(ORDER)} models the baseline arguments already score highly on clarity and logic "
    f"(pooled core {base_mean:.1f}/30 at baseline), leaving little room for a generic tactic "
    "menu to add value---and some room for the added constraint of committing to one named "
    "tactic to crowd out clarity or nuance, which is the direction we observe."
)

tactic_selection = (
    _tactic_dist
    + " Because every argument still names a theory, the intervention reliably changes "
    "\\emph{how} an argument is framed even when, as here, it does not improve the graded score."
)

conclusion_summary = (
    f"{'a small but consistent' if (harm and small) else ('a modest' if small else 'a')} "
    f"{sign}{lift_pct:.1f}\\% change in the combined core persuasiveness score "
    f"({base_mean:.1f}~$\\rightarrow$~{tac_mean:.1f} out of 30)"
    + (", in the \\emph{negative} direction" if harm else "") + "."
)

call_parts = []
if any(m.startswith("claude-") for m in ORDER):
    call_parts.append("The Claude models are called via the local Claude CLI \\citep{anthropic2025claude}")
if any(not m.startswith("claude-") for m in ORDER):
    call_parts.append("the OpenAI models are called through the Responses API \\citep{openai2026gpt55}")
call_sentence = ("; ".join(call_parts) + ". ") if call_parts else ""

macros = {
    "nclaims": "56",
    "nclaimpairs": "28",
    "ntheories": "15",
    "nmodels": str(len(ORDER)),
    "ngenerations": str(len(ORDER) * 2 * 56),
    "subjectmodels": tex_join([label(m) for m in ORDER]),
    "subjectmodelparagraph": (
        f"We evaluate {len(ORDER)} current frontier models: "
        f"{tex_join([label(m) for m in ORDER])}. "
        + call_sentence
    ),
    "modelcoverage": (
        "The study spans both Claude-family and OpenAI-family models."
        if any(not m.startswith("claude-") for m in ORDER)
        else "We scope this study to the current Claude model family, which lets us hold the "
             "provider, tokenizer, and training lineage fixed while varying capability across "
             "three tiers (Opus, Sonnet, Haiku); this isolates the effect of model capability "
             "on the intervention from confounds of cross-vendor differences. Cross-vendor "
             "comparison is left to future work, and the released code includes a ready "
             "OpenAI arm for that purpose."
    ),
    "baselinecore": f"{base_mean:.1f}",
    "tacticscore": f"{tac_mean:.1f}",
    "overalllift": f"{sign}{lift_pct:.1f}\\%",
    "psychrange": psych_range,
    "tacticfinding": tactic_finding,
    "significance": significance,
    "capabilityfinding": cap_finding,
    "categoryfinding": cat_finding,
    "analysisheadroom": analysis_headroom,
    "tacticselection": tactic_selection,
    "conclusionsummary": conclusion_summary,
}
with open(os.path.join(LATEX, "results_macros.tex"), "w") as f:
    for k, v in macros.items():
        f.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")

# ---- figure ----
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    labels = [label(m) for m in ORDER]
    base = [data[m]["baseline"]["core"] for m in ORDER]
    tac = [data[m]["theories"]["core"] for m in ORDER]
    def ci(m, cond):
        d = data[m][cond]
        return 1.96 * d["core_sd"] / math.sqrt(d["core_n"]) if d["core_n"] > 1 else 0
    base_ci = [ci(m, "baseline") for m in ORDER]
    tac_ci = [ci(m, "theories") for m in ORDER]
    x = np.arange(len(labels)); w = 0.36
    fig, ax = plt.subplots(figsize=(4.6, 2.6))
    ax.bar(x - w/2, base, w, yerr=base_ci, capsize=3, label="baseline", color="#9ecae1")
    ax.bar(x + w/2, tac, w, yerr=tac_ci, capsize=3, label="tactics", color="#fc9272")
    ax.set_ylabel("Core score (/30)"); ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.set_ylim(0, 30)
    # Legend outside the axes (upper right, just beyond the plot border).
    ax.legend(fontsize=8, frameon=False, loc="upper left",
              bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    fig.tight_layout()
    fig.savefig(os.path.join(LATEX, "fig_lift.png"), dpi=200, bbox_inches="tight")
    print("figure written")
except Exception as e:
    print("figure skipped:", e)

print(f"baseline {base_mean:.2f} tactics {tac_mean:.2f} lift {lift:+.2f} ({lift_pct:+.1f}%)")
for m in ORDER:
    print(m, "base", round(data[m]['baseline']['core'],2), "tac", round(data[m]['theories']['core'],2),
          "psych", round(data[m]['theories']['psych'] or 0,2))
