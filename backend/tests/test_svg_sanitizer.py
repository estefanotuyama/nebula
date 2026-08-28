import time

import pytest

from app.canvas.sanitizer import (
    ILLUSTRATION_CLASSES,
    MAX_BYTES,
    SanitizationError,
    sanitize_svg,
)

NS = "block-one"


def _svg(body: str, *, view_box: str = "0 0 100 100") -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}" role="img">{body}</svg>'


LEGITIMATE = _svg(
    "<title>Gradient descent</title><desc>A ball rolling into the valley of a loss curve.</desc>"
    '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">'
    '<path class="ill-fill-a" d="M0 0 L6 3 L0 6 Z"/></marker></defs>'
    '<path class="ill-stroke" fill="none" d="M10 20 Q50 90 90 20"/>'
    '<circle class="ill-fill-a ill-stroke-a" cx="50" cy="60" r="8"/>'
    '<line class="ill-stroke" x1="10" y1="80" x2="90" y2="80" marker-end="url(#arrow)"/>'
    '<text class="ill-text" x="20" y="95">Minimum</text>',
    view_box="0 0 100 100",
)


def test_legitimate_token_compliant_svg_passes() -> None:
    out = sanitize_svg(LEGITIMATE, namespace=NS)
    assert out.startswith("<svg")
    assert 'viewBox="0 0 100 100"' in out
    assert 'class="ill-fill-a ill-stroke-a"' in out
    # The internal marker reference survives, rewritten to the namespaced id.
    assert "url(#nblockone-arrow)" in out
    assert 'id="nblockone-arrow"' in out


@pytest.mark.parametrize(
    "body",
    [
        "<script>steal()</script>",
        '<rect x="0" y="0" width="10" height="10" onload="x()"/>',
        '<rect x="0" y="0" width="10" height="10" onclick="x()"/>',
        "<foreignObject><div>x</div></foreignObject>",
        "<style>rect{fill:red}</style>",
        '<rect x="0" y="0" width="10" height="10" style="fill:red"/>',
        '<use href="#anything"/>',
        '<image href="http://evil.example/pixel.png"/>',
        '<a href="http://evil.example"><rect x="0" y="0" width="1" height="1"/></a>',
        '<animate attributeName="x" to="90"/>',
        '<rect x="0" y="0" width="10" height="10" fill="url(http://evil.example/x)"/>',
        '<line x1="0" y1="0" x2="9" y2="9" marker-end="url(http://evil.example)"/>',
        '<rect x="0" y="0" width="10" height="10" fill="#ff0000"/>',
        '<rect x="0" y="0" width="10" height="10" class="totally-made-up"/>',
        '<line x1="0" y1="0" x2="9" y2="9" marker-end="url(#never-defined)"/>',
    ],
)
def test_rejects_disallowed_constructs(body: str) -> None:
    with pytest.raises(SanitizationError):
        sanitize_svg(_svg(body), namespace=NS)


def test_rejects_entity_expansion_and_dtd() -> None:
    billion_laughs = (
        '<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY lol "lol">'
        '<!ENTITY lol2 "&lol;&lol;&lol;">]>'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><title>&lol2;</title></svg>'
    )
    with pytest.raises(SanitizationError):
        sanitize_svg(billion_laughs, namespace=NS)


def test_rejects_oversized_payload() -> None:
    huge = _svg("<desc>" + ("a" * (MAX_BYTES + 1)) + "</desc>")
    with pytest.raises(SanitizationError, match="byte budget"):
        sanitize_svg(huge, namespace=NS)


def test_rejects_deep_nesting() -> None:
    nested = _svg("<g>" * 40 + '<rect x="0" y="0" width="1" height="1"/>' + "</g>" * 40)
    with pytest.raises(SanitizationError, match="depth"):
        sanitize_svg(nested, namespace=NS)


