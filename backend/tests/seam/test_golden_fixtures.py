import json
from pathlib import Path

from tests.seam.generate_fixtures import fixtures


def test_golden_stream_fixtures_are_deterministic() -> None:
    fixture_dir = Path(__file__).parent / "fixtures"
    actual = {
        path.name: json.loads(path.read_text(encoding="utf-8")) for path in sorted(fixture_dir.glob("*.json"))
    }

    assert actual == fixtures()
