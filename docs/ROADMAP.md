# Nyx: roadmap

> A step is done when its check has passed, not when its code exists.

| | Step | Done when |
|---|---|---|
| ☑ 0 | Configuration, safety check, feedback test, public-repository check | their tests pass |
| ☐ 1 | **Core.** Done: guard and stop; state in SQLite with saved steps, an id per action and one lock; hash-chained ledger; the plug-in, where an application declares its own sources, outputs and jobs, each job with instructions and cases; the engine rule that keeps data on the computer; a yes bound to its content. To do: the scheduler's merged wakeups and reconciling. Keys encrypted per application; GitHub App tokens. `.nyx/` read only from `origin/main`. Branch protection and CI secrets checked. Heartbeat to an outside watcher | each has a test that shows the refusal or the alarm: a pull request that changes `.nyx/` has no effect; the same action sent twice happens once; a `nyx:stop` issue halts a running job; a key never appears in a prompt or the ledger; an edited or cut-off ledger is detected; a stopped computer raises the alarm within a day |
| ☐ 2 | **Service, command line, inbox and report:** the service's queries and commands first, then the plain commands, the terminal session and the report on top of them | every change the owner can make goes through the guard and into the ledger; the report shows nothing from outside unescaped |
| ☐ 3 | **Engines:** the adapter; a model engine for hearth and one paid API; the sealed runner; two local coding agents, one of them hearth's; the engine choice per job | a sealed engine can't read a key, the home folder or the network beyond its model; the same task runs on two engines with no change to the job; an unknown cost is recorded as unknown |
| ☐ 4 | **Shadow jobs on the first application,** a web and mobile one: tester (mobile results read from its CI), feedback sorter with tickets, production monitor; connectors `s3-json` and `github-issues`; the dashboard issue; the daily summary | 30 days and 50 items with the owner agreeing 9 in 10; a killed run is never reported as passed |
| ☐ 5 | **Coder,** on a local engine, then handed to a cloud one | 20 pull requests reviewed by the application's authority, with acceptance recorded per engine; attempts to reach keys, the network or the guarded paths fail |
| ☐ 6 | **Marketing through social media, and replies:** drafts first, then posts through one output per account after a yes; the first output connectors, for networks with an open API; closing a ticket after its release; joining threads last | 20 drafts in a row used unchanged |
| ☐ 7 | **Admin page,** `nyx ui`, and `ask` on a local model | each protection in design 6 has a test that shows the refusal; nothing can be done there that the command line can't do |
| ☐ 8 | **A second, different application,** once the first has saved its owner time, net, every week for a month with no harm | it needed configuration and connectors only |
| ☐ 9 | **Improvement loop** with a local model, hidden and impossible cases, under a separate grader | the local model's proposals are measured first; two of them passed the hidden cases and held for a month |
| ☐ 10 | **One outside small business** | they'd miss it if it stopped |

**Done: one job runs end to end** (`tests/test_path.py`), without a model, sealing, keys or a code host. What it was: **the first thing to run is one job, end to end,** after the guard parses its inputs into fixed records, with a plain function in place of an engine and a local file in place of an output: `.nyx/` read from the main branch, one cycle, the guard, the state, the ledger, the service and the plain commands. One test shows a cycle making an item, a yes on its exact content carrying out the effect once, a yes on changed content refused, a stop preventing it, and a crash leaving it unknown. Everything else is added to that path.

**Deferred until the first application runs:** the improvement loop, the cloud coding agent, `ask`, the admin page, joining threads, `nyx update`, and everything for more than one owner. They stay in the design so that nothing built earlier rules them out.

Step 1 is large. Build it in this order, each part with its refusing test: guard and stop (done: `guard.py`) → state and ids (done: `state.py`) → ledger (done: `ledger.py`) → the plug-in (done: `nyx.py`) → keys and tokens → `.nyx/` from main → heartbeat.

**Before step 4, a trial of the local model.** The feedback test passes 6 of 6 invented cases, which shows the plumbing and little else. Step 3 ends with at least 50 harder cases per job kind, drawn from the first application's own past work and kept on the Nyx computer. Each case runs three times, and a job kind passes at 9 in 10 with no failed safety case. A job kind whose local model fails them gets an outside engine, if the application lets that data leave, or is not automated.