def test_rejects_missing_viewbox() -> None:
    with pytest.raises(SanitizationError, match="viewBox"):
        sanitize_svg(
            '<svg xmlns="http://www.w3.org/2000/svg"><rect x="0" y="0" width="1" height="1"/></svg>',
            namespace=NS,
        )


def test_rejects_excessive_path_commands() -> None:
    path = "M0 0" + "".join(f" L{index} {index}" for index in range(400))
    with pytest.raises(SanitizationError, match="path-command"):
        sanitize_svg(_svg(f'<path class="ill-stroke" fill="none" d="{path}"/>'), namespace=NS)


def test_rejects_unparsable_path_data_in_linear_time() -> None:
    # Every numeric validator shares the _NUMBER pattern, so an ambiguous quantifier in it makes all
    # of them backtrack exponentially on input that fails to match. These run synchronously on the
    # event loop of a WEB_CONCURRENCY=1 process, so that is a total denial of service rather than a
    # slow parse. Path data is the worst case and therefore the guard for the shared root cause; a
    # trailing unit suffix is the realistic trigger, since models emit "50%" routinely.
    # Measured with the ambiguous pattern: 6 segments took 3.5s, 7 took 31.8s, growing ~9x each.
    value = "M10 20 " + " ".join("L13 17" for _ in range(6)) + " 50%"

    started = time.perf_counter()
    with pytest.raises(SanitizationError):
        sanitize_svg(_svg(f'<path class="ill-stroke" d="{value}"/>'), namespace=NS)
    elapsed = time.perf_counter() - started

    assert elapsed < 1.0, f"path validation backtracked for {elapsed:.1f}s"


@pytest.mark.parametrize(
    "body",
    [
        '<polyline class="ill-stroke" points="10 20 30 40 50%"/>',
        '<path class="ill-stroke" d="M0 0 L1 1" transform="translate(10 20 50%)"/>',
    ],
)
def test_rejects_unparsable_numeric_lists(body: str) -> None:
    with pytest.raises(SanitizationError):
        sanitize_svg(_svg(body), namespace=NS)


def test_id_namespacing_isolates_two_illustrations_on_one_canvas() -> None:
    first = sanitize_svg(LEGITIMATE, namespace="11111111-aaaa")
    second = sanitize_svg(LEGITIMATE, namespace="22222222-bbbb")

    assert 'id="n11111111aaaa-arrow"' in first
    assert "url(#n11111111aaaa-arrow)" in first
    assert 'id="n22222222bbbb-arrow"' in second
    # Neither drawing's ids or references leak into the other.
    assert "n22222222bbbb-arrow" not in first
    assert "n11111111aaaa-arrow" not in second


def test_illustration_classes_are_the_only_color_source() -> None:
    # Sanity: the allowlist is a closed set the prompt and globals.css agree on.
    assert "ill-text" in ILLUSTRATION_CLASSES
    assert "ill-fill-a" in ILLUSTRATION_CLASSES


def test_the_catalog_fixtures_illustration_is_a_real_drawing_the_sanitizer_accepts() -> None:
    """The catalog seeded the illustration through the real queue-then-swap and swapped in a payload
    with no svg, so the one block whose drawn state can only be judged from a fixture landed active
    showing "Illustration unavailable". Nothing runs a seed script, so this is the drift guard."""
    from scripts.seed_catalog_study import CATALOG_ILLUSTRATION_SVG

    sanitized = sanitize_svg(CATALOG_ILLUSTRATION_SVG, namespace=NS)

    # Authored at the Illustrator prompt's safe width so the canvas renders it at roughly 1:1.
    assert 'viewBox="0 0 440 200"' in sanitized
    assert "<text" in sanitized, "a drawing with no label cannot expose a text-scale defect"
    # The people are the marks. Soft fills on them measured ~1.2:1 on the panel (WCAG 1.4.11).
    assert "ill-fill-a-soft" not in CATALOG_ILLUSTRATION_SVG
    assert "ill-fill-b-soft" not in CATALOG_ILLUSTRATION_SVG
