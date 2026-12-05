# Actual sportsbook configuration acceptance

Local acceptance on December 4, 2026:

- 353 functional tests passed with real PostgreSQL and Redis in the release container.
- Five Playwright checks passed, including missing-key setup without fictional prices.
- HTTP/WebSocket updates, reconnect/resync and history passed (`compose-results.json`).
- Redis outage/rebuild, worker expiry, PostgreSQL/API restart and persisted-cursor
  recovery passed (`recovery-results.json`).
- Lint, nine replay scenarios and both development benchmark checks passed.

`production-setup.png` and `production-source.json` describe the earlier integration default
application (before the user selected the historical viewer) on port 8088 with no provider key: four configured sportsbook names,
zero observed books/quotes and zero opportunities. Provider HTTP is **unverified**.

The other screenshots and `browser-results.json`, `compose-results.json` and
`recovery-results.json` use **synthetic test data** in the separate
`arbedge-acceptance` Compose project on port 8089. They demonstrate regression
behavior, not current sportsbook coverage. No credentials are included.

The retired video, its source/audio/captures/editor and render workflow were
removed. The old hosted MP4 artifact (15910080400) was deleted. Git history remains.

Hosted Quality, Compose acceptance and Performance/replay all passed on
34c7bfaab4711dfe28e6764d1d2f400b45a3bc5f. See ROADMAP.md for linked runs.
