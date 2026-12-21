# Nyx: roadmap

> 2026-12-21. A step is done when its check has passed, not when its code exists.

| | Step | Done when |
|---|---|---|
| ☑ 0 | Configuration, safety check, feedback test, public-repository check | their tests pass |
| ☐ 1 | **Core:** queue states, one lock, limits, stop, ledger, heartbeat, one key per job, `.nyx/` read only from the main branch | A silent day raises an alarm; a `nyx:stop` issue halts a running timer; the same action sent twice happens once; a pull request that changes `.nyx/` has no effect and is refused |
| ☐ 2 | **Tester and feedback sorter**, driven only by `app.toml`; connectors `s3-json` and `github-issues` | Two weeks of nightly runs; the owner agrees with 9 in 10 sorted items; a killed run is never reported as passed |
| ☐ 3 | **Coder, sealed container, reviewer** | 20 pull requests in a row where the owner agreed with the review; attempts to reach keys or change the rules fail |
| ☐ 4 | **A second, different application** | It needed configuration and connectors only |
| ☐ 5 | **Improvement loop** with hidden cases | Two of Nyx's own proposals passed the hidden cases and held for a month |
| ☐ 6 | **Social and content jobs:** watch and draft | 20 drafts in a row used unchanged |
| ☐ 7 | **One outside small business** | They'd miss it if it stopped |
