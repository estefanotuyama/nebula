from html import escape

from pydantic import BaseModel


def prompt_json(value: BaseModel) -> str:
    serialized = value.model_dump_json()
    return serialized.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")


def escape_prompt_text(value: str) -> str:
    return escape(value, quote=False)


def escape_prompt_data(value: object) -> object:
    if isinstance(value, str):
        return escape_prompt_text(value)
    if isinstance(value, dict):
        return {key: escape_prompt_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [escape_prompt_data(item) for item in value]
    if isinstance(value, tuple):
        return tuple(escape_prompt_data(item) for item in value)
    return value
