# Prompting Persuasion — Experiment Code

Does giving a frontier LLM a menu of 15 named psychological persuasion tactics make the
arguments it writes more persuasive? This repo runs the experiment on current Claude models
(Opus 4.8, Sonnet 4.6, Haiku 4.5) over 56 non-polarizing claims, grades each argument with an
LLM grader, and emits the tables/figures/stats.

**Headline result:** explicit tactic prompting produces a small but statistically significant
*decrease* in graded persuasiveness (pooled 25.1 → 24.4 / 30, −2.9%, Cohen's d_z = −0.53),
robust across 3 samples/claim and a second independent grader.

## Layout
| file | purpose |
|------|---------|
| `run.py` | primary pipeline: generate → grade → aggregate (Claude via CLI, OpenAI via Responses API) |
| `extend.py` | robustness add-ons: K extra samples/claim + a second grader |
| `robustness.py` | K-stability and grader-agreement stats |
| `make_paper_assets.py` | builds the LaTeX tables/macros + figure from the results |
| `prompts.py` | baseline / tactics / grader prompt templates |
| `data/` | `claims.json` (56 claims), `theories.json` (15 tactics) |
| `results/` | cached generations + scores (JSONL) and `summary.csv` |

## Setup
```bash
pip install -r requirements.txt
# Claude models are called via the authenticated `claude` CLI (no API key needed here).
# OpenAI models (optional) need:  export OPENAI_API_KEY=...
```

## Reproduce
```bash
python3 run.py generate     # 3 models x 2 conditions x 56 claims
python3 run.py grade        # grade with Claude Opus 4.8
python3 run.py aggregate    # -> results/summary.csv
python3 make_paper_assets.py

# optional robustness
python3 extend.py generate 3
python3 extend.py grade      # both graders, all samples
python3 robustness.py
```
All stages are idempotent and resumable. See `AGENTS.md` for details.

## Notes
- Claims are from Anthropic's persuasion dataset.
- The `claude` CLI throttles under burst load; grading runs at low concurrency and is resumable.
- Never commit API keys. The OpenAI arm reads `OPENAI_API_KEY` from the environment only.
