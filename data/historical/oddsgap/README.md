# The Odds Gap historical sample week

Attribution: **Historical odds data from The Odds Gap (theoddsgap.com), free sample
week October 19–25, 2026.** Source: [publisher's Hugging Face archive](https://huggingface.co/datasets/theoddsgap/us-sports-betting-odds-sample-week/tree/b9a4988c2d052dc3511368fdaae0ff4313af3a19).
License: [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/),
noncommercial research with attribution. This is not an unrestricted commercial
data license. Raw files stay in ignored `raw/` and are excluded from Docker.

`manifest.json` pins the upstream revision, URLs, byte lengths and SHA-256 of
every required file. No login, provider key or payment is needed.

```sh
.venv/bin/python -m app.history_data fetch
.venv/bin/python -m app.history_data audit
```

The two game-line Parquet files contain 2,267,666 quote rows. Each row is one
outcome price, **not a complete snapshot**. The audit counts three units separately:

- A bookmaker board contains every required outcome for one event/market/line,
  book and original UTC capture time.
- A cross-book market snapshot contains at least two such complete boards at
  the same event/market/line and capture time. This is the 50,000-snapshot target.
- A scan timestamp is one distinct provider capture time; it is not multiplied
  by books, events or outcomes.

Only an explicit 15-traditional-book allowlist is used. Exchanges/prediction
markets and unsupported sports are excluded. Soccer moneylines require draw;
other moneylines require home/away. Half-point totals require over/under at the
identical line. Integer/quarter totals and spreads are excluded. Rows must be
pregame with valid American prices. Repeated quote identities fail closed;
incomplete boards, single-book frames and inconsistent team identities do not
inflate coverage. Scheduled start revisions remain attached to the original
observations; there is no backward fill, interpolation or retimestamping.

`team_results.parquet` provides mirrored home/away score records. Join by stable
game ID and exact teams, rejecting inconsistent scores and captures after the
result file's event start. Missing labels remain missing. Closing odds, fair
closing probabilities and best-price flags do not enter strategy selection.

The publisher describes real captured odds. This project has not independently
authenticated execution, bookmaker update times, limits, settlement rules or
actual bet fills. Full-game including overtime is an explicit assumption for
non-soccer; soccer uses regulation. Even with final scores, subsequent ROI is a
paper result under stated execution and settlement-time assumptions.

The current [audit](../../../artifacts/milestone-7/data-audit.json) records exact
counts and exclusions. The result-qualified subset is smaller than the complete
odds archive and must be reported separately in any performance or résumé claim.
