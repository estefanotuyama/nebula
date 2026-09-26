from genai_prices import Usage, calc_price

from scripts.cost_report import render_cost_report


def test_locked_pricing_recognizes_luna_cache_and_long_context() -> None:
    uncached = calc_price(Usage(input_tokens=1_000, output_tokens=100), "gpt-6-luna", provider_id="openai")
    cached = calc_price(
        Usage(input_tokens=1_000, cache_read_tokens=500, output_tokens=100),
        "gpt-6-luna",
        provider_id="openai",
    )
    long_context = calc_price(
        Usage(input_tokens=300_000, output_tokens=100), "gpt-6-luna", provider_id="openai"
    )

    assert uncached.total_price > 0
    assert cached.input_price < uncached.input_price
    assert long_context.input_price / 300_000 > uncached.input_price / 1_000


def test_cost_report_excludes_unpriced_and_noncompleted_studies() -> None:
    report = render_cost_report(
        [
            ("priced", "completed", {"cost": "0.125"}),
            ("priced", "completed", {"cost": "0.025"}),
            ("unpriced", "completed", {"input_tokens": 10_000}),
            ("unpriced", "failed", None),
            ("invalid", "completed", {"cost": "NaN"}),
        ]
    )

    assert "Studies with recorded completed-run subtotals: 1; lower-bound p50 $0.150" in report
    assert "2 completed runs without recorded cost" in report
    assert "1 non-completed runs" in report
    assert "2 studies excluded" in report
    assert "lower-bound subtotal, not a bill: unpriced model requests" in report
    assert "fully priced" not in report.lower()
