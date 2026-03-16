"""HypothesisAgent — PydanticAI Agent that ranks hypotheses against evidence. Constrained to rank only."""

from pydantic import BaseModel, Field

from tiklab_agent.domain.models import EvidenceBundle, Hypothesis


class HypothesisRankingInput(BaseModel):
    """Input for hypothesis ranking."""

    hypotheses: list[Hypothesis] = Field(description="Hypotheses to rank")
    evidence_summary: str = Field(description="Summary of evidence for ranking")


class HypothesisRankingOutput(BaseModel):
    """Output: ranked hypotheses with updated confidence, severity, evidence_refs."""

    ranked_hypotheses: list[Hypothesis] = Field(
        description="Hypotheses with updated confidence_score, severity, evidence_refs"
    )
    leading_hypothesis_id: str | None = Field(
        default=None,
        description="ID of the best hypothesis, or None if all eliminated",
    )


def _evidence_summary(bundle: EvidenceBundle) -> str:
    """Build a text summary of evidence for the LLM."""
    parts: list[str] = []
    for item in bundle.items:
        parts.append(f"[{item.source.value}] {item.topic}: {item.raw_output[:500]}...")
    return "\n\n".join(parts) if parts else "No evidence collected"


def create_hypothesis_agent(model: str = "openai:gpt-4o"):
    """Create HypothesisAgent with given LLM model."""
    from pydantic_ai import Agent

    agent = Agent(
        model,
        deps_type=HypothesisRankingInput,
        output_type=HypothesisRankingOutput,
        instructions=(
            "You are a hypothesis ranker for RouterOS network diagnosis. "
            "You receive a list of hypotheses and evidence. Your job is ONLY to rank them: "
            "assign confidence_score (0.0-1.0), severity (low/medium/high/critical), "
            "and evidence_refs (list of evidence item IDs or topics that support this hypothesis). "
            "Eliminate weak hypotheses by setting eliminated=True and elimination_reason. "
            "Never generate new hypotheses or suggest actions. Only rank and filter the provided list."
        ),
    )
    return agent


async def rank_hypotheses(
    hypotheses: list[Hypothesis],
    evidence: EvidenceBundle,
    *,
    model: str = "openai:gpt-4o",
) -> tuple[list[Hypothesis], str | None]:
    """
    Rank hypotheses against evidence. Returns (ranked_list, leading_id).
    Falls back to deterministic pass-through if LLM unavailable.
    """
    if not hypotheses:
        return [], None

    try:
        agent = create_hypothesis_agent(model)
        deps = HypothesisRankingInput(
            hypotheses=hypotheses,
            evidence_summary=_evidence_summary(evidence),
        )
        prompt = "Rank these hypotheses against the evidence. Return the ranked list."
        result = await agent.run(prompt, deps=deps)
        output = result.output
        return output.ranked_hypotheses, output.leading_hypothesis_id
    except Exception:
        # Fallback: return as-is, leading = first non-eliminated
        for h in hypotheses:
            if not h.eliminated:
                return hypotheses, h.id
        return hypotheses, hypotheses[0].id if hypotheses else None
