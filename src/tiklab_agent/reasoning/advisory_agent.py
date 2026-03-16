"""AdvisoryAgent — PydanticAI Agent that generates AdvisoryResult from diagnosis context."""

from datetime import datetime

from pydantic import BaseModel, Field

from tiklab_agent.domain.models import AdvisoryResult, Hypothesis


class AdvisoryInput(BaseModel):
    """Input for advisory generation."""

    session_id: str
    hypotheses: list[Hypothesis] = Field(description="Probable causes from diagnosis")
    confidence: float = Field(description="Overall confidence")
    reason: str = Field(description="Why advisory instead of execution")
    evidence_summary: list[str] = Field(default_factory=list)


class AdvisoryOutput(BaseModel):
    """LLM output for advisory (we add created_at when building AdvisoryResult)."""

    anomaly_notes: list[str] = Field(default_factory=list)
    evidence_summary: list[str] = Field(default_factory=list)
    manual_steps: list[str] = Field(default_factory=list)


def create_advisory_agent(model: str = "openai:gpt-4o"):
    """Create AdvisoryAgent with given LLM model."""
    from pydantic_ai import Agent

    agent = Agent(
        model,
        deps_type=AdvisoryInput,
        output_type=AdvisoryOutput,
        instructions=(
            "You are an advisory generator for RouterOS network operations. "
            "Given diagnosis context (hypotheses, confidence, reason), produce "
            "anomaly_notes, evidence_summary, and manual_steps (safe manual steps). "
            "Be concise. Manual steps should be specific and safe."
        ),
    )
    return agent


async def generate_advisory(
    session_id: str,
    hypotheses: list[Hypothesis],
    confidence: float,
    reason: str,
    evidence_summary: list[str] | None = None,
    *,
    model: str = "openai:gpt-4o",
) -> AdvisoryResult:
    """Generate AdvisoryResult from diagnosis context."""
    evidence = evidence_summary or []
    try:
        agent = create_advisory_agent(model)
        deps = AdvisoryInput(
            session_id=session_id,
            hypotheses=hypotheses,
            confidence=confidence,
            reason=reason,
            evidence_summary=evidence,
        )
        result = await agent.run(
            "Generate the advisory with manual steps.",
            deps=deps,
        )
        out = result.output
        return AdvisoryResult(
            session_id=session_id,
            probable_causes=hypotheses,
            confidence=confidence,
            anomaly_notes=out.anomaly_notes,
            evidence_summary=out.evidence_summary or evidence,
            manual_steps=out.manual_steps,
            reason=reason,
            created_at=datetime.now(),
        )
    except Exception:
        return AdvisoryResult(
            session_id=session_id,
            probable_causes=hypotheses,
            confidence=confidence,
            anomaly_notes=[],
            evidence_summary=evidence,
            manual_steps=[
                "Review router configuration manually.",
                "Check logs: /log print",
                "Verify connectivity: /ping 8.8.8.8",
            ],
            reason=reason,
            created_at=datetime.now(),
        )
