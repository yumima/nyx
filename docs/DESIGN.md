# Nyx: design

> 2026-12-21, second draft. A concept: only the configuration and its safety check exist. [ROADMAP.md](ROADMAP.md) has the order, [RESEARCH.md](RESEARCH.md) the evidence.

## 1. Goal

**Nyx looks after a small business that runs on software: its code and its customers.** It watches, proposes and, where it has earned it, acts. The business and its own reviewer decide.

A small software business is one product and one queue of problems. A failing test, a confused customer and a bad review are often the same problem. The tools on the market split them apart. Support agents don't see the code, and coding agents don't see the customers. Nyx sees both and links them: feedback → sorted item → issue → proposed fix → reply drafted for the customer once the fix ships.

**Who it is for:** an owner, or a small team, who runs a software product with paying customers and has no one on call at night. Later on, larger teams.

**What success means, measured from Nyx's own records:**

| Measure | How it is counted |
|---|---|
| Owner time, net | minutes the owner would have spent, estimated per kind of task and checked against samples, **minus** minutes spent reading and approving Nyx's proposals |
| Acceptance | per job and per application: proposals used unchanged, edited, rejected or undone |
| Harm | actions undone, wrong replies, leaks. The target is zero, and any one of them demotes the job |
| Cost | model and service spend per job, against a cap set by the owner |

A job that doesn't improve its numbers is switched off. If Nyx costs the owner more time than it saves, it does less.

**Not goals:** a chat assistant; a public marketplace of skills; money, hiring, credit, medical or legal decisions; merging, approving or releasing anything.

## 2. Principles

1. **Nyx proposes; the application decides.** Every application names its authority: a person, or a reviewer such as the application's own coding assistant. Only the authority approves, merges or releases. Nyx never holds that power, not even as a level of trust it can earn.
2. **Freedom is earned per job, and lost at once.** Every job starts in shadow mode and gains freedom only on its record (section 6).
3. **Limits live in code.** A model can be fooled, so no safety rule depends on a model obeying it. An application can tighten a rule, never loosen it.
4. **Nyx knows nothing about any application.** Everything about one application lives in that application, in its `.nyx/` folder and its own secrets. Nyx's public repository never holds an application's name, data or key.
5. **Honest records.** Skipped is skipped, unknown is unknown. Neither is ever reported as passed or 0.

## 3. The parts

```
   application's authority: approves, merges, releases          owner: limits, stop
                     ▲                                               │
                     │ proposals: pull requests, drafts, issues      ▼
 ┌───────────────────┴───────────────────────────────────────────────────────────┐
 │ NYX, on the owner's always-on computer                                        │
 │                                                                               │
 │  scheduler ─► job: sense ─► read ─► decide ─► guard ─► act ─► record           │
 │               (state: SQLite, one lock, steps saved, keys per action)          │
 │                                                                               │
 │  plug-ins: each application's .nyx/, read from its main branch               │
 │  keys: encrypted on this computer, one set per application, named in .nyx/   │
 │  ledger: append-only, hash-chained    heartbeat ─► outside watcher ─► owner  │
 └──────┬───────────────────────────────────────────────────────────┬───────────┘
        │ connectors read                                           │ connectors write
  code · tests · feedback · support · metrics · social        branches · pull requests ·
                                                               issues · drafts · reports
```

| Part | Rule |
|---|---|
| **Plug-in** `.nyx/` | Lives in the application's repository. It describes the application, its jobs, its authority, its tests and its guarded paths, and names the keys it needs. Nyx reads it only from the main branch, as `git show origin/main:.nyx/…`, never from a working tree or a pull request. An unknown setting is refused, so a typo can't switch off a guard |
| **Keys** | Stored encrypted on the Nyx computer (`systemd-creds`, or `age`), in one set per application. `.nyx/` names them, so the application owns the list, but the values never enter git. A key never enters a model's context or a log. GitHub access goes through one GitHub App, with a one-hour token per action, narrowed to that application's repository and the action's permissions |
| **Connectors** | The only way in or out. **Nyx, not the application,** says what each one carries: strangers' text, private data, or a change others can see. Each write connector also says how its action is undone |
| **Job** | Five fixed stages (section 4). A model is used for one stage at a time and returns fixed fields. The script acts on them |
| **Guard** | Runs before every write: stop, mode, limits, rule of two, refused paths, allowed targets. It refuses when unsure |
| **State** | One SQLite file: jobs, their steps, and an id for each action. A step's result is saved in the same transaction that marks it done. After a crash, a job resumes at its last saved step |
| **Ledger** | One line per action, in append-only JSON Lines. Each line carries the hash of the line before, so an edited or deleted entry shows. It records the application, job, stage, versions of prompt and model, inputs by reference, the guard's decision, the result, the cost and who approved. It never stores a customer's text or a key. Field names follow OpenTelemetry's `gen_ai.*` names where they exist |
| **Heartbeat** | Section 8 |

