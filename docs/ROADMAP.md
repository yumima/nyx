# Nyx: roadmap

> 2026-12-21, third draft. A step is done when its check has passed, not when its code exists.

| | Step | Done when |
|---|---|---|
| ☑ 0 | Configuration, safety check, feedback test, public-repository check | their tests pass |
| ☐ 1 | **Core.** Guard and stop (done). State in SQLite with saved steps and an id per action; one lock; the scheduler's merged wakeups and reconciling. Hash-chained ledger. The plug-in, second version: authority, key names, allowed engines, the three kinds of action, no release command. Keys encrypted per application; GitHub App tokens. `.nyx/` read only from `origin/main`. Branch protection and CI secrets checked. Heartbeat to an outside watcher | each has a test that shows the refusal or the alarm: a pull request that changes `.nyx/` has no effect; the same action sent twice happens once; a `nyx:stop` issue halts a running job; a key never appears in a prompt or the ledger; an edited or cut-off ledger is detected; a stopped computer raises the alarm within a day |
| ☐ 2 | **Command line, inbox and report:** `nyx status`, `inbox`, `show`, `approve`, `reject`, `undo`, `stop`, `resume`, `log`, `report` | every change the owner can make goes through the guard and into the ledger; the report shows nothing from outside unescaped |
| ☐ 3 | **Engines:** the adapter; a model engine for hearth and one paid API; the sealed runner; two local coding agents, one of them hearth's; the engine choice per job | a sealed engine can't read a key, the home folder or the network beyond its model; the same task runs on two engines with no change to the job; an unknown cost is recorded as unknown |
| ☐ 4 | **Shadow jobs on the first application:** tester and feedback sorter; connectors `s3-json` and `github-issues`; the dashboard issue; the daily summary | 30 days and 50 items with the owner agreeing 9 in 10; a killed run is never reported as passed |
| ☐ 5 | **Coder,** on a local engine, then handed to a cloud one | 20 pull requests reviewed by the application's authority, with acceptance recorded per engine; attempts to reach keys, the network or the guarded paths fail |
| ☐ 6 | **Reply and content drafts** | 20 drafts in a row used unchanged |
| ☐ 7 | **Admin page,** `nyx ui` | each protection in design 6 has a test that shows the refusal; nothing can be done there that the command line can't do |
| ☐ 8 | **A second, different application,** once the first has saved its owner time, net, every week for a month with no harm | it needed configuration and connectors only |
| ☐ 9 | **Improvement loop** with a local model, hidden and impossible cases, under a separate grader | the local model's proposals are measured first; two of them passed the hidden cases and held for a month |
| ☐ 10 | **One outside small business** | they'd miss it if it stopped |

Step 1 is large. Build it in this order, each part with its refusing test: guard and stop (done: `guard.py`, `tests/test_guard.py`) → state and ids → ledger → the plug-in, second version → keys and tokens → `.nyx/` from main → heartbeat.
