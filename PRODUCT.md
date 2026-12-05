# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

The primary dashboard job, confirmed by the user, is inspecting sportsbook
arbitrage opportunities and their paper stake breakdowns.

## Product Purpose

ArbEdge normalizes quotes, detects compatible two-way and three-way arbitrage,
and models stake allocations with explicit constraints and execution assumptions.
The roadmap owns milestones and measured acceptance evidence.

## Operating Context

Recorded snapshots provide deterministic local and CI operation. Optional live
polling uses configured provider access. The dashboard shows the source mode,
freshness, connection state, opportunities, history, and paper stake previews.

## Capabilities and Constraints

Python and FastAPI serve the application. PostgreSQL stores snapshots and replay
checkpoints. Redis caches current state. WebSockets deliver updates. Application
code stays in app/. Stake calculations are paper simulations in one currency.

## Evidence on Hand

Milestones 0–3 have verified implementation and hosted CI. Synthetic replay
fixtures have CC0 provenance. The release latency target and historical backtest
remain pending under Milestone 5.

## Product Principles

- Keep market settlement boundaries and quote timestamps visible.
- Expose simulation assumptions alongside stake results.
- Show source freshness and reconnect states explicitly.
- Derive displayed numbers from the engine output.

## Brand Commitments

The user selected a darker market-monitor direction for the opportunity dashboard.
