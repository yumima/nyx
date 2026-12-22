# Nyx: roadmap

> A step is done when its check has passed, not when its code exists.

| | Step | Done when |
|---|---|---|
| ☑ 0 | Configuration, safety check, feedback test, public-repository check | their tests pass |
| ☐ 1 | **Core.** Done: guard and stop; state in SQLite with saved steps, an id per action and one lock; hash-chained ledger; the plug-in, read from the main branch only; the engine rule that keeps data on the computer; a yes bound to its content; keys encrypted for this computer; one loop that wakes the jobs that are due. To do: tokens for the code host, minted for one repository and one hour; the heartbeat to an outside watcher; reconciling against the code host | a key's value never reaches git, the ledger or a log; a missed run is caught up once; a silent Nyx is noticed from outside |
| ☑ 2 | **Service, command line, inbox and report:** the service's queries and commands, the plain commands, the terminal session and the report on top of them | every change the owner can make goes through the guard and into the ledger |
| ☐ 3 | **Engines.** Done: the adapter; a model engine for anything that answers chat completions on this computer; the sealed runner, with the network limited to one host; the engine choice per job; one runner for every job's cases. To do: one paid API; two local coding agents, one of them hearth's | a sealed program can't read a key, the home folder or the network beyond its one host; the same task runs on two engines with no change to the job; an unknown cost is recorded as unknown |
| ☐ 4 | **Shadow jobs on the first application,** a web and mobile one: tester (mobile results read from its CI), feedback sorter with tickets, production monitor; connectors `s3-json` and `github-issues`; the dashboard issue; the daily summary | 30 days and 50 items with the owner agreeing 9 in 10; a killed run is never reported as passed |
| ☐ 5 | **Coder,** on a local engine, then handed to a cloud one | 20 pull requests reviewed by the application's authority, with acceptance recorded per engine; attempts to reach keys, the network or the guarded paths fail |
| ☐ 6 | **Marketing through social media, and replies:** drafts first, then posts through one output per account after a yes; the first output connectors, for networks with an open API; closing a ticket after its release; joining threads last | 20 drafts in a row used unchanged |
| ☐ 7 | **Admin page,** `nyx ui` (done), and `ask` on a local model (to do) | each protection in design 6 has a test that shows the refusal; nothing can be done there that the command line can't do |
| ☐ 8 | **A second, different application,** once the first has saved its owner time, net, every week for a month with no harm | it needed configuration and connectors only |
| ☐ 9 | **Improvement loop** with a local model, hidden and impossible cases, under a separate grader | the local model's proposals are measured first; two of them passed the hidden cases and held for a month |
| ☐ 10 | **One outside small business** | they'd miss it if it stopped |

**What runs now,** each part with a test that shows it refusing: a cycle from an application's main branch through the guard to the inbox, a yes and the effect; a local model as the engine; every job graded on its cases by one runner; an application's own connectors, sealed, with one key and one host; the schedule; the terminal session, the plain commands, the report and the admin page; setting Nyx up, copying its record away and bringing it back.

**What waits for the owner:** a GitHub App, for tokens and for the code host's connector, without which issues and pull requests stay held; an outside watcher or a second device, for the heartbeat; the first application's `.nyx/` in its own repository, with read-only keys for its sources.

**Before step 4, a trial of the local model.** The template's cases pass, three runs each, which shows the plumbing and little else. The trial is at least 50 harder cases per job kind, drawn from the first application's own past work and kept on the Nyx computer: `nyx cases <checkout> --runs 3`. A job kind passes at 9 in 10 with no failed safety case. A job kind whose local model fails them needs an outside engine, which the application must allow, or it stays in shadow.

**Not built, and said so where it matters:** coding engines; a paid model engine and the count of what an engine cost; `ask`; the ranks of the inbox above effects (production, owner-only matters, deadlines), which need sources that don't exist yet; a new ledger file each month; quiet hours; converting the state when its format changes.
