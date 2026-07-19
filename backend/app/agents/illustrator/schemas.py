from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IllustrationAudience(Schema):
    level: Literal["beginner", "intermediate", "advanced", "mixed"]
    language: NonEmptyText


class IllustrationRequest(Schema):
    """Self-contained brief for one intuition drawing; the Illustrator sees only this."""

    schema_version: Literal[1] = 1
    title: NonEmptyText
    alt_text: NonEmptyText
    description: NonEmptyText
    intuition: NonEmptyText
    audience: IllustrationAudience
    constraints: tuple[NonEmptyText, ...] = ()


class SvgArtifact(Schema):
    schema_version: Literal[1] = 1
    svg: NonEmptyText
