# <img src="docs/nyx.svg" alt="Nyx" height="44">

**AI agents that build your software and run the business around it, on your own computer, inside limits you set.** Every write passes a guard held in code, every action goes into a ledger, and no agent approves, merges or releases its own work.

See it work on made-up applications, with no model, key or account. It needs Linux or macOS, and Python 3.11 or later:

```sh
git clone https://github.com/hanlexon/nyx.git && cd nyx
python3 nyx.py demo
```

![The output of nyx demo --list, its eleven parts, and of nyx demo cycle: a cycle, the inbox, a refused yes, the owner's yes and its effect, the verified ledger, and a verdict whose reason becomes a lesson.](docs/demo.svg)

## What it is

Nyx is an AI operator for a small or personal software business, and the control framework around it: its agents build a software application and operate the business around it, unattended, inside guardrails the owner sets. They do three kinds of work under one guard and one record: engineering (coding, testing, review, maintenance), marketing (social media, content) and business operations (customer feedback and support, reporting). Local models do the bulk of the work at no cost per token, and a frontier model is brought in where a decision is heavy, which keeps the whole economical. Nyx defines no fixed set of jobs: an application declares the jobs it needs, the sources they read and the outputs they produce. Nyx schedules the work, checks every write against a guard implemented in code, records every action in an append-only ledger, and delivers results as proposals: pull requests, issues, replies and drafts. No job approves, merges or releases what it made. The application's own authority does: its people, and its chief, the agent that reviews, fixes and merges what the others propose.

Nyx runs on the owner's own computer, and application and business data stay there. Nyx itself depends only on Python's standard library, git and the operating system. The services a job works with, such as an AI engine, a coding agent or a code host, are the owner's choice, each behind a connector. The agents are pluggable engines, selected per job: a local model, a local coding agent, or, by the owner's explicit choice, a model outside this computer such as Grok, Gemini or Claude, or a cloud coding agent. Each application has a chief, a high-end model in its own agent, which reviews and merges at the code host. Every engine runs under the same guard and the same ledger.

## Architecture

![Nyx architecture: the owner and each application's chief decide. Nyx, on the owner's computer, schedules the agents an application declares, for engineering, marketing and operations, through sense, decide, guard and act. Engines do the work. Proposals go to the code host and effects to outside networks. A merged change returns to the application, and a verdict with its reason returns to the agent that made the work.](docs/architecture.svg)

- The read and decide stages have no write access. Each returns a proposal as data.
- The guard validates the proposal against state it reads itself, such as the changed paths from git. It denies by default.
- The act stage executes an allowed proposal with the one key its connector names, or at the code host with this computer's sign-in, a key the owner keeps, or a GitHub App's token for that one repository and one hour.
- An action derived from untrusted input requires approval by a person before it leaves the host.
- The owner works through a terminal session, plain commands or a local web page. All three call one service layer: queries, commands, and a task put to an agent in the owner's own words. Each command handles one item and passes the guard.

### Pipeline

| Stage | Input | Privileges |
|---|---|---|
| Sense | sources listed by the job | read-only credentials |
| Read | untrusted input | none: no tools, no secrets |
| Decide | typed fields, source code | none that can write outside its sandbox |
| Guard | proposal, changed paths from git | read-only; applies the rules |
| Act | allowed proposal | the one key its connector names |

### Engines

| Kind | Examples | Integration |
|---|---|---|
| Model | [hearth](https://github.com/hanlexon/hearth) or any local server that answers chat completions; outside, Grok, Gemini, Claude or any other, with a key kept encrypted on this computer and a monthly cap | asked with the chat completions request, or with Claude's own messages request; the answer is validated. For a job that changes files, the model works through Nyx's own coding hand: it asks to be shown parts of files and answers with edits, and Nyx reads and writes for it in the task's folder, runs the tests on the change and computes the diff with git |
| Local coding agent | hearth's agent, Claude Code, Codex, OpenHands | a program of its own, preferred to a model for a job that changes files. Started without this computer's keys and, with `sealed = true`, in a room: its task's folder to change, the paths and local ports the owner names, nothing else of the home folder. Nyx computes the diff with git |
| Cloud coding agent | GitHub Copilot | receives an approved issue; opens its own pull request |
| Chief | a high-end model in its own coding agent, such as Claude Code or Gemini's, on this computer or another | reviews, fixes and merges the pull requests Nyx opens at the code host, where Nyx reads the outcome. One the owner names in `host.toml` can be asked with `nyx chief`, and by itself says yes or no to plans and changes and looks at finished goals: always sealed, in a copy of the main branch that it only reads |

### Autonomy modes

Set per job. Each mode includes the permissions of the one before it.

| Mode | Permitted |
|---|---|
| `shadow` | run and store the result locally |
| `draft` | create items, drafts and proposals: issues, pull requests |
| `approve` | carry out effects (a reply, a post, any declared output), each after approval by a person |
| `alone` | carry out without approval the effects the job has earned: 20 in a row by the same engine and model approved unchanged, an output the application and the owner both opened for it, never from untrusted input, at most 3 a day, and only where the effect can be undone |

### Roles

| Role | Definition | Permissions |
|---|---|---|
| Owner | operates the Nyx host | configures limits and engines, stops Nyx, changes a job's mode |
| Authority | accounts named by the application, and its chief | reviews and merges pull requests, approves items |
| Nyx | the framework | proposes, records, denies when a check cannot be completed |

## Plug-in

![An application's plug-in to Nyx: the .nyx folder on the main branch of its own repository, with app.toml, each job's instructions and cases, notes and connectors. The owner and the chief change it through a merge, Nyx reads it from the main branch only, and no agent changes it.](docs/plugin.svg)

Each application has a `.nyx/` directory, in its own repository or in a private one beside it. `app.toml` declares:

- `[authority]`: the people who approve, and the accounts that review and merge;
- `[sources.<name>]`: what jobs read, each through a connector;
- `[outputs.<name>]`: effects outside Nyx, such as a reply or a post, each through a connector and with a daily limit;
- `[jobs.<name>]`: what a job reads, what it makes, its mode and its schedule. Its instructions are in `jobs/<name>.md`, and the cases that grade it in `cases/<name>.toml`;
- `[notes.<name>]`: what is known about the application, in `notes/<name>.md`. A job is told a note only when what it reads holds one of the note's words;
- `[tests]`, `[build]`, `[monitor]`, `[paths]`: test commands, live URLs, protected paths. In `[monitor]`, `alarm` names the output for a letter to the owner when an address is down and when it answers again, sent to `alarm_to` in `host.toml` and to nobody else;
- `[secrets]`: the names of the secrets it needs. Values are stored encrypted on the Nyx host and never committed;
- `[data]`: whether code or business data may leave the host. The default is no, and the guard refuses an outside engine accordingly.

A job makes one of three kinds of thing, and the guard treats each kind identically for every job: items, reports and drafts stay inside Nyx; issues and pull requests are proposals; a declared output is an effect, carried out on the owner's yes to its exact content, or alone by a job that has earned it. A source or output Nyx has no connector for is supplied by the application in `.nyx/connectors/`.

What operations work on is read the same way: a mailbox, issues, pages and feeds, JSON files in S3, a server that speaks MCP. Mail is answered after a yes to the exact letter.

Marketing through social media is a set of such jobs: plan, write, publish, listen, measure. Nyx has connectors for Mastodon, Bluesky, X and a Facebook Page; at TikTok it reads the figures and puts photos in the owner's inbox as a draft; for RedNote and Reddit it writes the post and the owner posts it by hand; and one tool of a server that speaks MCP can be an output too. Each account is one output with a daily limit, and every post and reply is released by a yes to its exact text, until the job has earned acting alone. Nyx reads `.nyx/` only from the default branch.

A public repository exposes `.nyx/` to everyone: it must not contain secrets or customer text. To show nothing of it, keep it in a git repository of its own, which need never be pushed: `nyx add ~/code/my-app --settings ~/private/my-app`.

## Improvement

![How a job improves in Nyx: an agent does its job, the guard decides on what it proposes, the chief or the owner judges the work with a reason, Nyx keeps the record, and the owner decides what the job learns. Lessons return to the agent on every run.](docs/learning.svg)

- A job's record is counted from people's verdicts, per job, per engine and model, and per version of what the job is told. An earlier version that did better is named; going back is a merge. Four in five wrong, of five or more judged, puts the job in shadow.
- The reason given with a verdict is kept as a lesson. A job is told it only after the owner's yes, and only where its engine runs on this computer or the owner named that engine: `lessons = ["<engine>"]` in the application's table in `host.toml`. What was learned from strangers' words or private data, or holds a key or a mail address, never leaves; the ledger holds the ids of what does; gradings, comparisons and studies send none. A lesson expires when the job's instructions change.
- `nyx study <application> <job>`, and the loop once a week, has a model on this computer read what people and reviews said of a job's changes, name each kind of fault that came back in three or more of them, and propose one lesson against the first. A lesson a model wrote is told only after a clear win on the job's cases and the owner's yes. Each lesson already told is measured against the job without it, where the job's engine runs on this computer and its cases are no coding tasks.
- `nyx case <id>` prints a judged item, a pull request too, as a case for the job's case file. `nyx cases` says for each job how many it has, how many a change to it needs, and how many more judged items could give. `nyx compare` runs a job's cases under its present and under changed instructions, three runs each, and measures the present ones twice to know the noise.
- A coding engine whose change breaks tests, or proves nothing, is asked once more with the reason. Nothing that still fails is proposed.
- No agent edits `.nyx/`, the guard, the limits or the cases. New instructions reach a job only through a merge.

## Usage

Requires Linux or macOS, and Python 3.11 or later. No dependencies.

You start Nyx: open it from its icon, or with `nyx desktop`. Its agents work while it is open and stop when it is closed; what fell due meanwhile is done at the next start.

```sh
python3 tests                                  # run the test suite
python3 nyx.py install                         # once: make nyx a command of this account, in ~/.local/bin
nyx demo                                       # what Nyx does, part by part, on made-up applications; no model needed; --list names the parts, and nyx demo <part> runs one
nyx init <account>                             # write this computer's settings
nyx desktop --install                          # list Nyx among this account's applications, with its icon
nyx connect                                    # every engine, key, code host and watcher this computer names or could name, and what each still needs
nyx connect engine claude-code                 # an installed coding agent, or a model with its key (claude, grok, gemini, openai): tried once, then listed
nyx connect engine hearth                      # the models of Hearth on this computer: with a strong model as chief to plan and review, they build, and no key is needed; it also hears and speaks, so you can talk with your chief
nyx connect engine claude-code-strong          # the same program asked as a strong model, for the jobs that plan or decide: no key
nyx connect job my-app planner claude-code-strong   # one job done by one engine and by no other; --order gives it back to the order in host.toml
                                               # in Nyx's window, Team shows who does what, suggests an engine for each job with the reason, and how many tasks are built at once
nyx new ~/code/dates "a page that shows today's date"   # begin an application from your words: a git repository with one commit, four short questions, a .nyx with every job off, and the next steps; nothing is opened at a code host
nyx open ~/code/my-app "a faster search"        # open a project that is there with what you want of it: a few questions, then its chief approves the plan, has it built and merges what passes, and asks you only what it can't decide; its settings stay on this computer and nothing is written into the project. The same at the page, where an idea alone is enough too: What do you want to build?
nyx deploy my-app                              # what is live and what is not yet; with the commit it names, puts exactly that one live, with your own command, after its tests held. The same at the page: Launch
nyx background on                              # go on working, and watching what is live, while no window of Nyx is open; off ends that
nyx add ~/code/my-app                          # list one that holds its own .nyx; one with no .nyx is not added yet, and the next step is named; or nyx add owner/name, or the https address of its repository, and Nyx clones it into a folder of its own
nyx survey ~/code/my-app                       # what it is, how it is built and tested, kept as a report by a model on this computer; it changes nothing
nyx draft ~/code/my-app                        # Nyx's template as its .nyx, every job off, on the branch nyx/draft-nyx; fill it in, push it and merge it, then pull the main branch into the folder
cp -r examples/template/.nyx ~/code/my-app/    # the other way, in place of survey and draft: copy the template, edit app.toml, commit it to the main branch
nyx add ~/code/my-app                          # again, once its .nyx is merged: now it is listed
nyx connect app my-app                         # its keys are asked for and kept; each source, output and its code host is asked once, with nothing sent
nyx connect account                            # choose from the accounts that can be connected, by number, and be taken through it step by step
nyx connect account my-app https://bsky.social/@name.example.com   # an account at Bluesky or Mastodon, or a Facebook Page as https://graph.facebook.com/<page id>: its key is asked for and tried, its settings go on a branch only you push and merge
nyx connect account my-app https://x.com/name  # an account at X: you sign in in your browser, through an app of your own there, and Nyx renews the sign-in; X charges for each use
nyx status                                     # how everything stands; nyx stop halts everything, nyx resume lets it run again
nyx remember "<words>"                         # a note for every application, told to engines on this computer; nyx forget <number> removes one
nyx                                            # open Nyx in its window; type / in its field for the commands there
nyx session                                    # the same work in a terminal, for a computer with no screen; nyx session my-app is of that one application
nyx cases examples/template                    # grade every job on its cases, with an engine named in host.toml
nyx update                                     # move to the newest version, once its own tests pass here
nyx uninstall                                  # remove what makes Nyx run; --purge removes its keys, record and settings too. It lists every path, then asks
nyx help                                       # these; nyx help all lists every command, for scripts
```

With an engine called `strong = true` in `host.toml`, each item that needs you leads with one suggestion: which answer that engine would give, why, and what would make it wrong. It answers nothing: you decide. While Nyx is open it asks by itself, five times a day for one application at most, or a hundred where the chief you named decides, each asking of an engine outside this computer counted in its monthly cap; `suggestions = 0` under `[applications.<name>]` in `host.toml` switches it off, and with it what the chief decides.

`nyx demo` walks through eleven parts, each on made-up applications of its own. Their list, and the first of them, are pictured at the top of this page.

## License

[GNU AGPL 3.0](LICENSE). Outside code contributions are not accepted. Bug reports are welcome: [CONTRIBUTING.md](CONTRIBUTING.md).