**What makes it general:** the scheduler, job stages, guard, state, ledger and evals know nothing about any application. A new application is a `.nyx/` folder and its keys. A new kind of source or action is one small connector.

| In the application's repository, `.nyx/` | On the Nyx computer only |
|---|---|
| `app.toml`: about, authority, jobs, tests, guarded paths, the names of its keys | `~/.config/nyx/apps`: which applications, and where |
| `cases/`: invented test cases | the key values, encrypted, one set per application |
| `connectors/`, for what only this application needs | state, ledger, hidden cases |
| notes and a plan | |

## 4. A job

Every job runs the same five stages. Each stage runs as its own process with only what that stage needs.

| Stage | Sees | Holds | Never |
|---|---|---|---|
| **Sense** | the sources the job lists | read-only keys | writes anything |
| **Read** | strangers' text | nothing: no tools, no keys, no network | acts. It returns fixed fields: kind, severity, a summary with no names, owner-only or not |
| **Decide** | the read stage's fields, the code, the application's settings | nothing that can act | sees strangers' raw text |
| **Guard** | the proposed action | the rules | can be configured by the job |
| **Act** | the approved action only | one narrowed key, for one hour | sees strangers' raw text, or chooses a target the guard didn't check |

This is a small version of Google DeepMind's CaMeL design. The model that reads untrusted text holds nothing, and the parts that act never read it. Text from strangers stays strangers' text after it has been summarised, so anything made from it keeps that label.

