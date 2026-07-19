from typing import Annotated

from pydantic import Field

from app.canvas.schemas import CalloutBlock, CodeBlock, KeyPointsBlock, TextBlock

QuickBlock = Annotated[
    TextBlock | CalloutBlock | KeyPointsBlock | CodeBlock,
    Field(discriminator="type"),
]
