# TASI intraday research
Long-only, unleveraged intraday strategies on the Saudi Main Market. **Verdict: rejected**, see `reports/FINAL_VERDICT.md`.

- `docs/CHARTER.md` rules and change log, `docs/MARKET_STRUCTURE.md` tick sizes, sessions and sources
- `reports/` tier reports, audit, every trial (`trials_*.csv`), test access log
- `src/tasi/` ingest, clean, engine, daily, metrics, leakage checks, strategies

```bash
pip install -r requirements.txt && export PYTHONPATH=src
```
```bash
for k in 1d 1h 5m 1m; do python -m tasi.ingest $k; done
```
```bash
for k in 1d 1h 5m; do python -m tasi.clean $k; done
```
```bash
python -m pytest -q
```
Weekly 1-minute archive (kept out of Git while this repository is public): `python -m tasi.record`

Yahoo's intraday history is a rolling window, so a later download will not reproduce the hourly and 5-minute results exactly.
