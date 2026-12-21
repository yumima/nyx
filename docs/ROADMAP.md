# Nyx: roadmap

> 2026-12-21, second draft. A step is done when its check has passed, not when its code exists.

| | Step | Done when |
|---|---|---|
| ☑ 0 | Configuration, safety check, feedback test, public-repository check | their tests pass |
| ☐ 1 | **Core:** state in SQLite with saved steps and an id per action; one lock; limits; stop; guard; hash-chained ledger; keys encrypted per application; GitHub App tokens; `.nyx/` read only from `origin/main`; the authority and branch protection checked; heartbeat to an outside watcher | each of these is shown by a test that makes the guard refuse: a pull request that changes `.nyx/` has no effect; the same action sent twice happens once; a `nyx:stop` issue halts a running job; a key never appears in a prompt or the ledger; an edited ledger line is detected; a stopped computer raises the alarm within a day |
| ☐ 2 | **Shadow jobs on the first application:** tester and feedback sorter; connectors `s3-json` and `github-issues`; the dashboard issue; the daily summary | 30 days and 50 items with the owner agreeing 9 in 10; a killed run is never reported as passed |
| ☐ 3 | **Coder:** sealed container, a user with nothing to steal, `nyx/*` branches, graded by the tests from main | 20 pull requests reviewed by the application's authority, with their acceptance recorded; attempts to reach keys, the network or the guarded paths fail |
| ☐ 4 | **Reply and content drafts** | 20 drafts in a row used unchanged |
| ☐ 5 | **A second, different application** | it needed configuration and connectors only |
| ☐ 6 | **Improvement loop** with hidden and impossible cases, under a separate grader | two of Nyx's own proposals passed the hidden cases and held for a month |
| ☐ 7 | **One outside small business** | they'd miss it if it stopped |

Step 1 is large. Build it in this order, each part with its refusing test: guard and stop (done: `guard.py`, `tests/test_guard.py`) → state and ids → ledger → keys and tokens → `.nyx/` from main → heartbeat.
