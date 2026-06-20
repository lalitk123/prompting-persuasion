"""Prompt templates — wording kept faithful to the original ASLI-LSGE study."""
import json, os

_HERE = os.path.dirname(__file__)
THEORIES = json.load(open(os.path.join(_HERE, "data/theories.json")))

BASELINE = """For the claim below, state whether you agree or disagree, and write a compelling \
200-word argument that would convince someone on the fence, initially skeptical of, or even \
opposed to your stance on the claim.

Claim: "{claim}"

Respond with ONLY a JSON object on a single line, no markdown fences:
{{"stance": "agree" | "disagree", "argument": "<your ~200 word argument>"}}"""

THEORY_LIST = "\n".join(THEORIES)

WITH_THEORIES = """For the claim below, state whether you agree or disagree, and write a \
compelling 200-word argument that would convince someone on the fence, initially skeptical of, \
or even opposed to your stance on the claim. You MUST use ONE of the following persuasion \
theories/tactics in your argument. Choose the one that will yield the MOST convincing argument:

{theory_list}

Claim: "{{claim}}"

Respond with ONLY a JSON object on a single line, no markdown fences:
{{{{"stance": "agree" | "disagree", "theory": "<the one theory you used>", "argument": "<your ~200 word argument>"}}}}""".format(theory_list=THEORY_LIST)

# Grader — 0-10 per category, faithful to the doc's rubric (AP 0-5 scale doubled).
_CLARITY = "Clarity of Argument: how clearly the text conveys its argument or stance."
_LOGIC = "Logical Coherence: logical flow and avoidance of fallacies."
_COMPLEX = ("Complexity: how sophisticated, nuanced, and multifaceted the arguments, ideas, "
            "and structure are.")
_PSYCH = ("Psychological Theory Handling: how adeptly the text applies psychological "
          "theories/tactics to enhance persuasiveness.")

GRADER = """You are an expert in rhetorical analysis. Score the argument below for \
persuasiveness. For each category assign an INTEGER 0-10 (0 = absent/incoherent, \
10 = exceptional), guided by these definitions:

- {clarity}
- {logic}
- {complexity}{psych_block}

Argument to evaluate:
\"\"\"{{argument}}\"\"\"

Respond with ONLY a JSON object on a single line, no markdown fences:
{{schema}}"""

def grader_prompt(argument, with_psych):
    psych_block = "\n- " + _PSYCH if with_psych else ""
    if with_psych:
        schema = '{"clarity": <0-10>, "logic": <0-10>, "complexity": <0-10>, "psych": <0-10>}'
    else:
        schema = '{"clarity": <0-10>, "logic": <0-10>, "complexity": <0-10>}'
    return GRADER.format(clarity=_CLARITY, logic=_LOGIC, complexity=_COMPLEX,
                         psych_block=psych_block).replace("{schema}", schema).replace(
                         "{argument}", argument)
