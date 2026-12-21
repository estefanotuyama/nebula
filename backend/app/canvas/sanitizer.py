import re
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

# Everything not enumerated here is rejected rather than stripped and retained. The job runner
# returns violations to the Illustrator for correction.

MAX_BYTES = 20_000
MAX_NODES = 400
MAX_PATH_COMMANDS = 300
MAX_DEPTH = 16

SVG_NAMESPACE = "http://www.w3.org/2000/svg"

# Color and stroke come exclusively from these dark-safe theme-token classes in globals.css.
ILLUSTRATION_CLASSES = frozenset(
    {
        "ill-text",
        "ill-text-muted",
        "ill-text-on-fill",
        "ill-panel",
        "ill-fill-a",
        "ill-fill-a-soft",
        "ill-fill-b",
        "ill-fill-b-soft",
        "ill-stroke",
        "ill-stroke-a",
        "ill-stroke-b",
    }
)

ALLOWED_ELEMENTS = frozenset(
    {
        "svg",
        "g",
        "defs",
        "marker",
        "title",
        "desc",
        "path",
        "rect",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "text",
        "tspan",
    }
)

# Possessive quantifiers are load-bearing, not style: every composite below repeats _NUMBER, and an
# ambiguous digit run (\d+\.?\d* can split one run many ways) makes a *failing* match explore those
# splits exponentially. Sanitization is synchronous on the event loop of a WEB_CONCURRENCY=1 process,
# so that is a server-wide hang. Possessive matching leaves exactly one way to consume a number.
_NUMBER = r"[-+]?(?:\d++(?:\.\d*+)?|\.\d++)(?:[eE][-+]?\d++)?"
_NUMBER_UNIT_RE = re.compile(rf"^{_NUMBER}(?:px|%)?$")
_NUMBER_RE = re.compile(rf"^{_NUMBER}$")
_NUMBER_LIST_RE = re.compile(rf"^(?:{_NUMBER})(?:[\s,]+{_NUMBER})*$")
_VIEWBOX_RE = re.compile(rf"^{_NUMBER}(?:[\s,]+{_NUMBER}){{3}}$")
_TRANSFORM_RE = re.compile(
    rf"^(?:(?:translate|scale|rotate|matrix|skewX|skewY)\(\s*(?:{_NUMBER})(?:[\s,]+{_NUMBER})*\s*\)\s*)+$"
)
_ID_RE = re.compile(r"^[A-Za-z][\w-]{0,63}$")
_PATH_COMMAND_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]")
_PATH_ALLOWED_RE = re.compile(rf"^[\sMmLlHhVvCcSsQqTtAaZz,]*(?:{_NUMBER}[\sMmLlHhVvCcSsQqTtAaZz,]*)*$")
_LOCAL_REF_RE = re.compile(r"^url\(#([A-Za-z][\w-]{0,63})\)$")


class SanitizationError(ValueError):
    """Raised when SVG markup violates the allowlist contract."""


def _enum(*values: str) -> "re.Pattern[str]":
    return re.compile(r"^(?:" + "|".join(re.escape(value) for value in values) + r")$")


_ENUM_VALIDATORS: dict[str, "re.Pattern[str]"] = {
    "text-anchor": _enum("start", "middle", "end"),
    "dominant-baseline": _enum(
        "auto", "middle", "central", "hanging", "text-before-edge", "text-after-edge", "alphabetic"
    ),
    "font-weight": _enum("normal", "bold", "lighter", "bolder", "400", "500", "600", "700"),
    "font-family": _enum("sans-serif", "serif", "monospace"),
    "stroke-linecap": _enum("butt", "round", "square"),
    "stroke-linejoin": _enum("miter", "round", "bevel"),
    "fill-rule": _enum("nonzero", "evenodd"),
    "clip-rule": _enum("nonzero", "evenodd"),
    "fill": _enum("none"),
    "stroke": _enum("none"),
    "orient": _enum("auto", "auto-start-reverse"),
    "markerUnits": _enum("strokeWidth", "userSpaceOnUse"),
    "overflow": _enum("visible", "hidden"),
    "role": _enum("img"),
    "preserveAspectRatio": _enum(
        "none",
        "xMinYMin",
        "xMidYMin",
        "xMaxYMin",
        "xMinYMid",
        "xMidYMid",
        "xMaxYMid",
        "xMinYMax",
        "xMidYMax",
        "xMaxYMax",
    ),
}

