# ArbEdge project instructions

ArbEdge detects two-way and three-way sportsbook arbitrage, models stake allocations, and replays historical odds. The initial scope is pregame moneylines with compatible settlement rules. Stake sizing and bankroll allocation are paper simulations.

## Roadmap and progress

- Read [ROADMAP.md](ROADMAP.md) before planning or changing ArbEdge. Use it as the source of truth for scope, milestones, acceptance criteria, and measured evidence.
- Refer to the relevant milestone in progress updates and link to the roadmap in final project-work responses. When work changes project status, update the relevant checkboxes, decision and work log, evidence, and next action. Check off work after verifying its acceptance criteria.
- Keep application code in `app/`. Use deterministic replay fixtures for the default local and CI flows so they run without provider credentials. Read any nested repository's instructions before editing it.

## Odds and calculation rules

- Normalize American, decimal, and fractional prices to decimal odds and implied probabilities. Preserve the original quote, sportsbook, and UTC timestamps. Use only quotes available at the current replay time and exclude stale or suspended quotes.
- Group quotes by canonical market identity, including event, market type, period, settlement rules, and line where applicable. Require all mutually exclusive and exhaustive outcomes before evaluating a combination. Keep ranking and tie-breaking deterministic.
- Use NumPy for the scan path and pandas for offline replay and analysis. Check vectorized results against the scalar reference with pytest, including sparse quotes and break-even cases.
- Use SciPy for stake allocation under budget and sportsbook limits. Recalculate worst-case net profit after costs and stake rounding before classifying an allocation as feasible. Document execution and limit assumptions in simulated results.

## Verification and release

- After completing and verifying each roadmap checklist item, commit its implementation and roadmap evidence, push it to `amovingman/ArbEdge`, and verify the hosted CI result.
- Use the repository's GitHub no-reply commit identity. Report source labels must be repository-relative, with no personal home-directory paths. Run `python tests/check_privacy.py` before publishing.

- Keep the latency claim tied to the roadmap benchmark. **p95 below 200 ms on the 15-sportsbook workload** is a target until measured. Record the revision, hardware, fixture, and timing boundary. Report actual historical sportsbook coverage and opportunity counts separately.
- Use pytest and, where applicable, the Docker Compose smoke workflow to verify changes. When publishing is authorized, confirm the ArbEdge remote, keep secrets and data without redistribution permission out of release artifacts, and verify GitHub Actions on the published revision.

## Project skills

- Use `fastapi-templates` for API architecture and `python-testing-patterns` for pytest work.
- Use `frontend-design` for dashboard design and `webapp-testing` for browser checks.
- Use `remotion-best-practices` for code-based editing, captions, and rendering of the portfolio demo. The [roadmap's project skills section](ROADMAP.md#project-skills) records the pinned GitHub sources.


- On 2026-12-07 the owner explicitly revised the visibility condition and authorized making ArbEdge public after checking for other sensitive information, accepting the known cached pre-rewrite metadata. The repository is public. No Support request or cached-copy purge is authorized; retain no-reply authorship and repository-relative provenance safeguards.
