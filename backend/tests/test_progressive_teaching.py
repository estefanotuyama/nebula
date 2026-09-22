HISTORICAL_CONTAINS_001_TRANSITIONS: dict[tuple[str, str], str] = {
    ("q0", "0"): "q00",
    ("q0", "1"): "q0",
    ("q00", "0"): "q00",
    ("q00", "1"): "q001",
    ("q001", "0"): "q001",
    ("q001", "1"): "q001",
}


def _historical_machine_accepts(word: str) -> bool:
    state = "q0"
    for symbol in word:
        state = HISTORICAL_CONTAINS_001_TRANSITIONS[(state, symbol)]
    return state == "q001"


def test_contains_001_regression_preserves_the_historical_counterexamples() -> None:
    assert "001" not in "01"
    assert "001" not in "0101"
    assert _historical_machine_accepts("01")
    assert _historical_machine_accepts("0101")