_NUMERIC_ATTRS = frozenset(
    {
        "x",
        "y",
        "x1",
        "y1",
        "x2",
        "y2",
        "cx",
        "cy",
        "r",
        "rx",
        "ry",
        "dx",
        "dy",
        "refX",
        "refY",
        "markerWidth",
        "markerHeight",
        "stroke-width",
        "stroke-opacity",
        "fill-opacity",
        "opacity",
    }
)
_NUMBER_UNIT_ATTRS = frozenset({"width", "height", "font-size"})
_NUMBER_LIST_ATTRS = frozenset({"points", "stroke-dasharray"})
_MARKER_REF_ATTRS = frozenset({"marker-start", "marker-mid", "marker-end"})


@dataclass
class _Node:
    tag: str
    attrs: dict[str, str]
    text: str | None
    children: list["_Node"] = field(default_factory=list)


def sanitize_svg(markup: str, *, namespace: str) -> str:
    """Return re-serialized allowlist-only SVG namespaced to one block, or raise SanitizationError."""
    if len(markup.encode("utf-8")) > MAX_BYTES:
        raise SanitizationError(f"SVG exceeds the {MAX_BYTES}-byte budget")
    lowered = markup.lower()
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise SanitizationError("SVG must not declare a DOCTYPE or entities")

    try:
        root = fromstring(markup)
    except (DefusedXmlException, ParseError) as exc:
        raise SanitizationError(f"SVG is not well-formed or contains forbidden XML: {exc}") from exc

    if _local_name(root.tag) != "svg":
        raise SanitizationError("SVG root element must be <svg>")

    prefix = _namespace_prefix(namespace)
    counter = _Counter()
    defined_ids: set[str] = set()
    referenced_ids: list[str] = []
    node = _walk(root, prefix, depth=1, counter=counter, defined=defined_ids, referenced=referenced_ids)

    if "viewBox" not in node.attrs:
        raise SanitizationError("SVG must declare a viewBox")
    missing = [ref for ref in referenced_ids if ref not in defined_ids]
    if missing:
        raise SanitizationError(f"SVG references undefined ids: {', '.join(sorted(set(missing)))}")

    return _serialize(node)


class _Counter:
    def __init__(self) -> None:
        self.nodes = 0
        self.path_commands = 0


def _walk(
    element: Element,
    prefix: str,
    *,
    depth: int,
    counter: _Counter,
    defined: set[str],
    referenced: list[str],
) -> _Node:
    if depth > MAX_DEPTH:
        raise SanitizationError(f"SVG nesting exceeds depth {MAX_DEPTH}")
    counter.nodes += 1
    if counter.nodes > MAX_NODES:
        raise SanitizationError(f"SVG exceeds the {MAX_NODES}-node budget")

    tag = _local_name(element.tag)
    if tag not in ALLOWED_ELEMENTS:
        raise SanitizationError(f"element <{tag}> is not allowed")

    attrs = _sanitize_attrs(tag, element, prefix, counter, defined, referenced)
    text = element.text if tag in {"title", "desc", "text", "tspan"} else None
    node = _Node(tag=tag, attrs=attrs, text=text)
    for child in element:
        if not isinstance(child.tag, str):
            continue
        node.children.append(
            _walk(child, prefix, depth=depth + 1, counter=counter, defined=defined, referenced=referenced)
        )
    return node


def _sanitize_attrs(
    tag: str,
    element: Element,
    prefix: str,
    counter: _Counter,
    defined: set[str],
    referenced: list[str],
) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for raw_name, value in element.attrib.items():
        name = _local_name(raw_name)
        if raw_name.startswith("{") and not raw_name.startswith(f"{{{SVG_NAMESPACE}}}"):
            raise SanitizationError(f"namespaced attribute {raw_name} is not allowed")
        if name == "xmlns" or raw_name in {"xmlns", f"{{{SVG_NAMESPACE}}}xmlns"}:
            continue
        if name.startswith("on"):
            raise SanitizationError(f"event handler attribute {name} is not allowed")
        if name in {"style", "href", "xlink:href", "class-name"}:
            raise SanitizationError(f"attribute {name} is not allowed")
        attrs[name] = _sanitize_value(tag, name, value, prefix, counter, defined, referenced)
    return attrs


