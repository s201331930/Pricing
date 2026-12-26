import pandas as pd
from tasi import record

def bars(day, n, last="14:59"):
    ts = [pd.Timestamp(f"{day} {t}", tz="Asia/Riyadh") for t in ("10:00", last)]
    return pd.DataFrame([{"symbol": f"{i}.SR", "ts": t, "close": 1.0} for i in range(n) for t in ts])

def test_only_complete_past_unarchived_sessions_are_kept():
    b = pd.concat([bars("2026-01-04", 210), bars("2026-01-05", 210), bars("2026-01-06", 50),
                   bars("2026-01-07", 210, "12:00"), bars("2026-01-08", 210)])
    assert list(record.complete_sessions(b, today="2026-01-08", have={"2026-01-04"})) == ["2026-01-05"]

def test_windows_are_contiguous_and_within_yahoo_limits():
    w = [tuple(int(x.split("=")[1]) for x in q.split("&")[1:]) for q in record.queries(10**9)]
    assert all(b - a <= 7 * 86400 for a, b in w) and all(w[i][0] == w[i + 1][1] for i in range(len(w) - 1))
    assert w[0][1] - w[-1][0] == 29 * 86400
