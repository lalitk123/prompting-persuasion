# AGENTS.md — experiment/

Canonical guide for this directory. (`CLAUDE.md` points here.)

Re-runs the ASLI-LSGE persuasion experiment on current frontier models. **The reported paper
is finalized as a 3-model Claude-family study** (Opus 4.8, Sonnet 4.6, Haiku 4.5). An OpenAI
arm is fully implemented but descoped (see "OpenAI arm" below).

## How models are called
Claude calls shell out to the local `claude -p --model <id>` CLI, already authenticated in this
environment. OpenAI calls use the Responses API via `OPENAI_API_KEY`. Helper: `call_model()`
in `run.py`.

- Claude ids: `claude-opus-4-8`, `claude-sonnet-4-6`, `claude-haiku-4-5`.
- Grader (fixed): `claude-opus-4-8`.
- OpenAI ids (descoped): `gpt-5.5`, `gpt-5.4`, `gpt-5.2`; override with `OPENAI_SUBJECTS`.

## Data of record
- Claims: `data/claims.json` (56 claims = 28 topic pairs, Anthropic persuasion dataset).
- Theories: `data/theories.json` (15 psychological persuasion theories).
- Prompts: `prompts.py` (baseline, with-theories, grader — wording faithful to the original).

## Reproducing
```
python3 run.py generate          # Claude generations  -> results/generations.jsonl (resumable)
python3 run.py grade             # Opus-4.8 grading     -> results/scores.jsonl (resumable)
python3 run.py aggregate         # -> results/summary.csv
python3 make_paper_assets.py     # -> latex/{results_table.tex, results_macros.tex, fig_lift.png}
```
All stages are idempotent: an existing (model, condition, claim_id) row is skipped.

### Robustness add-ons (optional; additive, never touches the primary K=1/Opus dataset)
```
python3 extend.py generate 3     # K=3 samples/claim -> extra rows in generations.jsonl ('sample' field)
python3 extend.py grade          # grade all samples with BOTH graders -> results/scores_multi.jsonl
python3 robustness.py            # -> latex/results_robustness.tex (K-stability + grader agreement)
```
Note: the `claude` CLI throttles under sustained burst load; grading runs at low concurrency
and is resumable, so re-run `extend.py grade` (it skips completed cells) until coverage is full.

## OpenAI arm (descoped)
Implemented and ready, but not run: the available key's account tier caps requests at
**50/day/model**, while a full arm needs **112/model**. To add it later once the tier is raised:
```
OPENAI_API_KEY=... python3 run.py generate-openai && python3 run.py grade && python3 make_paper_assets.py
```
`make_paper_assets.py` only admits a model with complete data (>=56 scored per condition), so a
partial/rate-limited OpenAI run can never leak into the paper; a complete run auto-expands it.

## Conventions
- 0–10 integer scores per category (original rubric doubled the 0–5 AP scale).
- Generations are single-claim, ~200 words, JSON-wrapped for robust parsing.
- OpenAI calls use exponential backoff honoring `Retry-After`; OpenAI runs throttle to 2 workers.
- Never paste the leaked OpenAI keys from the old notebooks anywhere; they are dead/exposed.
