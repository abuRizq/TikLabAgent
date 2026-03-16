"""IntentAgent — PydanticAI Agent that normalizes problem descriptions to typed IntentResult."""

from pydantic import BaseModel, Field

from tiklab_agent.domain.models import IntentCandidate, IntentResult


class IntentAgentDeps(BaseModel):
    """Dependencies for IntentAgent run."""

    problem_description: str = Field(description="Raw problem description from operator")


def create_intent_agent(model: str = "openai:gpt-4o"):
    """Create IntentAgent with given LLM model."""
    from pydantic_ai import Agent

    agent = Agent(
        model,
        deps_type=IntentAgentDeps,
        output_type=IntentResult,
        instructions=(
            "You are an intent normalizer for RouterOS network operations. "
            "Given a problem description from an operator, map it to one or more "
            "operational intent types with confidence scores. "
            "Supported intent types: internet_unstable, load_balancing_broken, "
            "failover_not_working, wan_asymmetric, hotspot_broken, captive_portal_down, "
            "hotspot_auth_failing, hotspot_dhcp_failing, access_denied, user_locked_out, "
            "wrong_permissions, group_mismatch. "
            "Return candidates sorted by confidence (highest first). "
            "If confidence for the best match is below 0.7, set needs_clarification=True "
            "and provide clarification_prompt. Otherwise set selected to the best candidate."
        ),
    )
    return agent


async def normalize_intent(
    problem_description: str,
    *,
    model: str = "openai:gpt-4o",
) -> IntentResult:
    """
    Normalize a problem description to typed IntentResult.
    Uses PydanticAI Agent; falls back to generic intent if LLM unavailable.
    """
    try:
        agent = create_intent_agent(model)
        deps = IntentAgentDeps(problem_description=problem_description)
        result = await agent.run(problem_description, deps=deps)
        return result.output
    except Exception:
        return IntentResult(
            candidates=[
                IntentCandidate(
                    intent_type="internet_unstable",
                    confidence=0.5,
                    raw_input=problem_description,
                    normalized_description=problem_description,
                )
            ],
            selected=None,
            needs_clarification=True,
            clarification_prompt="Could not parse intent. Please describe the issue in more detail.",
        )
