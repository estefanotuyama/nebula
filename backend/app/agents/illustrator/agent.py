from pydantic_ai import Agent

from app.agents.illustrator.prompts import ILLUSTRATOR_SYSTEM_PROMPT
from app.agents.illustrator.schemas import SvgArtifact

illustrator_agent = Agent[None, SvgArtifact](
    deps_type=type(None),
    name="illustrator",
    system_prompt=ILLUSTRATOR_SYSTEM_PROMPT,
    output_type=SvgArtifact,
)