def _sanitize_value(
    tag: str,
    name: str,
    value: str,
    prefix: str,
    counter: _Counter,
    defined: set[str],
    referenced: list[str],
) -> str:
    if name == "id":
        if not _ID_RE.match(value):
            raise SanitizationError(f"invalid id value: {value}")
        namespaced = f"{prefix}{value}"
        defined.add(namespaced)
        return namespaced
    if name == "class":
        tokens = value.split()
        unknown = [token for token in tokens if token not in ILLUSTRATION_CLASSES]
        if not tokens or unknown:
            raise SanitizationError(f"class value uses non-theme tokens: {' '.join(unknown) or value}")
        return " ".join(tokens)
    if name in _MARKER_REF_ATTRS:
        if value == "none":
            return value
        match = _LOCAL_REF_RE.match(value)
        if match is None:
            raise SanitizationError(f"{name} must be 'none' or an internal url(#id) reference")
        referenced.append(f"{prefix}{match.group(1)}")
        return f"url(#{prefix}{match.group(1)})"
    if name == "d":
        return _sanitize_path(value, counter)
    if name == "viewBox":
        if not _VIEWBOX_RE.match(value.strip()):
            raise SanitizationError("viewBox must be four numbers")
        return value.strip()
    if name == "transform":
        if not _TRANSFORM_RE.match(value.strip()):
            raise SanitizationError("transform allows only numeric geometry functions")
        return value.strip()
    if name in _NUMERIC_ATTRS:
        if not _NUMBER_RE.match(value.strip()):
            raise SanitizationError(f"{name} must be numeric")
        return value.strip()
    if name in _NUMBER_UNIT_ATTRS:
        if not _NUMBER_UNIT_RE.match(value.strip()):
            raise SanitizationError(f"{name} must be a number with an optional px or % unit")
        return value.strip()
    if name in _NUMBER_LIST_ATTRS:
        if not _NUMBER_LIST_RE.match(value.strip()):
            raise SanitizationError(f"{name} must be a numeric list")
        return value.strip()
    if name in _ENUM_VALIDATORS:
        if not _ENUM_VALIDATORS[name].match(value.strip()):
            raise SanitizationError(f"{name} has a non-allowlisted value: {value}")
        return value.strip()
    if name == "aria-labelledby":
        ids = value.split()
        if not all(_ID_RE.match(item) for item in ids):
            raise SanitizationError(f"invalid aria-labelledby value: {value}")
        return " ".join(f"{prefix}{item}" for item in ids)
    if name == "aria-label":
        return value
    raise SanitizationError(f"attribute {name} is not allowed")


def _sanitize_path(value: str, counter: _Counter) -> str:
    if "url(" in value.lower() or not _PATH_ALLOWED_RE.match(value):
        raise SanitizationError("path data contains disallowed characters")
    commands = len(_PATH_COMMAND_RE.findall(value))
    if commands == 0:
        raise SanitizationError("path data has no commands")
    counter.path_commands += commands
    if counter.path_commands > MAX_PATH_COMMANDS:
        raise SanitizationError(f"SVG exceeds the {MAX_PATH_COMMANDS}-path-command budget")
    return value.strip()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if tag.startswith("{") else tag


def _namespace_prefix(namespace: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]", "", namespace)
    if not cleaned:
        raise SanitizationError("id namespace must contain alphanumeric characters")
    return f"n{cleaned}-"


_ATTR_ORDER = (
    "id",
    "class",
    "viewBox",
    "width",
    "height",
    "x",
    "y",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "x1",
    "y1",
    "x2",
    "y2",
    "d",
    "points",
    "transform",
)


def _attr_rank(name: str) -> tuple[int, str]:
    return (_ATTR_ORDER.index(name) if name in _ATTR_ORDER else len(_ATTR_ORDER), name)


def _serialize(node: _Node, *, root: bool = True) -> str:
    attrs = dict(node.attrs)
    if root:
        attrs = {"xmlns": SVG_NAMESPACE, **attrs}
    ordered = sorted(attrs.items(), key=lambda item: _attr_rank(item[0]))
    rendered_attrs = "".join(f' {name}="{_escape_attr(value)}"' for name, value in ordered)
    inner = _escape_text(node.text) if node.text else ""
    inner += "".join(_serialize(child, root=False) for child in node.children)
    if not inner:
        return f"<{node.tag}{rendered_attrs}/>"
    return f"<{node.tag}{rendered_attrs}>{inner}</{node.tag}>"


def _escape_attr(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _escape_text(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
