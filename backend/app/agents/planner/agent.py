from pydantic_ai import Agent

from app.agents.planner.prompts import PLANNER_SYSTEM_PROMPT
from app.agents.planner.schemas import PlanDraft

planner_agent = Agent[None, PlanDraft](
    deps_type=type(None),
    name="planner",
    system_prompt=PLANNER_SYSTEM_PROMPT,
    output_type=PlanDraft,
)