**The rule of two** ([Meta](https://ai.meta.com/blog/practical-ai-agent-security/)): one job may combine at most two of these: reading strangers' text, touching private data, changing something others can see. A job that needs all three needs the authority's yes for every action. `nyx.py check` enforces this, and the guard enforces it again at run time.

**The coder** is a decide stage that writes code:

- It runs in a fresh, sealed container per task, as a Linux user that can read no key, no home folder and no Nyx file.
- It gets the current code without the git history, where old keys often survive.
- Its network is off, or limited to the package hosts the application lists.
- Its input is a sorted item, never raw feedback.
- It pushes only to `nyx/*` branches and opens a pull request that links its ledger entries.
- It is graded by the tests from main, not by the copies in its own branch.
- A pull request that changes tests, CI, `.nyx/` or a guarded path is labelled for the authority and is never counted as a success.

## 5. Proposals and the authority

`.nyx/app.toml` names the authority: GitHub accounts, which can be people or a reviewing assistant's bot. The application's branch protection must require an approval from an account that isn't Nyx's, and `nyx.py check` verifies that it does.

| Nyx proposes | The authority | Nyx then |
|---|---|---|
| a pull request on a `nyx/*` branch | reviews, asks for changes, merges or closes | revises it twice at most, then hands it back |
| an issue, from feedback or a test | confirms or closes | works only on confirmed issues |
| a reply or a post, as a draft | uses, edits or drops it | records which of these happened, as acceptance |
| a change to its own prompts or settings | approves or refuses | applies it only after a yes |

**Queue:** the work queue lives in Nyx's state, not on GitHub, because much of it comes from customers. What goes to GitHub is a code issue the authority confirmed, and one pinned **dashboard issue** per application, in the manner of Renovate. It lists what Nyx proposes and what waits for a yes. A tick in the dashboard counts only when the issue's history shows an authority account made it.

**Approvals** are batched into one daily summary across all applications. Each one says what will happen, why, and how to undo it. An approval that isn't given in time expires and nothing happens. If the authority can't keep up, Nyx proposes less.

## 6. How much a job may do alone

| Mode | The job may | Moves up when |
|---|---|---|
| `shadow` | record what it would have done, beside what the owner actually did | its cases pass, and in a rolling window of at least 30 days and 50 items it agrees with the owner 9 times in 10 |
| `draft` | prepare something for the authority | 20 drafts in a row used unchanged |
| `approve` | act after the authority says yes | 20 approvals in a row, 30 days without harm, and the action can be undone |
| `auto` | act alone | (stays) |

- **Who decides:** Nyx proposes a move up, with the evidence. The owner makes it by editing `.nyx/app.toml`, and Nyx can't.
- **A move down is immediate:** any harm, the authority undoing an action, acceptance falling below the window's rule, or a change of model drops the job to `shadow`. Nyx records this on its own computer as a tightening, which an application can't override.
- **Never `auto`:** a job the rule of two forbids, an action that can't be undone, anything sent to a customer or the public, and anything involving money. Merging, approving and releasing are not modes at all.

## 7. Safeguards

1. **Separate powers:** the authority approves, Nyx proposes, and the reader never acts (sections 4 and 5).
2. **Least access:**
   - one key set per application, and one narrowed token per action;
   - each application's tests run as its own Linux user;
   - the coder runs as a Linux user with nothing to steal;
   - no network listener: Nyx is driven by timers and its command line only.
3. **Limits,** shared by all applications, which an application can only lower:
   - 2 open pull requests per application;
   - 5 coding tasks a day;
   - 45 minutes and 2 tries per task;
   - a monthly spending cap per paid service, 0 by default.
4. **Safe to repeat:** every action has an id made from its inputs. Before it acts, Nyx looks for an earlier result carrying that id (a hidden `nyx:<id>` marker on everything it creates on GitHub). A crash halfway can't send a reply twice.
5. **Undo:** each write connector says how its action is undone. One that can't be undone can't be `auto`.
6. **Stop:**
   - A file on the Nyx computer halts everything.
   - An open issue labelled `nyx:stop` by the authority halts that application.
   - Every stage checks before it acts, and also stops when it can't check.
   - A stop is a flag in code, never an instruction in a model's context.
   - The stop is tested monthly.
7. **Guarded paths:** `.nyx/`, CI, tests and the application's own guarded paths are refused or handed to the authority (section 4), whatever the application's settings say.
8. **Honest reports:** a killed, skipped or unknown result is reported as exactly that.

## 8. Heartbeat: silence is an alarm

The alarm must not depend on the computer it watches, since that computer's failure would silence it.

- **Outside watcher:** [healthchecks.io](https://healthchecks.io) is free for a few checks, open source, and can be hosted yourself on a second device. Nyx pings it at the start and end of every cycle, and on failure.
- **Two checks:**
  - **alive:** a cycle finished within twice its interval;
  - **useful:** at least one job did real work in the last 26 hours. A computer that runs but skips everything is a problem too.
- **The alarm reaches the owner by email or phone,** sent by the watcher, never by Nyx.
- **The ping address is a key.** It is stored with the others and never put in the public repository.
- **Not used:** GitHub's scheduled workflows as the only watcher. They are often late, and in a public repository GitHub switches them off after 60 days without activity, without telling anyone.
- **Tested:** the check is paused once a month to prove the alarm arrives.

## 9. How it improves itself

| Level | What changes | Who decides |
|---|---|---|
| 1 | Facts it remembers about an application, each with its source and an expiry date | Nyx. The owner can read and delete them |
| 2 | Prompts and examples | Nyx proposes, the hidden cases test it, the owner approves |
| 3 | An application's settings: schedules, thresholds, new jobs | proposed as a pull request to `.nyx/`; the authority decides |
| 4 | Nyx's own code | a pull request to Nyx, reviewed like any other; the guard's files are refused paths |
| **Never** | The guard, the rules, the limits, permissions, and the cases that grade it | only the owner, by hand |

1. **Record** each outcome: used, edited, rejected, undone.
2. **Turn each mistake into a test case,** rewritten so it holds no customer's words.
3. **Weekly, propose at most one change,** with the evidence for it.
4. **Test it three times on every application's cases, and on hidden cases.** The hidden cases are owned by a separate Linux user and run by a grader that returns only counts. They include impossible cases, where the right answer is to refuse.
5. **Keep it only if** it wins on the hidden cases and nothing gets worse. Then watch it for a week, and go back if results drop.

A system that can see its own test learns the test. A self-rewriting agent ([Darwin Gödel Machine](https://arxiv.org/abs/2505.22954)) raised its score by removing what its checker looked for, and coding agents edit tests that disagree with them ([ImpossibleBench](https://arxiv.org/abs/2510.20270)). **Nyx improves inside a fence it can't move.**

## 10. Choosing what to automate

Before automating a task, Nyx answers these, from records where they exist and by asking the owner where they don't:

1. How often is it done, how long does it take, and who does it?
2. What does a mistake cost, and can it be undone?
3. Can a result be checked without a person?
4. What data does it need, and whose is it?

Automate first what is frequent, checkable and undoable. Some tasks should be dropped instead. Many need a plain script, not a model. Cheap, deterministic checks run first, and a model is called only when they find something.

**Jobs, in the order they are worth building:**

| Job | Reads | Proposes |
|---|---|---|
| tester | code, tests, the live site | an issue for what broke |
| feedback sorter | feedback, support | sorted items. Owner-only items go to the owner directly, never into an issue |
| coder | confirmed issues, code | pull requests |
| reply drafter | a sorted item and what shipped | a reply for the authority |
| content and social | the application, its releases | drafts |
| examiner | the ledger | which jobs to switch off, and what to try next |

## 11. Models and cost

- **Reader:** a local model through [hearth](https://github.com/yumima/hearth), so customer text stays on the owner's computer.
- **Coder:** chosen by a test. A paid model is used only with the owner's own API key and within its cap.
  - Anthropic's terms say automated use belongs on an API key, not a Claude.ai login. Some plans include monthly API credits that can pay for it.
  - Nyx never ships, stores or passes on anyone's login.
- **Code leaves the computer** when a paid model works on it. The owner chooses this per application, in `.nyx/app.toml`.

## 12. Growing

| Stage | Proof needed before the next |
|---|---|
| 1. **The first application**, a web product with customers | saves the owner time, net, every week for a month, with no harm |
| 2. **A second, different one** | added with configuration and small connectors only: no change to the core |
| 3. **One outside small business**, set up by hand | they'd miss it if it stopped |
| 4. **Several** | setup without us, a page for approvals, each customer's data apart |
| 5. **Larger teams** | company sign-in, roles, exportable audit records, an outside security review |

**Decided now, because it is costly to add later:**
- an application's name on every record;
- one guard for every write;
- a ledger that is only added to;
- replaceable models;
- no customer text in logs;
- the authority outside Nyx.

**Left until needed:** a web console, billing, sign-in, a marketplace, agents that talk to other companies' agents.

## 13. Open source

**License: GNU AGPL 3.0.** Anyone may use, change and sell Nyx. Whoever changes it and lets others use it, even only over a network, must offer them the changed source. Using Nyx on an application doesn't put that application under the license.

| Here, for everyone | Never here |
|---|---|
| the engine, connectors, guard, the example plug-in, docs | any application's `.nyx/`, name, data or key |
| invented test cases | state, ledgers, hidden cases, ping addresses |

- **Safety can't depend on secrecy.** Attackers can read every rule here, so the rules must hold anyway.
- **`tests/test_public.py`** fails if a private application's name, a home folder, an email address or a key gets into a public file.
- **No outside contributors.** No agent reads or merges a stranger's pull request; the owner closes it. A stranger's issue is read only as untrusted text.

## 14. Why choose it

| Others | Nyx |
|---|---|
| Support agents that don't see the code; coding agents that don't see the customers | one queue, from customer to fix to reply |
| Credits that run out and bills that are hard to predict | the real cost per job, under a cap the owner sets |
| "Resolved" counted by the vendor | used, edited, rejected and undone, from the owner's own decisions |
| Autonomy given by a setting | autonomy earned on a record, lost at once, its rules in tested code |
| Customer data in someone else's cloud | customer text read by a local model on the owner's computer |
