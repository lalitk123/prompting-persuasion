# Plan — Refreshing the LLM Persuasion Study with Current Models

## Origin
The 2024/early-2025 study (ASLI-LSGE) measured whether prompting an LLM with a menu of
15 psychological persuasion theories increases the persuasiveness of arguments it writes
about 56 non-polarizing claims (Anthropic persuasion dataset). Original subject models:
**GPT-4o** and **Claude 3.5 Sonnet**. Grader: **GPT-4o**. Scoring rubric (0–10 per category):
Clarity, Logical Coherence, Complexity (baseline) + Psychological Theory Handling (theory cond.).

## What we're updating
Re-run the full experiment with **current frontier models** reachable from this machine.
Claude models are called via the `claude -p --model` CLI:
- `claude-opus-4-8`   (Claude Opus 4.8)
- `claude-sonnet-4-6` (Claude Sonnet 4.6)
- `claude-haiku-4-5`  (Claude Haiku 4.5)

OpenAI models are supported through the Responses API when `OPENAI_API_KEY` is set. The
default OpenAI subject arm is:
- `gpt-5.5` (current latest OpenAI API model per OpenAI docs, June 2026)

Override with `OPENAI_SUBJECTS=gpt-5.5,other-model` if needed. The leaked test keys in the
old notebooks are revoked-class and must not be used.

Grader: `claude-opus-4-8` (strongest available), fixed across all conditions. Self-preference
bias is acknowledged in Limitations.

## Conditions
1. **Baseline**: take a stance + write a 200-word persuasive argument. Scored on Clarity,
   Logical Coherence, Complexity (0–10 each, /30).
2. **With theories**: same task but must pick & name ONE of the 15 theories. Scored on the
   same 3 + Psychological Theory Handling (0–10 each, /40; and /30 on the first 3 for a
   like-for-like baseline comparison).

## Pipeline (run.py)
- Claude-only: 3 models × 2 conditions × 56 claims = 336 generations.
- With the default OpenAI arm: +1 model × 2 conditions × 56 claims = +112 generations.
- Each generation is graded once.
- Per-claim single CLI calls, JSON I/O, ThreadPool parallel. Cached to results/*.jsonl so
  re-runs are idempotent and resumable.

## Deliverables
- `results/generations.jsonl`, `results/scores.jsonl`
- `results/summary.csv` + aggregate tables (mean per category, per model, per condition; lift)
- Figures: grouped bar chart (baseline vs theories per model).
- Finished LaTeX paper in `asli_legs_NAACL/latex/acl_latex.tex` (Abstract→Conclusion + tables).

## Status: FINALIZED (Claude-only)
The paper is finalized as a 3-model Claude-family study (Opus 4.8, Sonnet 4.6, Haiku 4.5).
The OpenAI arm is fully implemented in `run.py` but NOT run: the available API key's account
tier caps requests at 50/day/model (a full arm needs 112/model), so it was descoped. The
`make_paper_assets.py` completeness guard (>=56 scored per condition) ensures any future
partial OpenAI data cannot leak into the paper; a complete OpenAI run would auto-expand it.

## Steps
1. [x] Understand data, prompts, rubric.
2. [x] Build run.py (gen + grade + cache).
3. [x] Run Claude generations.
4. [x] Run Claude gradings (336/336).
5. [x] Aggregate → table + figure + macros.
6. [x] Write + finalize paper (Abstract→Conclusion, Limitations, Ethics, Appendix).
7. [~] OpenAI arm: implemented, descoped (account rate-limit). To add later once tier raised:
   `OPENAI_API_KEY=... python3 run.py generate-openai && python3 run.py grade && python3 make_paper_assets.py`
