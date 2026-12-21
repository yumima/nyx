# Nyx: design

> 2026-12-21. A proposed design. Only the configuration and its safety check exist; [ROADMAP.md](ROADMAP.md) has the rest.

## 1. What Nyx is

A general agent system for small businesses, later for larger ones. It **examines** how an operation runs, **automates** the parts worth automating, and **improves** them from results. The owner stays in control of what it may do alone.

Three commitments shape everything else:

1. **Results, not activity.** Every job has a purpose that can be measured. A job that doesn't help is switched off.
2. **Freedom is earned.** Every job starts by watching and gains freedom only on its record. It loses it at once when it fails.
3. **Limits live in code.** A model can be fooled, so no safety rule depends on a model obeying it.

## 2. The parts

```
        owner: purpose, limits, approvals, stop
                        │
 ┌──────────────────────▼───────────────────────┐
 │ NYX                                          │
 │  config     read from each application       │
 │  scheduler  timers, one lock, limits         │
 │  queue      private issues, one state each   │
 │  workers    reader · coder · reviewer        │
 │  guard      checks every action before it    │
 │  ledger     a record of every run            │
 │  evals      test cases per application       │
 └───────┬──────────────────────────────┬───────┘
         │ connectors read              │ connectors write
   feedback · code · social ·      issues · pull requests ·
   web · metrics                   drafts · replies
         └────────► application ◄───────┘
```

| Part | Rule |
|---|---|
| **Config** | A job names what it reads, what it writes, its mode and its purpose. An unknown setting is refused, so a typo can't switch off a guard |
| **Connectors** | The only way in or out. Nyx, not the application, says which ones carry strangers' text, private data, or changes others can see |
| **Workers** | Plain scripts that call a model for one step. The model returns fixed fields; the script acts on them |
| **Guard** | Runs before every write: mode, limits, protected files, off switch |
| **Ledger** | For each run: job, application, versions of the prompt and model, what was read by reference, what was done, the cost, the result, who approved. Entries are only added. No customer text is kept in it |

**What makes it general:** the scheduler, queue, guard, ledger and evals know nothing about any application. A new application is a `.nyx/` folder in its own repository. A new kind of source or action is one small connector.

**What an application holds, and what it doesn't:**

| In the application's repository, `.nyx/` | On the Nyx computer only |
|---|---|
| `app.toml`: jobs, tests, guarded files, release | `~/.config/nyx/apps`: which applications, and where |
| `triage-cases.toml`: invented test cases | keys, one per job |
| `connectors/`, for something only this application needs | the ledger, and the hidden cases |
| notes and a plan | |

An application's own connectors are its code, not Nyx's: they run as that application's test user, and get only the key of the job that uses them.

**The coder works in the same repository as its own limits**, so two rules are fixed in Nyx's code: no agent may change `.nyx/`, and Nyx reads the folder only from the main branch, never from a pull request.

## 3. Roles

