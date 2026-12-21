from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.canvas.schemas import SourceRef

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IllustrationAudience(Schema):
    level: Literal["beginner", "intermediate", "advanced", "mixed"] = Field(
        description=(
            "Carry the brief's own audience.level across verbatim. The application always writes "
            "mixed because nothing records a learner level."
        )
    )
    language: NonEmptyText = Field(
        description=(
            "The language to write the drawing's visible labels in, named plainly and with its "
            "variety when that matters, such as Brazilian Portuguese rather than Portuguese. Carry "
            'the brief\'s own audience language across verbatim, including the literal "undetermined" '
            "when that is what it says."
        )
    )


class IllustrationRequest(Schema):
    """Self-contained brief for one SVG drawing; the Illustrator sees only this."""

    schema_version: Literal[1] = 1
    title: NonEmptyText
    alt_text: NonEmptyText = Field(
        description="Describe labeled entities, relationships, and quantities without guessing theme colors."
    )
    description: NonEmptyText = Field(
        description=(
            "The one idea to show, in subject terms: its parts, the relationships that carry it, and "
            "their relative strengths or quantities when those are the point. The Illustrator owns the "
            "picture, so leave out layout, arrow routing, line styles, notes, and any second diagram."
        )
    )
    intuition: NonEmptyText = Field(
        description=(
            "The visual meaning to preserve: required relationships, conventional notation or "
            "geometry, or the intuition a metaphor should convey."
        )
    )
    audience: IllustrationAudience
    constraints: tuple[NonEmptyText, ...] = Field(
        default=(),
        description="Facts the drawing must not get wrong and choices the learner asked for; never caveats.",
    )
    source_refs: tuple[SourceRef, ...] = Field(
        default=(),
        description="Source pages whose content the drawing represents; empty for tutor-authored visuals.",
    )
    existing_svg: str | None = Field(
        default=None,
        description="Application-supplied sanitized drawing to revise; leave null in a new request.",
    )


class SvgArtifact(Schema):
    schema_version: Literal[1] = 1
    svg: NonEmptyText
