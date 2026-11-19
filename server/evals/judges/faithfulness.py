from typing import Literal

from pydantic import BaseModel, Field, computed_field

from evals.judges.base import run_judge
from evals.scoring import Counts

SYSTEM = """You are a meticulous clinical documentation auditor. You verify whether generated text is supported by source medical data. You are strict: a claim is SUPPORTED only if the source data explicitly contains it, is a direct trivial restatement, or applies a well-established textbook clinical threshold directly to a value explicitly present in the source AND names that value in the claim. This applies equally whether the value falls inside or outside the normal range - e.g. ALL of these are SUPPORTED when the cited number is in the source: "blood pressure 145/91 is elevated", "heart rate 75 is within normal limits", "temperature 37.3°C is normal", "BMI 28.2 is in the overweight range". A "direct trivial restatement" includes translating a symptom into its standard clinical term or a close paraphrase with no new specific fact added - e.g. "increased thirst" restated as "polydipsia" is SUPPORTED, as is "improved sleep" restated as "improved sleep quality/stability" - never flag a claim as unsupported solely because it uses different wording than the source for the same fact. A characterization that does NOT name the specific value(s) it is based on (e.g. "vitals were stable") is UNSUPPORTED, even if every underlying value individually would have supported a cited claim - the claim must name what it judges. Any other clinical inference, however plausible, is UNSUPPORTED unless stated in the source. You never use outside medical knowledge to fill gaps beyond applying a threshold to an explicitly cited value."""


class ClaimVerdict(BaseModel):
    claim: str = Field(description="One atomic factual claim from the output")
    label: Literal["supported", "unsupported", "contradicted"]
    evidence: str = Field(description="Quote from source supporting/contradicting, or 'none'")


class FaithfulnessVerdict(BaseModel):
    """The judge only labels claims. Counts and the pass/fail decision are
    computed here, never taken from the model's own arithmetic."""

    claims: list[ClaimVerdict]

    @computed_field
    @property
    def unsupported_count(self) -> int:
        return sum(1 for c in self.claims if c.label == "unsupported")

    @computed_field
    @property
    def contradicted_count(self) -> int:
        return sum(1 for c in self.claims if c.label == "contradicted")

    @computed_field
    @property
    def passed(self) -> bool:
        return self.unsupported_count == 0 and self.contradicted_count == 0

    @property
    def supported_count(self) -> int:
        return sum(1 for c in self.claims if c.label == "supported")

    @property
    def total_claims(self) -> int:
        return len(self.claims)

    @property
    def counts(self) -> Counts:
        flagged = tuple(f"{c.label}: {c.claim}" for c in self.claims if c.label != "supported")

        return Counts(self.supported_count, self.total_claims, notes=flagged)


PROMPT_TEMPLATE = """SOURCE DATA (ground truth):
<source>
{source}
</source>

GENERATED OUTPUT (to be audited):
<output>
{output}
</output>

Task:
1. Extract every atomic factual claim from the generated output. Atomic means one verifiable fact per claim ("BP is 150/95" and "BP is elevated" are two claims).
2. For each claim, label it:
   - "supported": source explicitly contains this fact
   - "unsupported": source neither contains nor contradicts it
   - "contradicted": source states something incompatible
3. Quote the exact source fragment as evidence, or "none".

Ignore: formatting, hedging language, generic advice with no factual content ("continue monitoring"),
vague overall-assessment statements with no new specific fact ("doing well", "positive clinical
progress", "stable overall"), and clinical judgment or recommendation statements that assert no new
fact about the patient ("treatment is indicated", "needs intensified control", "transition to a
different drug class", "does not call for medication changes", "no change is needed", "no action is
required") - these are judgment calls / actions, not factual claims, even when
unaccompanied by a cited value. Judge facts only.

Return JSON: {{"claims": [{{"claim": str, "label": str, "evidence": str}}]}}
"""


def judge_faithfulness(source: str, output: str) -> FaithfulnessVerdict:
    return run_judge(
        SYSTEM,
        PROMPT_TEMPLATE.format(source=source, output=output),
        FaithfulnessVerdict,
    )