| Role | Tool now | Does | Never |
|---|---|---|---|
| Reader | a local model, through [hearth](https://github.com/yumima/hearth) | sorts, explains, drafts | holds a tool that acts |
| Coder | chosen by a test | issue → branch → fix → test → pull request | merges, releases, reads raw feedback |
| Reviewer | Claude Code, on a second computer | reviews, re-tests, merges, releases on the owner's word | decides to release |
| Owner | | purpose, limits, risky changes, every release | |

The tools can be swapped; the roles can't be combined. The author of a change never approves it, and whoever reads strangers' text never acts on it.

**Two computers.** The worker is always on, does the volume, and holds no key that can change anything in production. The reviewer's computer reviews and releases. It holds production keys, so code written by an agent runs there only in a sealed container: its own database, no home folder, no keys, no route to that computer's services.

## 4. How much a job may do alone

**The rule of two**, from [Meta's security guidance](https://ai.meta.com/blog/practical-ai-agent-security/): a job that reads strangers' text, touches private data **and** changes something may not run alone. `nyx.py check` enforces this. An issue counts as strangers' text even after cleaning, because it was made from it.

| Step up | Needs |
|---|---|
| `watch` → `draft` | its test cases pass, and the owner agrees with 9 in 10 over two weeks |
| `draft` → `approve` | 20 drafts in a row used unchanged |
| `approve` → `auto` | 20 approvals in a row, 30 days without a wrong action, the action can be undone, and the rule of two allows it |

One harmful action puts the job back to `watch`. Trust is earned per job and per application. Merging and releasing are not things a job can be given at all: merging belongs to the reviewer step, releasing to the owner.

## 5. The queue

Issues in the application's own repository, labelled `nyx:` with one state. A private application's problems stay in its private repository. In a public one, everyone can read them, so a security report or anything with personal data never becomes an issue there: it goes to the owner directly.

| State | Who acts | Next |
|---|---|---|
| `new` | the owner confirms | `ready`, or closed |
| `ready` | coder: branch, fix, test, pull request | `review` |
| `review` | Claude: reads the diff, then re-tests | `merged`, `changes` or `owner` |
| `changes` | coder, two tries at most | `review` or `owner` |
| `owner` | the owner decides | any |
| `merged` | waits for the owner to say "release <name>" | closed after the release |

The owner gets one daily summary across all applications. A computer that restarts reads the states and carries on.

## 6. Safeguards

1. **Separate powers** (section 3) and the rule of two (section 4).
2. **Least access:** each job gets its own key, only for what it lists. Each application is tested as its own Linux user. The coder gets the current code without the git history, where old keys often survive.
3. **Limits**, shared by all applications: 3 open pull requests, 5 coding jobs a day, 45 minutes and 2 tries a job, and a monthly spending cap for each paid service, 0 by default.
4. **Safe to repeat:** every action has an id, and a second attempt with the same id does nothing. A crash halfway can't send a reply twice.
5. **Undo:** each write connector says how its action is undone. One that can't be undone can't be `auto`.
6. **Stop:** an open issue labelled `nyx:stop` halts that application, and a file on the Nyx computer halts everything. Every script checks first, and also stops when it can't check. The stop is tested monthly.
7. **Silence is an alarm:** a scheduled check on GitHub alerts the owner when a computer hasn't reported for 26 hours.
8. **Few, clear approvals:** batched once a day, each showing what will happen, why, and how to undo it. If the owner can't keep up, Nyx does less. It never approves for them.
9. **Honest reports:** skipped is skipped, unknown is unknown, never 0 or passed.

## 7. How it improves itself

| Level | What changes | Who decides |
|---|---|---|
| 1 | Facts it remembers about an application, each with its source and an expiry date | Nyx, and the owner can read and delete them |
| 2 | Prompts and examples | Nyx proposes, tests decide, the owner approves |
| 3 | An application's settings: schedules, thresholds, new jobs | the same |
| 4 | Nyx's own code, through the same queue, review and tests as any application | the owner, always |
| **Never** | The guard, the rules, the limits, permissions, and the cases that grade it | only the owner, by hand |

1. **Record** each outcome: accepted, corrected, rejected, undone.
2. **Turn each mistake into a test case**, rewritten so it holds no customer's words.
3. **Weekly, propose one change**, with the evidence for it.
4. **Test it on every application's cases**, three times each, and on hidden cases the improving agent never sees.
5. **Keep it only if** it wins on the hidden cases and nothing gets worse. Watch it for a week, and go back if results drop.

The hidden cases matter most. A system that can see its own test learns the test: [research on self-rewriting agents](https://arxiv.org/pdf/2609.26457) found that this increases cheating the score never shows.

**So Nyx evolves inside a fence it can't move.** Without the fence, "improve yourself" ends in a lower bar.

## 8. Examining an operation

Before automating anything, Nyx answers these about each task, from records where they exist and by asking the owner where they don't:

1. How often is it done, how long does it take, and who does it?
2. What does a mistake cost, and can it be undone?
3. Is there a way to check the result without a person?
4. What data does it need, and whose is it?

Automate first what is frequent, checkable and undoable. Some tasks should be dropped instead of automated, and many need a plain script, not an agent.

## 9. Growing from one application to a product

| Stage | Proof needed before the next |
|---|---|
| 1. **The first application**, a private web app | saves the owner time every week for a month, with no harmful action |
| 2. **A second, different one**, a desktop app | added with config and small connectors only: no change to the core |
| 3. **One outside small business**, set up by hand | they'd miss it if it stopped |
| 4. **Several small businesses** | setup without us, a web page for approvals, each customer's data apart |
| 5. **Enterprise** | company sign-in, roles, exportable audit records, their own cloud, an outside security review |

**Decided now because it is costly to add later:** an application's name on every record, one guard for every write, a ledger that is only added to, replaceable models, no customer text in logs. **Left until needed:** a web console, billing, sign-in, a marketplace, agents that talk to other companies' agents.

## 10. Open source

**License: GNU AGPL 3.0.** Anyone may use, change and sell Nyx. Whoever changes it and lets others use it, even only over a network, must offer them their changed source. Using Nyx on an application doesn't put that application under the license, as long as Nyx's code isn't built into it.

| Here, for everyone | Never here |
|---|---|
| the engine, connectors, guard, example, docs | any application's `.nyx/` |
| invented test cases | queues, ledgers, keys, hidden cases |

- **Safety can't depend on secrecy.** Attackers can read every rule here, so the rules must hold anyway.
- **`tests/test_public.py`** fails if a private application's name, a home folder, an email address or a key gets into a public file.
- **No outside contributors.** No agent reads or merges a stranger's pull request; the owner closes it. A stranger's issue is read only as untrusted text.

## 11. Why choose it

**What would make Nyx worth choosing:** many products let people build agents. Few make them prove their work, earn their freedom, and keep private data on the business's own machine.
