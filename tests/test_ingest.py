from tasi.ingest import parse, CODES

def test_parse_drops_null_bars_and_keeps_riyadh_time():
    p = {"chart": {"result": [{"timestamp": [1735455600, 1735459200],
        "events": {"splits": {"x": {"date": 1735455600, "numerator": 2, "denominator": 1}}},
        "indicators": {"quote": [{"open": [1, None], "high": [2, None], "low": [1, None], "close": [2, None], "volume": [5, None]}]}}]}}
    bars, ev = parse(p, "X.SR")
    assert len(bars) == 1 and bars.ts[0].hour == 10 and str(bars.ts.dt.tz) == "Asia/Riyadh"
    assert ev[0]["value"] == 2

def test_codes_unique():
    assert len(CODES) == len(set(CODES))
