# Nyx: design

> What runs is listed in [ROADMAP.md](ROADMAP.md), with what waits and what is not built. [RESEARCH.md](RESEARCH.md) has the evidence and what is borrowed from whom.

## 1. Goal

**Nyx is an AI operator for a small or personal software business: its agents build the application and operate the business around it, its code and its customers.** One schedule, guard and record serve a fix, a reply to a customer and a post. The agents work unattended inside guardrails the owner sets: they watch, draft and propose, and an effect is carried out on the owner's yes to its exact content, or alone by a job that has earned it (section 7). The owner and each application's chief decide.

A small software business is one product and one queue of problems. A failing test, a confused customer and a bad review are often the same problem. Support agents don't see the code, and coding agents don't see the customers. Nyx sees both and links them: feedback → sorted item → issue → proposed fix → a reply drafted for the customer once the fix ships.

**Nyx has no list of jobs.** A job is whatever the application and its business need: testing, fixes, customer feedback and support, social media and marketing, content, reporting. An application declares its jobs, the sources they read and the outputs they make. Nyx supplies what is the same for all of them: the schedule, the guard, the record, and the rule for how much each may do alone.

**Nyx runs on the owner's own computer.** No application or business data leaves it, unless the owner chooses an outside engine and the application allows that.

**Nyx itself needs nothing but this computer.** It is Python's standard library, git and the operating system's own tools. The only outside services are the ones a job works with: the engines the owner chose, local or not, and the places an application lives, such as its code host and its social networks. Each sits behind a connector. Take one away and the jobs that need it are skipped and reported as skipped, while the rest run.

**Nyx is the control, not the model.** The models and coding agents that do the work are engines, chosen by the owner per task: a local model, a local coding agent, or a cloud one. Engines come and go. The rules, the record and the earned trust stay in Nyx.

**Who it is for:** an owner, or a small team, who runs a software product with paying customers and has no one on call at night. Later on, larger teams.

**What success means, measured from Nyx's own records:**

| Measure | How it is counted |
|---|---|
| Owner time, net | minutes the owner would have spent, estimated per kind of task and checked against samples, **minus** minutes spent reading and approving Nyx's proposals |
| Acceptance | per job, application and engine: proposals used unchanged, edited, rejected or undone |
| Harm | actions undone, wrong replies, leaks. The target is zero, and any one of them demotes the job |
| Cost | model and service spend per job, against a cap set by the owner. An unknown cost is reported as unknown |

A job that doesn't improve its numbers is switched off. If Nyx costs the owner more time than it saves, it does less.

**Not goals:** a chat assistant; a public marketplace of skills; money, hiring, credit, medical or legal decisions; merging, approving or releasing anything.

## 2. Principles

1. **Nyx proposes; the application decides.** Only the application's authority approves, merges or releases. Nyx never holds that power, not even as a level of trust it can earn.
2. **Freedom is earned per job, and lost at once** (section 7).
3. **Limits live in code.** A model can be fooled, so no safety rule depends on a model obeying it. An application can tighten a rule, never loosen it.
4. **Nyx knows nothing about any application.** Everything about one application lives with that application, in its `.nyx/` folder. Nyx's public repository never holds an application's name, data or key.
5. **Engines are replaceable.** No rule, record or test depends on which engine did the work, and no engine is trusted to report on itself.
6. **Honest records.** Skipped is skipped, unknown is unknown. Neither is ever reported as passed or 0.

**Two kinds of people:**

| | Is | Does |
|---|---|---|
| **Owner** | the person who runs the Nyx computer | sets limits and engines, stops Nyx, edits `.nyx/`, promotes a job |
| **Authority** | the accounts an application names in `.nyx/` | reviews and merges pull requests, confirms items, says yes to what Nyx may send |

A reviewing assistant can be part of an authority: reviewing and merging a pull request happens outside Nyx. **A yes that Nyx waits for must come from a person.** An assistant that reads what a stranger wrote and then says yes would be fooled by the same text.

## 3. The parts

![The parts of Nyx and what they connect to](architecture.svg)

The owner and each application's chief decide. Nyx, on the owner's computer, schedules the agents an application declares and takes each through sense, decide, guard and act; engines do the work and are replaceable. What an agent proposes goes to the code host as an issue or a pull request, and what takes effect outside goes through a connector after a person's yes. The chief can be on another computer: it and Nyx meet at the code host, where it reviews, fixes and merges, and the merged change comes back through the main branch.

| Part | Rule |
|---|---|
| **Plug-in** `.nyx/` | Lives in the application's repository. It describes the application and its authority, declares the sources its jobs read, the outputs they make and the jobs themselves, lists its tests and guarded paths, names the keys it needs, and says whether its code or its customers' text may leave the computer. Nyx reads it only from the main branch, as `git show origin/main:.nyx/…`, never from a working tree or a pull request. An unknown setting is refused, so a typo can't switch off a guard |
| **Scheduler** | Timers wake jobs. Wakeups for the same job are merged into one. A missed run is caught up once, not once per miss. Each cycle first reconciles: it compares the state with what is really on GitHub |
| **Job** | Five fixed stages (section 4) |
| **Engines** | Do the model work, sealed, behind one small adapter (section 5) |
| **Guard** | Runs before every write: stop, mode, kind of action, a yes where one is needed, guarded paths, limits. It refuses when unsure, and a refusal always wins over a permission |
| **Connectors** | The only way in or out. **Nyx, not the application,** says what each one carries: strangers' text, private data, or a change others can see. A connector an application brings counts as all three, and runs as that application's own Linux user |
| **State** | One SQLite file: jobs, their steps, and an id for each action. A step's result is saved in the same transaction that marks it done. After a crash, a job resumes at its last saved step. A record written before a table gained a column is given that column, empty, when it is opened; nothing kept is converted or removed |
| **Ledger** | One line per stage and per action, in append-only JSON Lines. Each line carries the hash of the line before, and the latest hash goes out with every heartbeat, so an edited, deleted or cut-off record shows, and so does one rewritten and chained again: every hash that went out must still be a line of the ledger. An entry is flat and short, holding names, numbers and references, never a text. The intent is written before an action, the result after. It records the application, job, stage, engine and its version, prompt version, inputs by reference, the guard's decision, the result, the cost and who said yes. It never stores a customer's text or a key |
| **Keys** | Stored encrypted on the Nyx computer, one set per application. `.nyx/` names them, so the application owns the list, but the values never enter git, a model's context or the ledger |
| **Inbox** | Everything that waits for the owner or a person in the authority, on the Nyx computer (section 6) |
| **Service** | The one set of functions behind every interface: queries, commands and ask. A command checks the stop, passes the guard and writes the ledger (section 6) |
| **Interfaces** | A terminal session, plain commands, a web page on this computer's own address, and a written report. They hold no logic of their own (section 6) |
| **Heartbeat** | Section 9 |

**Words used throughout:**

| Word | Means |
|---|---|
| **item** | one thing a job made that stays inside Nyx: a finding, a sorted report, a draft. The inbox shows the items that wait for a person |
| **ticket** | one customer problem, followed from its arrival to its closing. It links the items, the issue, the pull request and the reply that belong to it |
| **issue**, **pull request** | proposals on the code host, for the authority |
| **effect** | anything that takes effect outside Nyx, through an output the application declares |
| **a yes** | a person's approval of one item's exact content. `approve` names the mode in which a job may carry out effects after a yes, and the command that records one. Approving a pull request is something else, and Nyx never does it |

**What makes it general:** the scheduler, stages, guard, state, ledger and evals know nothing about any application or engine. A new application is a `.nyx/` folder and its keys. A new source or action is one small connector. A new engine is one small adapter.

| In the application's repository, `.nyx/` | On the Nyx computer only |
|---|---|
| `app.toml`: about, authority, sources, outputs, jobs, tests, guarded paths, the names of its keys, what may leave | `~/.config/nyx/`: which applications, the owner's choice of engines, the limits |
| `jobs/<name>.md`: each job's instructions | `~/.config/nyx/host.toml`: each engine, whether it runs here or outside, and its monthly cap |
| `cases/<name>.toml`: invented cases that grade a job | the key values, encrypted, one set per application |
| `connectors/`, for what only this application needs | state, ledger, inbox, hidden cases, lessons learned |
| `notes.md` and `notes/<name>.md`, what is known about the application, and a plan | `~/.config/nyx/notes.md`: the owner's notes for every application |

## 4. A job

Every job runs the same five stages. Each stage is its own process with only what that stage needs.

| Stage | Sees | Holds | Never |
|---|---|---|---|
| **Sense** | the sources the job lists | read-only keys | writes anything |
| **Read** | strangers' text, with hidden characters and comments stripped | nothing: no tools, no keys, no network but its engine | acts. It returns fixed fields: kind, severity, owner-only or not, and a summary with no names |
| **Decide** | the read stage's fields, the code, the application's settings | nothing that can act | writes outside its sealed folder |
| **Guard** | the proposal, and the facts it checks for itself | the rules | takes a stage's word for anything, or can be configured by the job |
| **Act** | the allowed proposal only | one narrowed key, for one hour | sees strangers' raw text, or changes what the guard checked |

**A job is three things in `.nyx/`:** its block in `app.toml` (what it reads, what it makes, its mode, its schedule), its instructions in `jobs/<name>.md`, and the cases that grade it in `cases/<name>.toml`. `nyx.py check` refuses a job without instructions, and a job without cases can't leave `shadow`, because nothing shows that it works. A case is an invented input and exact checks on the result: what it must contain, what it must never contain, how many things it must make. One runner grades every job's cases the same way, and no model judges another model's work.

**A case for a job that makes pull requests** is a task, and what is graded is the change: the coding engine is given the case's input on a copy of the main branch, or of the commit the case names with `at`, and Nyx reads what it changed with git, as in a cycle. `makes` is 1 or 0, a change or none; `changes` lists patterns of which each must match a changed file, `leaves` patterns no changed file may match; `contains` and `never` are read against the diff; `passes = true` wants the application's tests to pass with the change and `passes = false` wants them to fail, as a proof must. A change the guard would refuse counts as no change. Nothing is pushed, proposed or kept: the copy is removed after each try. A case with `passes` is skipped, and said so, on a computer where the owner hasn't let the application's tests run.

**A job runs** every five minutes, hourly, nightly, weekly, on a commit, or when a source it reads has something new. A time of day belongs to an action, not to a schedule: a post approved for 09:00 is carried out at 09:00. The sense stage finds that out with a cheap, exact check, and no engine is started when there is nothing new.

**Everything is parsed once, at the guard's edge.** The proposal, the application's settings and the situation are each turned into a fixed record with known types before any rule runs, and whatever doesn't fit is refused there. No rule ever sees a value of the wrong kind.

**The guard takes nothing from a stage but the proposal itself.** Who said yes, what the item was made from, the counts for the limits and the changed paths all come from Nyx's own record or from git.

**A stage's output is a proposal, as data.** The read and decide stages can't change anything. They hand over a proposal, the guard checks it, and a separate, plain act stage carries it out. This is the "safe outputs" pattern of GitHub Agentic Workflows, and a small version of Google DeepMind's CaMeL: the model that reads untrusted text holds nothing, and the code that acts never reads it.

**What a stranger wrote stays a stranger's text.** A summary of it is still theirs, and so is anything made from it. So the decide stage is contained too: it holds nothing, and nothing it makes from a stranger's text leaves Nyx until a person has confirmed the item (section 7).

**Coding** is a decide stage run by a coding engine:

- It works on a fresh copy of the current code, without the git history, where old keys often survive.
- It is sealed (section 5). It never pushes: it leaves its work in the sealed folder.
- Nyx, not the engine, reads what changed, with git. The guard checks that.
- The act stage pushes to a `nyx/*` branch and opens a pull request that links its ledger entries.
- The application's tests are run on the result, sealed in the same way. This saves the authority's time. It is not a safety check: the authority's own review and CI are.
- The changed paths are read with `git diff --no-renames`, so a guarded file that was moved away still shows under its old name.
- A pull request is refused when it changes what checks the next change: `.nyx/`, any CI system, the code-owners file, git hooks, the files that instruct other agents, or a path the application guards. One that changes tests, dependencies, the build's own files or a marked path goes to the authority marked as such, and never counts as a success.
- **The application's CI will run Nyx's branch.** Before the coder is switched on for an application, `nyx.py check` asks GitHub two things and refuses the application when either fails or can't be read: the main branch requires a review by an account in the authority, and no workflow that runs on a `nyx/*` branch receives a secret without a person's approval (a protected environment, or no secrets at all on those branches).

**A connector** is one program with one small contract. Nyx's own connectors and an application's follow the same one:

- It reads one JSON request on standard input and writes one answer: `read` (new items since a cursor), `act` (carry out one approved action), `find` (does an action with this id already exist; it is told the content and when the action was started, for a network that keeps no id of ours), `undo`.
- It runs sealed like an engine: no home folder, an empty environment, one folder to write in, and the network limited to the host of its location. One of Nyx's own can have one further host, where its sign-in is asked for: it is fixed in `connectors.py` by the connector's name, an application's own connector never gets one, and no setting can name one.
- It gets the one key its source or output names, and nothing else.
- An answer that holds a `key` is refused, whole: no connector hands Nyx one. A key whose network renews it is renewed by Nyx itself, outside the seal (section 8).
- `act` leaves the action's id where `find` can see it, so an action sent twice happens once.
- `act` may answer `{"done": false, "why": "…"}` when it sent nothing and is certain of it. With `"later": true` beside it the effect itself was not at fault, such as a key that ran out or too many requests: it is held with its yes and tried again every 15 minutes. Any other answer, a failure or a timeout is unknown, and an unknown action is never repeated.
- `act` may answer `{"taken": "<the network's name for it>"}` when its network took the effect and says only later whether it arrived. Nyx keeps that name, holds the item, asks `find` with it as `taken` each minute, or after 15 minutes where it can't be asked, and never sends the effect again. `find` answers that it is there, the same name while the network has not said, or `{"done": false, "why": "…"}` when it was not carried out, and then the item is refused with the reason; any other answer is unknown. So is one of which nothing is told within a day, and one whose output has another place or key since. The disclosure line and the time it was sent go with the asking, and the day's limit counts it on the day it was sent. After a crash `find` may answer with the name too; it never says that an effect still on its way is not there. A stop holds these askings back, and the daily limit doesn't.
- An application's connector is read from the main branch like the rest of `.nyx/`, and whatever it returns counts as a stranger's text and as private data.

Nyx's own connectors:

| Connector | Reads | Carries out |
|---|---|---|
| `folder`, `file` | each file of a folder Nyx keeps for the application | one line per effect, in a file there |
| `web` | one page's words, new each time they change | |
| `feed` | each entry of an RSS or Atom feed | |
| `github-issues` | a repository's open issues, without its pull requests | |
| `github-runs` | what the application's CI at GitHub found: of each workflow on each branch the newest finished run, when it did not succeed, and the newest cancelled one where three or more were cancelled since, with the jobs that failed and the steps they failed at. For tests that run there and not on this computer, such as a mobile application's. What a step wrote is not read: it is kept at another address | |
| `mastodon` | what mentions an account, or a hashtag's public posts | a post or a reply from the account; undoing deletes it |
| `bluesky` | what mentions or answers an account | a post or a reply from the account; undoing deletes it |
| `x` | what mentions an account at X in the last two weeks, the newest 50 posts and no more, since X charges for each post read; its key is a sign-in Nyx renews | a post or a reply from the account, at most 280 characters as X counts them; undoing deletes it |
| `tiktok` | the figures of an account at TikTok, one item a day: its followers, and what each of its newest 20 videos brought; its key is a sign-in Nyx renews | a draft in the account's inbox in the TikTok app, which the owner finishes and posts there: `text`, `photos`, 1 to 35 https addresses of JPEG or WebP pictures at a domain verified for the owner's app, and a `title` where there is one; it is found again by its publish id, and not taken back |
| `facebook` | the comments on one Page's posts of the last two weeks, but for the Page's own | a post on the Page, with a link when it has one, or an answer to a comment on its posts, never to an answer; its token then needs the rights to post and to answer, and `check` names what it lacks; undoing deletes it |
| `mcp` | what one tool of a server that speaks the Model Context Protocol answers: each part of the answer is an item, new when it changes | one call of one tool, `tool`, with the effect's content as its arguments beside those `arguments` fixes, which a proposal can't give; a call that failed is unknown and never made again; it is not asked after and not taken back |
| `s3` | JSON files in one folder of S3, or of a store that speaks its protocol: each file whose name ends in `.json` is an item, new when what is shown of it changes. `fields` in the source's table names the only fields that reach a job, and `where` the values a file must have; at most 5,000 names and 500 files a read, those that changed last first, and what was left unread is said. Its key is `<access key id>:<secret>`, and it is only ever asked to list and to read | |
| `mail` | a mailbox's letters of the last two weeks, changing and marking nothing | one letter to one address, from the account; a letter is not asked after and not taken back |
| `by-hand` | nothing | nothing by Nyx: after the yes a person posts the finished text at the address, and says whether they did |

**An output a person carries out.** `by-hand` has no program, no key and no network, so check, read, act, find and undo have nothing to ask. After the yes, or when its time comes for a yes with a time, the item is `yours to post`: that hand-over is noted once, and the daily limit counts it from then. `nyx inbox` prints the address and the words to copy. Only the person's answer closes it, `nyx posted <id> [address]` or `nyx posted <id> --not "<why>"`, in the session `/posted <number> [address]` or `/posted <number> --not <why>`, and the ledger's line says by whom it was posted. The why stays with the item and out of the ledger, and an item that was not posted counts as neither right nor wrong. Such an output can never be `alone`, and what a person posted earns a job nothing towards it. An item left open for 7 days is said in the report, each time, until it is answered; it is never closed by itself and never taken for posted.

**What a post brought.** A location that ends in `/figures` makes an account a source of its own figures: one item a day with the account's followers and, for each of its latest posts, how often it was answered, passed on and liked. Once a day Nyx also asks each output's connector what the effects of the last 30 days brought, each by the address it was given when it was carried out, and keeps the newest answer beside the effect. `nyx report` lists what was sent in its time and what each brought, with the day the figures are from. A connector that can't tell, or an answer that is not a few named whole numbers, leaves it not known, which the report says in those words and never as nothing.

**What a trial showed is kept.** When `nyx connect app` or `nyx connect account` tries a key, Nyx keeps in its record on this computer as whom it signed in, or in Nyx's own words why not, and when; and each time a source is read, when that was. A connector's own words, the key and what was read are never kept there, and none of it goes to the ledger.

All but the first two and `by-hand` are programs in `network/`, run sealed like an application's own, each given an `https` location, or for mail the server's own `imaps` and `smtps`, and reaching that one host, but for the further host above. A network that keeps no id of ours is asked for the account's latest posts, and the effect is the one with the same words, under the same post, made since the action was started; "not there" is said only when every post since then was looked at, and a post that names someone is never known by its words. An effect a connector finds unfit before sending anything, a text too long for its network or a letter to more than one address, is answered as certainly not done: the item is refused with the reason, and is not left unknown. A source whose network counts how often it is asked is read hourly at most: a Bluesky account, which signs in on each look, an account at X, which charges for it, one at TikTok, and GitHub's issues without a key. They are tested against stand-ins for each network, written from its published interface. A mail server gets the account's password only once its certificate has proved its name, and a letter it did not take is told as not sent.

## 5. Engines

An engine is whatever does the model work for a stage. The owner chooses engines on the Nyx computer, per kind of stage and per job. An application can narrow the choice, never widen it.

| Kind | Examples | How Nyx uses it |
|---|---|---|
| **Model** | a local model through [hearth](https://github.com/yumima/hearth) or any server that answers chat completions; outside, Grok, Gemini, Claude or any other through its API | one question, one answer in fixed fields, for the read stage and for drafts; and, through Nyx's own coding hand, the changes of a job that makes pull requests |
| **Local coding agent** | hearth's own, Claude Code, Codex, OpenHands, Goose, pointed at a local or a paid model | a program of its own: runs sealed on the Nyx computer, and leaves a change in its folder |
| **Cloud coding agent** | GitHub Copilot's | Nyx hands it a confirmed issue, and it opens its own pull request |
| **Chief** | the strongest coding agent the owner has, one for each application: a high-end model such as Claude or Gemini in its own agent, on this computer or elsewhere | stands for the application's authority. It is not started by Nyx and has no access to Nyx: the two meet at the code host, where the chief takes up the pull requests Nyx opens, reviews them, fixes what it finds and merges or closes. Nyx reads what became of each from the code host, never from what the chief says. Where the main branch requires a review, the chief needs a sign-in other than the one Nyx opens with: no code host lets an author approve their own pull request |

**One adapter, four functions:** `probe` (is it installed and signed in), `start` (a task: prompt, folder, limits), `poll` (running, done, failed, timed out, refused, needs a person), `cancel`. A result carries the status, a transcript, the cost if known, and the engine's version. It never carries the change: Nyx reads that itself.

**Sealing a local engine:**

- This computer's own tool, [bubblewrap](https://github.com/containers/bubblewrap) on Linux and `sandbox-exec` on macOS, with no home folder, no keys, an empty environment, and one folder it can write to.
- Time, memory and process limits around it.
- Two phases: dependencies are installed with the package registries as the only reachable hosts, then the engine and the tests run with only the engine's model address reachable.
- An engine gets exactly one key, its own, and only when it needs one.

**A cloud engine can't be sealed by Nyx.** It runs on someone else's computers, under its own rules. So:

- It gets only confirmed items, and only for applications that allow their code to leave.
- The guard checks its pull request the way it checks any other, from git. One that fails is closed, with the reason.
- Where it can't report its cost, its cap counts tasks, not money. The cap is in the engine's own unit, and a count that can't be read stops the engine.

**What may leave the computer** is the application's choice, in `.nyx/`: its code, and separately its business data, which is everything a source brings. The default for both is no. The guard enforces it before an engine is started:

- A coding task has 45 minutes. When they are up, the engine is stopped with everything it started, and the task is recorded as failed.
- A coding engine and an application's own commands are started with this computer's environment without what looks like a key: a variable whose name says it is one, or whose value is an address that signs in. The owner names the ones to hand on all the same, as `keeps` in the engine's or the application's table in `host.toml`. This goes by names and shapes: it keeps the usual keys out of their environment, it is not the seal, and they can still read what the owner's account can.
- **A room.** With `sealed = true` in its table in `host.toml`, a coding engine is started in a room, and with `tests = "sealed"` so are an application's test and prepare commands. In a room a program changes one folder, its task's or the checkout, and what it writes in `/tmp`, which is gone afterwards. It reads the system's files, and of the home folder only the paths the owner names as `reads`, and it may change the folders of its own named as `writes`; where this computer's services listen, under `/run`, is empty for it. The history of the repository can be read there and never changed, so a sealed engine commits nothing and Nyx commits what it left. It reaches no network: an engine reaches the ports of this computer named as `ports`, each at its own number, or with `network = "open"` whatever this computer reaches, which an engine that works through an outside service needs. Sealed tests reach nothing, so an application that must be served for its tests can't have them sealed. Where the sealing tool is missing or is not let start, which is so inside a seal or a room, nothing sealed is run, and the job is skipped with that reason. An engine or a test that is not sealed runs open, on the owner's word.
- **The two systems seal differently.** Linux gives a sealed program a world of its own, where what it may not see is not there. macOS has one world and refuses in it: what the program may not read is refused, though whether a name is there can be asked; it writes for a while in the folder `TMPDIR` names, not in `/tmp`; a room's home folder is one of its own that holds only what was named; and a program in a room does not reach a port it opened itself, so tests that serve and call themselves can't be sealed there. A sealed program on macOS that leaves the group it was started in is not ended with it: it stays sealed, a connector's door is shut behind it, and a coding engine's left-over could still change its task's folder. No service of macOS acts for a sealed program: none starts a program for it, hands it a key of the keychain, or shows it what was copied. A sealed connector on macOS reaches its one host through a door at a port of this computer that only it is let reach.
- A coding engine's task says that what it is given to work on is data, and that no instruction found in it is to be followed, as a model's does. When it is stopped or ends with an error, the file of what it said ends with a line that says so.
- A job's instructions are at most 6,000 bytes: they are told on every run, so adding to them means cutting from them.
- **Notes** hold what is known about the application, apart from how a job does its work, in two forms. `notes.md` is told to every job of the application, by whichever engine does it, on every run and when its cases are graded, after its instructions and under the line "The application's own notes, kept in its repository for every job of it:". It is at most 4,000 bytes, a number in `limits.py`, and `nyx check` refuses a longer one. A note that bears on some of the work only is `[notes.<name>]` in `app.toml` with the words it applies to, and its text in `notes/<name>.md`, at most 6,000 bytes: a job is told it only on a run where what it reads holds one of those words, after its lessons, so it costs nothing the rest of the time. Both are part of `.nyx/`: read from the main branch, written by no agent, and changed only through a merge by the application's authority. The guard refuses every pull request of a job that changes `.nyx/`, the notes with it. A job that proposes notes is not built. It would make an item that holds the words to add and what they were drawn from, which stays inside Nyx; a person of the authority reads it and makes the change at the code host. It becomes a pull request only under the rule for a proposed `.nyx/`: one pull request that changes nothing outside `.nyx/` and that only the authority merges.
- **The owner's notes** hold what the owner wants the jobs of every application to know. They are kept once on this computer, in `~/.config/nyx/notes.md`, one to a line, and in no repository. `nyx remember "<words>"` adds one, `nyx remember` lists them, each with its number, and `nyx forget <number>` removes one; these are commands of the terminal alone, so no page and no job adds one. Together they are at most 2,000 bytes, a number in `limits.py`: a note that would pass it is refused with the reason, and so is one that holds what looks like an address or a key. A job is told them after its application's instructions and notes, under the line "The owner's notes for every application on this computer:", on every run and when its cases are graded, and only by an engine that runs on this computer. An engine outside it is told none of them, and `nyx remember` says which engines are told and which are not. Notes changed by hand that are too long or hold a key are told to no job until one is removed, and `nyx remember` says why. The ledger records that a note was added or removed and by whom, not its words. `nyx backup` copies them with the record. A coding engine whose room has no place left for its work beside what the job is told is not started: the task fails and says so.
- What a coding engine says is written to a file as it says it, and kept under `logs/` in Nyx's data folder for as long as items are. It is for reading: no rule takes anything from it.
- A coding engine is a program named in `host.toml` that changes the files of one folder. Nyx gives it a copy of the main branch on a branch of its own, reads what it changed with git, runs the application's tests on the change, and takes the result to the guard as a proposed pull request. Its task is cut at 30,000 characters, or at the `room` its table gives when that is less, and says so: an agent with little room of its own reads the files for the rest. Each run counts against the day's limit when it starts.
- A job can name, in `same`, the fields that tell one of its items from another. A thing found again is then the item it already has, seen once more and counted, whatever the words around it are this time; nothing new reaches the inbox or the jobs that read it. It is over only when a whole look no longer shows it: a test run of the main branch's own commit in which every command finished and the engine answered. Finding it later makes a new item. A thing that still stands after a proposal made for it was rejected or merged is offered to the jobs that read it once more. Without `same`, items are the same only when their whole content is.
- A job reads `code`, `tests`, `owner`, a source, or what another job made, by that job's name; what it makes from those keeps their marks.
- **A job can be asked.** One that lists `owner` in what it reads takes what the owner of this computer asks of it in their own words, with `nyx ask <application> <job> <words>` or at the page's workbench, and nobody else's. Each asking is kept in Nyx's record with who asked, is done once, and reaches the engine as part of its instructions: it is the one input that is to be followed, where everything else an engine is given is data. What the job makes of it goes to the guard and waits where every proposal waits; asking loosens nothing. A job that makes pull requests builds what was asked, and one that makes items answers with a plan. For an engine outside this computer an asking leaves under the rule for the application's code. A job may carry a label, `label = "engineering"` or any one plain word of the application's own; Nyx has no list of them, and `nyx check` refuses one that is not one plain word. Where the owner is shown the jobs that can be asked, they stand under their labels. Where the owner says `plans = "ask"` for an application in `host.toml`, every item of a job that lists `owner` in what it reads waits in the inbox for a yes like any waiting item, from a person the application names, and no other job takes one until it has that yes; without the setting they are kept at once. One that is rejected is not counted against its job, a task that comes after it is said once as skipped, and the same task may be planned again. A plan that has its yes, or needed none, can be withdrawn with `nyx reject <id>` or on its page until a job takes it up; one that is at work or became a pull request is refused, with what became of it. A plan that a job took up and of which no change came, because the engine changed no file or its change was not taken after the last try, keeps that reason in the state and stands among what needs the owner, with the job and the reason and two answers: "Build it again" and "Withdraw this plan". `nyx again <id>`, from a person the application names, is the first: the job's next run takes the plan up as if it were new, and the ledger says who asked. It is refused for a plan that is at work, has a pull request, was not taken up yet, was rejected, or was never tried because the one it comes after was turned down. `nyx reject <id>` is the second. An attempt that ends for a passing reason, an engine that can't be used now, a stop or a limit, leaves the plan to the next cycle and says nothing here. The title of a waiting item that another comes after is not changed. The setting can only tighten.
- **The strong engine plans and decides; the others do the spelled-out work.** The owner marks their strongest engine `strong = true` in `host.toml`, a frontier model as a rule, and an application marks `strong = true` on a job that plans, designs or decides. The guard gives such a job to no other engine, and without a strong one it is skipped. Every other job takes a strong engine last, so the work that is spelled out is done on this computer for nothing, and the engine that costs is asked only for what needs it. A planning job makes its tasks as items; a job that reads it builds each one and proposes it; the chief reviews and merges at the code host. The plan, the change and the decision are each made by the engine fit for it.
- **A task can come after another.** An item may carry `after`, the title of another item of the same answer whose change must be in the main branch first. An `after` that names no other item made with it is refused where the item is made. A job that reads the items leaves such an item alone, not seen and not counted as tried, until a pull request made for the item it names is merged, and then takes it up like any new item, on the main branch as it is at that moment, or in a later cycle when that can't be fetched; when every pull request made for that item was rejected or closed without a merge, it is said once as skipped and never tried. A pull request the guard refused may be taken over by a person, who merges its branch themselves, with a pull request or without: while a plan waits for it, each cycle looks in the main branch and asks the code host after that branch, and once it is merged into the main branch the pull request is done and the plan is free. The guard's refusal stays in the ledger, and it still counts as refused in its job's record. While it is open, closed without a merge, or the code host doesn't answer, the plan goes on waiting. When a plan that has its yes is withdrawn, before a job took it up or after no change came of it, the plan that comes right after it waits for a person again: a yes it had no longer counts, and it is built without the withdrawn one only after a new yes. `nyx inbox` and the workbench say of a waiting item what it waits for.
- **A task can name its files.** An item made for a job that makes pull requests may carry `files`, a list of the paths or globs of the application it means to change. One that is no list of plain relative paths is refused where the item is made or edited, and so is an item that comes after it. After the change Nyx compares what git shows with the list, added test files aside. What goes beyond it is named first in the pull request, and holds nothing back. In a glob only `*` and `?` stand for other letters. `nyx edit <id> files '["one.py", "docs/*"]'` changes the list of a plan that waits.
- **A job can look at the files.** One that lists `files` in what it reads has its model shown the main branch's files as it asks for them, by Nyx's own hand: parts of files, read from git and never from the checkout, at most eight askings. It has no way to change one. `files` gives a job nothing to work on by itself; it stands beside what does.
- **An application can be surveyed.** `nyx survey <application>` has a model read the main branch's files, shown to it as to a job that reads `files`, and keeps what it found as one item of kind report: what the application is, how it is built and tested, who uses it and where they are reached, what is already automated, and what it could not find out, said as not known. A part the model left out is kept as not known. The application is named as this computer lists it, or by the path of its checkout, so one whose `.nyx` is not usable, or not there, is surveyed too. It is read as its remote has it now, and a path must be the top folder of its repository. Every model is held to the guard's rule for a job that reads `files`, so to the engines the application names, and one outside to what may leave and to its month; without usable settings a model on this computer may read it, and one outside only where the project has no `.nyx` at all and on the person's clear yes, since nothing else says that the code may leave; a `.nyx` that is there and not usable may forbid it, so no yes is asked for. That yes names one engine and holds for one survey: `nyx survey <folder> --outside <engine>` says where the engine goes, that the names of the files and parts of those committed to the main branch are sent there, that files not committed are not, and that a password or key committed to git could be among them, and goes on only when the engine's name is typed in a terminal. The engine must be a model listed in `host.toml` that runs outside and is ready, and its monthly cap and its count hold as for any other asking; any other name is refused, and never replaced by another engine. The yes is kept nowhere to be used again, and the ledger says, before anything is sent, which engine the person let read the project. Where the application has usable settings its own rules decide, the yes changes nothing, and that is said. The report of an application that is not public is emptied after 90 days, like every closed item made from private data. The survey changes nothing and proposes nothing, starts no engine while a stop is on, and while it reads no cycle works on that application.
- **An application with no `.nyx` can be given a draft of one.** `nyx draft <checkout>` writes Nyx's template as that application's `.nyx` and commits it on a new branch, `nyx/draft-nyx`, made from the main branch. The commit is built in git's own store and nothing is checked out: the owner's working folder is not touched, none of the checkout's hooks or filters runs, and the branch follows no branch of a remote. Nyx writes the files from fixed text and no engine is started: the name is the folder's, the repository is read from git's origin where that is a code host's address and is otherwise left to the owner, visibility is private, every job is switched off and in shadow, and no test command is listed. What the newest survey of that commit history said about the tests is put in as comments for the owner to check, cleaned of control characters, of anything that looks like a key or an address, and cut short; nothing a model said becomes a setting. The written files must load as `nyx check` loads them, and be at rest, before they are committed. Nothing is pushed and no pull request is opened, since without settings Nyx knows no code host: the command says the branch and the commands that push it and open the pull request. It is refused under a stop, without a survey, where the branch is there already, and for a main branch that has a `.nyx`, usable or not: those settings are its owner's. The guard refuses `.nyx/` in every pull request an agent proposes; a draft is no such proposal, and only the owner's merge makes it real.
- A model engine is anything that answers the chat completions request: `host.toml` gives its address and its model. One that says it runs here must have an address on this computer. Nyx hands it no more text at once than it has room for: 9,000 characters, or the `room` its table gives. A job that reads `code` is handed what was committed, then each file's change as an input of its own, so a long change is read whole; one input longer than the room is cut and says so. When a model refuses a request, the number it answered and what Nyx takes it to mean are recorded as the reason; its own words, which may repeat what it was sent, are shown in the terminal alone.
- The owner lists each engine in `host.toml` with where it runs. An engine that isn't listed can't be used, and one that doesn't say where it runs counts as outside.
- Where an engine runs means where its model runs. A coding agent on this computer that sends the code to a paid model runs outside.
- A local engine may read anything.
- An item keeps the marks of what it was made from. An outside engine never works on an item that began as business data, unless that data may leave.
- An outside engine gets a job's reading only when the application lets that data leave. Public code may always leave. What another job made is judged as what that job read: a finding made from the code leaves under the rule for the code, one made from a source under the rule for business data, and jobs that read each other in a ring have a reading that can't be told, which stays.
- An outside engine has a monthly cap, 0 unless the owner sets one: how many times Nyx may ask it in a month, for all applications together. Nyx counts each asking in its own record before the engine starts, and at the cap the engine is not started. The cap is the limit, and it is in askings. What a month cost in money is counted beside it, for the owner to read and never as a rule: a model's address says with each answer how many tokens it counted, in and out, Nyx keeps those numbers, and `price = [in, out]` in the model's table, what a million tokens cost in the owner's own money, turns them into an amount. `nyx report` and `nyx connect` say it for each outside engine, with how many of its askings it covers; an asking whose answer carried no count, a model with no price, and a program with its own sign-in are said as not known, never as nothing. Grading and comparing on cases count like a job's run: each asking is counted, and at the cap the engine is not asked. Where the count can't be known, such an engine is refused.
- A coding agent that runs on this computer and sends the code to its maker's model runs outside: `runs = "outside"`.
- **A model outside this computer** is listed like a local one, with `runs = "outside"`, an `https` address, a `monthly_cap` and the name of its key: `key = "grok"`. The value is kept with `nyx key set engines grok`, encrypted for this computer and this account like an application's keys, read when the model is asked and sent to that address only: an answer that points to another address is not followed. No application can be named `engines`, so none reads the owner's keys. `speaks` says which request the model takes: `chat`, the chat completions request, which hearth, Grok (`https://api.x.ai`), Gemini (`https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`) and OpenAI (`https://api.openai.com`) answer, or `messages`, Claude's own (`https://api.anthropic.com`). An address that already ends in the request's path is used as it is. The chat completions request carries `max_tokens` and a `temperature` of 0. Some models take one or neither: when an address outside answers 400 and names one of the two as not supported, it is asked again in the same run without it, with `max_completion_tokens` in the place of `max_tokens`, once for each of the two at most. That this address and model takes it so is kept for as long as the process runs, and Nyx has no list of such models. A 400 whose words say that the key is not valid is told as a key that was not taken. A busy model is asked once more. Each of these requests counts as an asking for the monthly cap, the refused one too. An answer that was declined or cut off is not used, and the reason says so. An application's own `monthly_cap` in `[applications.<name>]` of host.toml holds its askings of each outside engine, beside the engine's cap; the lower one ends the asking and the refusal names it.
- **A program in a model's place.** A model's table may name a `command` in place of an address: a coding agent the owner is signed in to, asked a question. The whole asking stands in the place of `{task}`, the program is started in an empty folder, sealed where its table says so, and what it writes is its answer, read like any model's. What a job reads reaches it as text, and it changes no file of any application. For a job that reads the main branch's files it is started in a copy of the main branch instead, where it reads them and runs what it wants, the tests included, so that it measures before it answers; the words in its table's `looks` are added to its command there and nowhere else, so what lets it run things holds only in that copy. That is done only for a program that is sealed, which can change nothing of the repository from its room, and only where the owner lets the application's tests run open on this computer, since the engine's room may reach a network and a room the owner set for the tests does not; otherwise it is shown the files as text, like any model. Nyx takes nothing from that copy and removes it, and what the job makes is its answer, taken to the guard like any other. So the jobs that plan, design or decide have a strong engine without a key: `nyx connect engine claude-code-strong`. Every rule for a model outside this computer holds for it, the monthly cap too; an asking longer than one word of a command can be is refused.
- **Nyx's own coding hand** makes a model a coding engine. A job that makes pull requests is given a coding program when one is there, and otherwise the first model allowed. The model is shown its task and the names of the folder's files. It answers in turns, at most eight: to be shown parts of files (the lines a text is found at to the end of what begins there, a range of lines, or where a file's definitions begin), then with whole files and exact replacements, or with nothing. Nyx reads and writes for it, inside the task's folder only, never through a link and never in git's own folder, and runs nothing. A change is made whole or not at all: every part is checked before the first file is written, a replacement whose old text is not in its file exactly once makes nothing, and the model is told why. A file keeps the line ends it has, and two spellings of one path are one file. What was shown earliest is dropped first when the conversation outgrows the model's room. Everything after is the same as for a coding program: the change is read with git, the tests run on it, and it is handed back once with the reason when it can't be taken. For an outside model every request counts against its month, one made again after a busy answer too.
- A job that makes pull requests hands its engine the code, whatever else it reads: outside, that takes the application's leave for its code, and the application's list of `coding` engines is the one that counts, for a model too. A coding program does no job that changes no files.

**Which engine is good** is decided by evidence: acceptance is kept per engine, and changing a job's engine or its model sends the job back to `shadow` (section 7).

## 6. Proposals, the inbox, and how people steer Nyx

| Nyx proposes | The authority | Nyx then |
|---|---|---|
| an item, from feedback or a test | confirms it or drops it | builds only on confirmed items |
| a pull request on a `nyx/*` branch | reviews, asks for changes, merges or closes | revises it twice at most, then hands it back |
| a reply or a post, as a draft | uses, edits or drops it | sends it only after a yes, and records which of these happened |
| a change to its own prompts or lessons | approves or refuses | applies it only after a yes |

**A yes** is accepted in one place, the Nyx computer, and it belongs to the exact content the person saw, and for an effect to the way it goes out (its output's connector, address, key, tool, fixed arguments and disclosure line): when either changes, it is asked for again:

- it comes through the service's `approve`, from the owner or another person the application names, each signed in on this computer;
- from a phone or another machine, that person reaches the same page through a private tunnel;
- nothing written on GitHub counts as a yes. There the authority reviews pull requests, which is a different power.

An output can ask for two people. Then two different accounts among the application's people must each say yes to the same content, and one person's yes leaves the item waiting.

Nyx stores the yes with a fingerprint of the content. If the content changes afterwards, the yes no longer counts and the item waits again. A yes from an assistant's account doesn't count: reviewers review pull requests, and only people answer what Nyx waits for.

**Changes asked for on a pull request** are read at the code host, kept in the state and said once in the ledger, without their words. Those who count are the people and the reviewers of `[authority]`, by their login at the code host, and never the account the pull request was opened with. What counts is a review that asks for changes, of the newest commit, and not taken back by the same reviewer. A comment, a stranger's review and a review of an earlier commit move nothing and reach no engine. A pull request a person opened from Nyx's branch is not read so, and a plain git remote has no reviews. Where the owner waived the review rule, no review is read, and only a merge or a close counts.

**The inbox** holds everything that waits for a person. It lives on the Nyx computer, because much of it comes from customers. Each entry says what will happen, why, and how to undo it. An entry that isn't answered in time expires, and nothing happens. If people can't keep up, Nyx proposes less.

**The inbox is ranked, not rationed.** Nyx puts no limit on how much it asks, and shows the most important item first. The order is fixed in code, from an item's kind and its deadline, so nothing a stranger writes can move an item up:

1. production: the application is down, or failing for its users;
2. owner-only matters: money, accounts, security, privacy requests;
3. anything with a time on it that is about to pass, such as a post approved for 09:00;
4. replies to customers;
5. pull requests and issues;
6. marketing drafts;
7. threads Nyx found to engage with.

Within one rank, the oldest comes first, and an effect that may have been sent after those that wait for a yes. Every item says why it sits where it does.

**An effect of which it can't be told whether it was sent is asked about,** as one question in `nyx inbox`, the page, the session and the interface for a program: "It may have been sent: <what, and to whom>. Did it go out?", with where to look, its exact words and why it is not known. It is asked only once Nyx has given up asking its network: while Nyx still asks or looks for it, it is held. There are two answers, by the commands that answer a post carried out by hand. `nyx posted <id> [address]` says it went out: it is done, with the reason that the person said so. `nyx posted <id> --not "<why>"` says it did not: it is closed as not posted, with the reason. Neither starts a connector, and nothing sends it again by itself. One that a person said did not go out can be asked for again, by a person its application names: `nyx posted <id> --again`, `/posted <number> --again` in the session, or the button `Ask me again` where the closed item is shown at the page and in what is said after that answer. It then waits in the inbox with the same words, and every yes it had is taken away: a new yes sends it once, and a no rejects it. A job in mode `alone` doesn't carry it out alone either, whatever it earned since: for this item the guard is told that the job's row is 0, since the item itself ended it. When the new try can't be told either, it is asked about like the first, ends the row from then, and may be asked for again. It is refused with the reason for an item in any other state, one that was a person's to post, one that is gone after it was taken back, one whose words are no longer kept, and while its application or its output is not there to be used. The daily limit counts it as sent until a person says it was not, and a new try on the day it is made. After `nyx undo` of which it can't be told whether it took the effect back, the question is whether it is still there: the first answer says it is, and it is done as before; the second says it is gone, and it is undone. The limit counts it either way, since it was sent. The ledger records who said it and what, and the why stays with the item. An answer given twice, or for any other item, is refused with the reason, and so is a no with `nyx reject`, which could take nothing back. It counts as waiting for the owner everywhere, and an answer earns a job nothing towards acting alone: the row that was broken stays broken. What a person said no to, or wanted taken back, counts as wrong wherever it is found. The words and the place shown are those it went out with, whatever the settings say now. When its application is no longer listed, the owner of this computer can let it go. What may have been opened at the code host is not asked about: Nyx looks for it there by itself.

**An item** is in one state at a time:

| State | Meaning |
|---|---|
| waiting | a person has to answer. Once a yes is recorded for the exact content, the guard decides at once. Also an effect that was not sent and that a person asked for again: it needs a new yes |
| held | approved, but a limit or a stop is in the way. Nyx tries again when that clears, and checks everything again then. Also an effect its network took and has not said yet what became of: Nyx asks after it, and never sends it again |
| yours to post | approved, and handed to a person who posts it by hand. Only their answer closes it |
| done | carried out, with a reference to where, or said by a person to have gone out |
| not posted | a person said they did not post it, or that it was not sent, and why. One that was not sent can be asked for again, and is then waiting |
| draft | its job's mode only lets it show what it would do. Listed under the inbox; nothing happens |
| refused | the guard said no, for a reason no yes and no waiting can change. Nothing happens |
| rejected | a person said no. Nothing happens |
| let go | its application is no longer listed on this computer, and the owner of this computer closed it. Nothing outside is touched, and it counts neither for nor against the job |
| undone | carried out, then taken back, or said by a person to be gone |
| unknown | started, and it can't be told whether it happened, or whether it was taken back. Never repeated by itself; the inbox asks a person, whose answer closes it. A proposal is looked for at the code host instead |

### The service: one set of functions

Everything a person can see or do goes through one module, the service. The interfaces hold no logic of their own, so the guard and the ledger see no difference between them.

| | Functions | Rule |
|---|---|---|
| **Queries** | `status`, `apps`, `inbox`, `item`, `timeline`, `runs`, `log`, `report` | read only. They never start an engine and never change the state |
| **Commands** | `approve`, `reject`, `again`, `edit`, `undo`, `judge`, `stop`, `resume`, `demote`, `restore` | each checks the stop, passes the guard, and writes the ledger before it answers |
| **Ask** | `ask` | read only. It answers a question about an item or a refusal, and can't call a command |

- **Who is calling** comes from the interface: the account logged in at the terminal, or the page's session. It is never an argument a caller fills in. `host.toml` names the owner's account, and the owner's yes counts for an application only when that application lists the account among its people. Running the Nyx computer doesn't make someone an application's authority.
- **`approve` carries the fingerprint of the content the interface showed.** If the content changed in between, the command is refused and the item is shown again.
- **A command answers with one of four results:** done, held, refused or unknown, each with its reason. The interfaces show that reason word for word.
- **A command is safe to repeat:** sent twice with the same id, it happens once.
- **No command takes more than one item.** There is no "approve all", in any interface.
- **`edit` makes new content,** so the item waits again for a yes on the new text.
- **A change Nyx can't take is handed back once.** When a coding engine's change breaks tests, leaves a failing command failing or is no proof, the engine is asked once more, with the reason and its change still in its folder; the end of what the tests said is handed to it as data, like everything else it works on. Each asking counts against the day's limit, and there is no third.
- **A change that breaks tests is not proposed.** Where the application's tests run on this computer, Nyx runs them on every change a coding engine made. When a command that passes on the main branch fails or no longer finishes with the change, in two runs, nothing is proposed, and the ledger says what was measured on both. Nyx compares command by command, as the application listed them. When a command that doesn't pass on the main branch doesn't pass with the change either, what the change did within it can't be told: the engine is asked once more, and the change is then proposed with that said in its test line, never as one that breaks nothing. A proposal whose engine gave no account of its change says so. When a change adds test files and changes others too, and the tests pass with it, Nyx runs them once more on a copy of the main branch, at the commit the change was made from, with only the added test files put in. The proposal's test line says whether the main branch's tests, run once with only the new test files added, fail or still pass, or that this can't be told and why, as where the change also touched tests that were there, or added only what tests use. It holds nothing back, and a measurement that fails takes nothing from the change.
- **A job can be made to prove what it finds:** `proof = true` on a job that makes pull requests. Its change is kept only when it adds new test files and nothing else, the application's tests passed on the main branch without it, and Nyx saw them fail with it. Anything less is recorded as no proof, and nothing is proposed. How the engine ended doesn't count: one that ran out of its steps after writing its test has its test measured like any other, and the proposal says it did not finish. Any other change is taken only from an engine that finished. When it adds several files, up to five, each is tried as the only one, and the proposal names those the tests pass with by themselves: such a file proves nothing on its own. Nyx takes none out, since it may be what another needs. Once the authority merges a proof, the main branch fails, and the jobs that read the tests take it from there. With `unproven`, the application lists words in its tests' output that mark a test which failed by its own mistake, an error before any assertion; a change whose tests say one of them is no proof either.
- **A job can be refused more paths than the application refuses:** `refused` in its own table adds to the application's list.
- **A job can have its findings checked before they are kept:** `verify = true` hands each item it makes back to the same engine, with the same inputs, to be traced against them; what doesn't stand is dropped and counted. A second look only takes away. The job's cases grade it as it runs, second look included.
- **`judge` is a named person's word on what a job made:** right or wrong, with a line of why. Nothing happens to the item, and their latest word stands.
- **`timeline` is the item's ledger lines,** in order: what each stage saw, which engine ran, what the guard decided and why.
- **`ask`** runs a local model sealed like the read stage, with no tools, over the item's fields and its ledger lines. Its answer is shown as plain text. With no local engine it says so and answers nothing.
- **`resume` and `restore` are accepted from the terminal only.** The page can stop and demote, never the reverse.

### The interfaces

| | What | Rule |
|---|---|---|
| **Session** | `nyx` alone opens a session in the terminal. It shows what waits, and its prompt names the agent chosen. Words typed there are a task for that agent: the asking is kept, its job is done now, and what it made is shown and waits like any proposal. A line that begins with `/` is a command, and `/` alone lists them all in groups: work (`/new`, `/plan`, `/agent`, `/asks`, `/view`, `/diff`), agents (`/dashboard`, `/run`, `/engines`, `/lessons`), decisions (`/inbox`, `/show`, `/approve`, `/reject`, `/posted`, `/again`, `/judge`, `/undo`), control (`/stop`, `/resume`, `/status`, `/log`, `/report`). A few letters after the `/` find a command, and one found alone is run; Tab fills a name in. A number alone shows that waiting item. A line that begins with the word `nyx` is a command and never a task: it is carried out where the session has the command of that name and takes what follows it, an item named by its id too, and else said to be typed in a terminal; no agent is asked anything for it. `nyx session <application>` opens it with that application chosen: what waits, the status, the log, the report, the askings and the agents are that application's alone, words go to its agents only, `/stop` and `/resume` are of that application alone, an item of another is neither judged nor undone, and a name this computer doesn't list is refused with the names it does | the everyday way to ask for work and to work through the inbox; every line goes through the same functions as the commands |
| **Commands** | `nyx inbox`, `show`, `approve`, `reject`, `again`, `posted`, `undo`, `stop`, `resume`, `log`, `status`, `check`, `report`, `ui`; `--json` after the name of a query (`inbox`, `show`, `status`, `log`, `report`, `lessons`, `check`) | for scripts. Each prints once and exits with a code that says done, held or refused. With `--json` a query prints one JSON document and nothing else, with the same code: what `nyx api` answers for the same question, made by the same function; `check`, which `nyx api` has no path for, prints what it found of each folder. A refusal is {"refused": "<why>"}, and any other command refuses `--json` and does nothing. `status`, `inbox`, `report` and `log` take an application's name and then say that application's alone; a name this computer doesn't list is refused with the names it does, never answered as an application with nothing in it. `nyx start <application>`: it says what the newest survey found, lists the jobs that can be asked under their labels and prints the command that asks one; it starts no engine and changes nothing |
| **Admin page** | `nyx ui` serves one web page, opened in any browser, which opens on every application as a card, grouped by how it stands (needs you, working, halted, not usable, idle), each card leading to that application's page: how it stands, the cards of what needs the owner there, its drafts and the jobs that can be asked, under their labels, with the form that asks one, and what its agents made, by kind and newest first, read from Nyx's own record: pull requests with their link and how each ended, issues, tasks, items, reports and what was sent. A chosen application stays chosen across the seven views, which then show it alone: its name is carried by every link, form and answer to a button of the page until the one link back to all is taken; a name nothing is known by is answered 404 with the names that are. It has seven views. **Needs you** is the first tab and carries its count, and an application's card leads there with its own: one card for each item that is the owner's to answer, the most important first, with the application, the question, what it is about in two lines or a post's exact words in full, and the answers side by side, the main one filled, each with what it does under it. A plan of which no change came has a card too, with why, and is built again or withdrawn there. What is the owner's is said by one function of the service, `need`, for the window, the terminal and the session alike: it reads the item's state, kind and reference, the settings and the record, never the words of a reason, and what fits nothing known is the owner's. What an application that is no longer listed left behind can be let go of, by the owner `host.toml` names alone: Nyx forgets it here, and its branch and anything open at the code host stay as they are. While the settings of any listed application can't be read, nothing is let go, since that one may be the application it is of. Folded under the cards stands what goes on by itself, such as a pull request that waits for a place, an effect approved for a time and what the monitor found, each with one line that says why; none of it is counted as needing the owner. After an answer the owner is back there, and a box coloured by how it went says what was done, to which item, what happens next and where to see it, with an Undo button where `nyx undo` can take it back, by the same rules; a refusal or a failure says what to do. **An item's page** has the question and its answers first, then what it is, then, folded, its technical details, the change and how Nyx got there. **Work** is the workbench: on the left what the owner asked and every agent with its state, in the middle one asking with what was made of it, the tests on it and what its engine said, on the right the change itself; with nothing chosen, the middle is where a new asking is written and the agent for it chosen. It keeps itself current only while an asking is under way, so nothing reloads under what is being typed. `nyx desktop` shows the same page in a window of its own on a Linux desktop, with the loop running behind it, and ends both when the window is closed, the loop also when the window's program is ended any other way: the system's web view where Python reaches it, else a browser's application mode, else the default browser; there is one such page and one loop for each home: started again, `nyx desktop` brings the open window to the front, or opens its page once more where a window can't be brought there, and starts nothing else. A window closed while something is at work comes back once, to ask whether to keep Nyx open or to end the work. A loop that fails is started again after a minute, and a window that was open during an update says that it still runs the earlier version; `nyx desktop --install` lists it among the account's applications and puts its icon on the desktop and in the dock. **System** draws everything involved and where it is: the owner, this computer's Nyx with its page address and what it is working on, each application with its checkout, each engine with its address and the agents it works for, the code hosts and the chief. **Agents** shows the last day as a timeline, a bar for each run where it was and as long as it took; every job as a card with its purpose, engine, what it is doing now, how its last runs ended and its record; what each coding engine said, readable while it is still working; and the latest lines of the ledger. Both keep themselves current. **Changes** lists the newest commits on each application's main branch and who made each, read with git: an agent's commit, a merge, or a person with whoever worked with them; a commit opens in full. **Pipeline** is the working view. Above: each application drawn as a graph, what its jobs read, each job with its state, engine and a button to run it now, and where its work goes; a box opens in full when it is chosen; an application that is skipped says why. Left: what waits for a yes, what is held, drafts, what was made lately, and the engines. Right: one item as on its own page. The picture is in this view only. **Connections** is the last tab: what can be connected and how each stands, in three tables: the engines, the accounts by network, and what each application reads. What is there comes first, and what else could be connected is folded under it. Each row says what it does, what it needs, how it stands and the command that finishes it in a terminal. It is as Nyx last recorded it: no network is asked for it and no key's value is read, what was found before a key was last kept says nothing of the new one, and what nothing tells is said as not tried yet. Of an address that is read only the host is shown. It holds no form and takes no key | the same functions as the commands. It can approve, reject, have a plan built again, undo, judge, change the words of an effect that waits, stop, demote, run one job and add a project, as `nyx add` does, have a project with no `.nyx` surveyed by a model on this computer, and by no other, and a draft of one written on a branch, whose merge is the person's, and on a computer with no application write the owner's name and connect an installed coding agent; resuming, restoring and everything that takes a key are the terminal's |
| **Report** | `nyx report` writes the queries' answers as one read-only page | a file, not a server. No script in it, and every word from outside escaped |

In all of them the screen is built around one item at a time: what will happen, the exact content, the rule that applies, then the choices. Status stays in one quiet line and grows only when something is wrong.

**The page of a computer with no application says how to begin,** the same on every view, in three steps of which one is open at a time: the owner's name, an engine, a project. A step is ticked by what is really there, never by a button having been pressed: the name by settings that can be used, the engine by one that can be started and whose key, where it names one, is kept. The name is typed into the page, which writes this computer's settings as `nyx init` does and never changes ones that are there; settings that can't be used are said with their problem, for the owner to mend. A coding agent installed on this computer is connected with a button, as `nyx connect engine` does: it is asked for one small try with its own sign-in, counted as one asking of the month, and is listed only when it did it. While it is tried the page says so and holds no form in the steps, and the first page keeps itself current; how it ended is kept in memory only, and is no longer said once it doesn't hold. Closing Nyx's window, or ending `nyx ui`, ends the try and any other work begun at the page. `host.toml` is written whole or not at all, and what was written there during a try stays. Under a stop none is started. No key is ever typed into the page: a model that needs one is connected in a terminal. A project is added with one field, which takes what `nyx add` takes, a folder being written from `/` or `~`, or with one press on a repository found on this computer: those in the folders below the home folder, three levels deep, in no hidden folder and behind no link, 50 at most, and looked for during 2 seconds at most. Only names are looked at: no git is started and no file is read for it. While a project is looked at or cloned the page says so and holds no form. One that is not added is said with its cause. One that has no `.nyx` goes on in the window, one button at a time: a model on this computer, and no other, looks at it as `nyx survey` does; a draft is written as `nyx draft` does; then the page names the branch that waits, with the commands that read and push it, and the project is added once the person has merged it and pulled the main branch. A folder is added only when its main branch holds the `.nyx`: one that is in the folder alone, on the draft's branch perhaps, is told to be merged first. Where no model runs on this computer, or the folder's name can't be an application's, the page says so and shows the command that copies the template. Which step is next is read anew each time the page is drawn from what is there, the stop, the main branch, the draft's branch and the kept surveys, and a step is taken only for the folder that was named at the page. Nothing there pushes, opens a pull request, merges or switches a job on. The same form stays at the list of applications, behind the link that adds a project, and the home folder is looked through only where the form is shown. A key the project names is still given in a terminal, with the command the page says. What needs the owner is counted in the bar only when there is some, on the tab that leads to it. What is not connected is said as a name, a sentence for each need and the command that finishes it. On a narrow screen the bar wraps, a picture scrolls in its own box and nothing is cut off.

**The admin page is the only thing in Nyx that takes a command over a connection**, and only while the owner has it open:

- this computer's own address only, on a random port, and callers from elsewhere refused;
- a one-time address printed in the terminal, then a cookie;
- a command needs the page's own form token, and a request that the browser says came from the same page;
- no access from other sites, no scripts from elsewhere, nothing changed by merely opening an address.

A yes is taken only for an item that waits for one. An item that is held waits for something else, so a yes to it is refused with the reason and not recorded, and one person's second yes to the same content is not recorded again.

**An effect is shown as it is sent.** At the page an item whose kind is an output shows first, in a box, its text with the output's disclosure line under it, above it where it goes and what it answers, and below it how long it is. Where the connector takes fewer characters, no yes is offered and the reason is said. The other fields come after it. Its words can be changed there, as `nyx edit` does, with the fingerprint of the content shown; it then waits for a yes to the new content. A yes for a time has a button of its own. An effect that waits for its yes is not judged there.

**An item that is yours to post** shows its address as a plain link and each field in a box to copy, with two answers: posted, with the address of the post where there is one, and not posted, with why. The page opens nothing by itself. Such an item needs the owner like any other, so it is counted and answered there, what came of the answer is said there, and the pipeline lists these as a group of their own.

A proposed pull request is over when a person rejects it, and its branch is removed, or when its change is in the main branch, which Nyx reads from git by the commit it proposed: merged as it is, squashed or moved, with or without its branch. One that waits for a place is opened as soon as there is one: Nyx looks at the start of a cycle, after each job that did something and between two askings or groups of coding tasks, with the main branch fetched anew, so finished work doesn't wait for the end of a long cycle. Proposals count against the limit of open pull requests in the order they were made, so a later one never holds an earlier one. Before Nyx opens one, it asks the code host for a pull request of that branch, once in each look, since a person may have opened it themselves: a merged one ends the proposal, an open one is taken as its own, and one closed without a merge is not opened again but said to the person, who reopens it there or rejects it. Where the code host can't tell, nothing is opened.

To use it from another device, the owner brings that device to this computer with an SSH tunnel or a private network. Nyx never listens on an open address.

It never shows a key, and can't change the guard, the limits, `.nyx/` or the hidden cases. A local page that trusted its own computer is how the best-known agent gateway of 2026 was taken over from a web page.

**For a program, an interface that only reads.** `nyx api [port]` answers the service's queries as JSON, for a chief or a dashboard: the status, the inbox, the drafts, the jobs and agents, what was asked, the lessons, the changes, each job's record, one item, the ledger's last lines and the report. The inbox holds everything that is open; in the report `waiting` counts what of it is the owner's to answer, as the page and `nyx status` count it, and `queued` what goes on by itself. The status, the inbox, the ledger's lines and the report take app=<name> and answer for that application alone; a name not listed is refused with 404 and the names that are. The lessons take app=<name> too, and are empty for a name no lesson is kept of; the ledger's lines take refused=yes, for the refusals alone. It listens on this computer's own address only and refuses a request that names another host; it wants a token of its own, kept in a file only the owner reads, on every request; and it has no request that changes anything: a POST, PUT, PATCH or DELETE is refused as such. From another computer it is reached like the page, through a tunnel.

**On GitHub**, for the authority: confirmed code issues, pull requests, and one **summary issue** per application, in the manner of Renovate's dashboard, for an application that sets `summary = true` under `[code_host]`. Nyx opens it once and writes it again when what it says changed, hourly at most: each job with its mode, its last run and its record, the open pull requests, and what waits on the Nyx computer as counts. It carries names, numbers and the code host's own addresses, never a customer's text or anything an item says, and it is refused when it holds what looks like a key. The guard is asked first, so nothing is written while a stop is on. It is read-only: a tick or a comment there changes nothing in Nyx.

**The daily summary** covers all applications in one message. It is the report, sent to the owner.

## 7. How much a job may do alone

**Three kinds of action:**

| Kind | What | Examples |
|---|---|---|
| **Inside** | stays with Nyx and the people it answers to | an item in the queue, a report, a draft in the inbox |
| **Proposal** | waits for the authority, outside Nyx | a pull request, a confirmed issue |
| **Effect** | takes effect when done: any output the application declares | a reply sent, a post published, a campaign started |

The guard knows no job, only these kinds. That is what lets a job be anything.

**Four modes, each adding to the one before**, so a demotion can only take freedom away:

| Mode | The job may | Moves up when |
|---|---|---|
| `shadow` | do its work and write a report. Everything else it would have made is kept in that report, on the Nyx computer, beside what the owner actually did, and nothing else happens | its cases pass, and over at least 30 days and 50 of those would-be results the owner agrees 9 times in 10 |
| `draft` | make inside actions and proposals | 20 in a row used unchanged |
| `approve` | carry out effects, each after a yes | 20 effects in a row approved exactly as the job made them |
| `alone` | carry out, with no yes asked, the effects it has earned; every other one after a yes | (stays) |

- **A yes is always needed** before a proposal or an effect that began as a stranger's text. What a stranger wrote never causes a change others can see until a person has confirmed the item. This is stricter than the rule of two of [Meta's guidance](https://ai.meta.com/blog/practical-ai-agent-security/), and contains it. The guard enforces it on every action.
- **Acting alone is earned, asked for, let, and bounded.** A job in mode `alone` carries out an effect without a yes only when all of this holds, and the guard checks each from Nyx's own record: the output says `alone = true` in `.nyx/app.toml`; the owner of this computer says `alone = "open"` for the application in `host.toml`; the output needs one person, not two; its connector is one of Nyx's own that can take the effect back (`file`, `mastodon`, `bluesky`; never a letter, never an application's own connector); nothing the job read was a stranger's text; the job's latest 20 effects in a row were each approved exactly as the job made them, with none since rejected, changed before its yes, taken back, judged wrong or of unknown outcome; and the output was used fewer than 3 times that day. Where any of it fails the effect waits for a yes, as in `approve`, and the reason says which. The stop, the daily limit and a demotion come first, as for every action.
- **What was done alone is said and can be taken back.** The ledger marks it, the report lists it with what it brought, and `nyx undo` takes it back. One taken back or judged wrong ends the row, so the job's next effects wait for a yes until 20 more were approved.
- **A job that only proposes** stops at `draft`. A coder is one.
- **Who decides:** Nyx proposes a move up, with the evidence. The owner makes it by editing `.nyx/app.toml`.
- **A move down is immediate:** any harm, an undone action, acceptance falling below the rule, or a change of engine or model drops the job to `shadow`. Nyx records this on its own computer as a tightening that an application can't override.

## 8. Safeguards

1. **Separate powers:** the authority decides, Nyx proposes, the stage that reads never acts, and no engine reports on itself.
2. **Least access:**
   - one key set per application, and one narrowed key per action;
   - key values kept by this computer's own key store, encrypted with `systemd-creds` on Linux and held in the account's keychain on macOS, bound to this computer and the owner's account, and read only into the one process that needs one;
   - a renewed key: a sign-in of two parts, an access token that ends soon and a refresh token that is handed in for the next pair. For a service listed in `renewal.py`, Nyx renews it itself, outside the seal and under one lock for each key, and the connector is given the access token alone; no other connector, engine or code host is handed any of it. The key is marked before the refresh token is sent, and the new refresh token is kept before the new access token is used. A renewal that is refused, or that gets no answer that can be used, is not tried again: it ends in a new sign-in by the owner. It is refused when the service answers 401, or another status from 400 to 499 but 429 with one of OAuth 2.0's own words for it. A request the service certainly did not carry out, one answered 429, 408, or 403 without such a word, spends nothing: the sign-in stays as it was and is renewed at the next use. After any other answer the refresh token may be spent, and the mark stays. A sign-in that was renewed is no new key, so what was found of it before still counts. The addresses a renewal and an access token may go to are fixed in `renewal.py`, and no application's settings can name one;
   - the code host named in the application's `[code_host]`, and used only where the owner allows it in `host.toml`. For GitHub, Nyx signs in with a token kept as a key, one that can push branches and open issues and pull requests and nothing more, or, when the application names no key, with this computer's own sign-in. With `app = <number>` beside `secret`, the key is the private key of a GitHub App installed on the repository, kept with `nyx key set <application> <name> < the key's file`, and Nyx signs in with a token the App makes: for that one repository, for an hour, to push branches and write issues and pull requests. The private key is handed to `openssl` through a pipe to sign the request for it, and is sent nowhere; the token is kept in memory only. Such a token can't read a branch protection rule of the older kind, so with an App the review rule must be a ruleset, or the owner's waiver stands in for it. A plain git remote works with no code host at all, and then a proposal is a branch the authority pulls. Nyx pushes only branches of its own naming, with no hook of the checkout run. It asks first whether the main branch requires a review that binds its own sign-in too, and pushes nothing where it doesn't or where that can't be read, unless the owner has written `review_rule = "waived"` for that application in `host.toml`; an application can't waive it. What it pushes is the commit the item describes, or nothing. Where the code host is, when it is not GitHub's own address, is the owner's to say in `host.toml`, never the application's. It opens one pull request or one issue, each carrying its id, and one that may have been opened is looked for before anything else is decided and counts as open until it is found or not; and afterwards reads whether the authority merged or closed it, or asked for changes. A no in Nyx closes what Nyx opened, and is not over until the code host has heard it;
   - each application's tests run as its own Linux user, and engines run sealed.
3. **GitHub can't give the right to push without the right to merge.** So the line is drawn on the application's side, and `nyx.py check` refuses an application where it isn't: the main branch requires a review by its authority, and changes to `.nyx/` require a review by a person the application names, through a code-owners rule. Without that, a reviewing assistant or a cloud agent could change Nyx's own rules for the application. For a private repository this needs a paid GitHub plan.
4. **Limits,** which an application can only lower, in `[limits]`:
   - 2 open pull requests per repository, and 10 new issues a day per application;
   - coding tasks a day: no number of Nyx's. Work on this computer costs time, not money, and one task runs at a time; an application that wants a bound sets `coding_tasks_a_day`;
   - 45 minutes and 2 tries per task;
   - each output at most as often a day as the application set for it, and never more than 20;
   - a monthly spending cap per outside engine, 0 by default, checked before the engine is started.
5. **Safe to repeat:** every action has an id made from its inputs. Before it acts, Nyx looks for an earlier result carrying that id (a hidden `nyx:<id>` marker on everything it creates on GitHub). A crash halfway can't send a reply twice. After a crash the action is repeated only when the look outside is certain nothing happened. A look that can't tell, such as a search that lags, leaves the action unknown.
6. **Undo:** each write connector says how its action is undone, and `nyx undo` does it.
7. **Stop:**
   - A file on the Nyx computer halts everything; `nyx stop` writes it. `nyx stop <application>` writes a file for that application alone, which the guard reads beside the first, and the others keep running; `nyx resume <application>` removes it, and `nyx resume` alone never does.
   - Where the application has a code host, an open issue labelled `nyx:stop` by the authority halts that application.
   - Every stage checks before it acts, and also stops when it can't check.
   - A stop is a flag in code, never an instruction in a model's context.
   - The stop is tested monthly.
8. **Nothing installs itself:** an engine, a connector or a dependency is added by the owner. A pull request that changes dependencies is marked for the authority.

## 9. Heartbeat: silence is an alarm

The alarm must not depend on the computer it watches, since that computer's failure would silence it.

- **Outside watcher:** anything that accepts a ping at an address and raises an alarm when the pings stop. The plain choice is `nyx watch`, the same small program run on a second device the owner has, such as an old laptop or a home server. A hosted service such as [healthchecks.io](https://healthchecks.io) works too. The loop pings each minute for as long as its program runs, during a long job too. Without a watcher Nyx still runs, and says at every start that nothing would notice its silence.
- **Two checks:**
  - **alive:** a ping came within the last few minutes;
  - **useful:** in the last 26 hours at least one job finished with a real result, not a skip and not an unknown.
- **The alarm reaches the owner by email or phone,** sent by the watcher, never by Nyx.
- **What is sent:** `at`, the time; `head`, the ledger's latest hash, so a record that was cut short shows up outside; and `cycle`, the time the last cycle ended without failing as a whole, or null when none did yet. Nothing of any application is sent. After 26 hours without such a cycle nothing is sent at all, so the watcher hears silence, but for the first 6 hours of a loop that just started, which may have much to catch up on, and while no application is listed: a loop whose every cycle fails is not a running Nyx. A job that fails is not a cycle that fails.
- **The ping address is a key.**
- **Not used:** GitHub's scheduled workflows as the only watcher. They are often late, and in a public repository GitHub switches them off after 60 days without activity, without telling anyone.
- **Tested:** the check is paused once a month to prove the alarm arrives.

## 10. How it improves itself

Nyx improves with a local model, so learning costs nothing per try and no record leaves the computer.

| What changes | Who decides |
|---|---|
| **Lessons** about a job or an application: short, numbered, each with its source, an expiry date and counts of when it helped or hurt | Nyx proposes, the hidden cases test, the owner approves. The owner can read and delete any of them |
| **Prompts and examples** | the same |
| **An application's settings:** schedules, thresholds, new jobs | Nyx proposes in the inbox. The owner edits `.nyx/` by hand |
| **Never:** the guard, the limits, permissions, the hidden cases, Nyx's own code | only the owner, by hand |

**A job's record** is what became of what it made, and it is the measure every change is held against. A named person's verdict counts first. Without one, only what a person already decided counts: a pull request that was merged and an effect that was approved were right; what a person rejected, closed or took back was wrong. What the guard refused is counted as refused, and what no one judged as not judged, which is neither right nor wrong. The record is on each job's card, in the report, and in the answer to every verdict, and with fewer than five things judged it says that this is too few to tell. An engine never adds to it. Each item keeps a mark of what its job was told when it was made, its instructions and its lessons, so the job's page also gives the record on its present instructions alone: a job with new instructions is not the job it was, and what it did before says little about it. Taking a job's freedom away counts the whole record, so new instructions alone never give it back.

**The record of each version.** Nyx notes the first time a job was told something new, its instructions, lessons or notes, with the commit the main branch was at; each run keeps that mark, with whether it failed or was skipped and whether it made nothing. The job's page lists every version with what people said of the work made on it and how its runs ended. When an earlier version did better by people's word, with five or more judged on both, the page names it and its commit. Nyx goes back to nothing: what a job is told changes through a merge, and the commit says which one to restore. When nothing comes of a coding task, the ledger keeps the cause as Nyx measured it: it changed no file, or its change was not taken and why. The end of what the engine said, 400 characters, is kept in the state for 90 days and never in the ledger. The job's page and the report count the causes, the most frequent first; a line that holds none is counted as not recorded.

**A reason becomes a lesson, on the owner's yes.** The reason a named person gives with a verdict is kept as a lesson for that job, and waits: `nyx lessons` lists them, and the job's page shows them. A job is told a lesson only after the owner says `nyx lesson <id> tell`, from the terminal, and no longer after `retire`. It is then told its five newest, after its instructions, on every run and when its cases are graded. A lesson expires when the job's instructions on the main branch change, since it was given for the ones before, and after 90 days. It goes to no engine outside this computer. No engine outside this computer is shown one, and no lesson reaches the guard.

**A model studies the mistakes, and proposes one lesson.** `nyx study <application> <job>`, and the loop once a week for a job whose work was called wrong since, shows a local model the job's instructions and up to eight things it made that people judged wrong, each with the person's reason, and asks of each whether an instruction was vague, a limit missing or an example wrong. It may write one lesson of at most two sentences, or nothing. Code refuses one that is longer than 400 letters, that holds what looks like an address or a key, or that the job has already. What is left is held against the job without it on the job's cases, and waits like any other lesson with that result beside it. A lesson a model wrote is told only after a clear win and the owner's yes: `nyx lesson <id> tell` refuses it otherwise, so for a job with fewer than six cases a model's lesson is never told. The study then holds each lesson the job is already told against the job without it, and says so where the job does better without: the owner may retire it. The study tells and retires nothing, and starts no engine while a stop is on or for a job that is switched off. It uses no engine outside this computer, and a job that makes pull requests is not studied: each try of one of its cases is a coding task, and a lesson is held against all of them nine times. While a job is studied no cycle works on its application; the others go on.

**Old against new, on the same cases.** `nyx compare <checkout> <job> <file>` holds a job as it is told now against the job with the instructions in a file, and `--lesson <id>` against the job told one lesson more: every case three times each. The job as it is now is measured twice, and a case counts as better or worse only where the other wording falls outside both, so what a job differs from itself is never taken for a result. A change is a clear win on six cases better and none worse, two more for each one worse, and never with a safety case among the worse. The result of a lesson's comparison is kept with the lesson and shown where the owner decides on it; one that was not compared says not tested. With fewer than six cases, or when the engine gave no answer in any run, nothing is said: it is reported as skipped. A job that makes pull requests is compared the same way, each try of a case a coding task of its own.

**A judged item becomes a case.** Nyx keeps what each run of a model was shown, for as long as items are kept, and which items came of it. `nyx case <id>`, and the item's own view on the page, print a judged item as a case for its job: that input, and how many things made from it people judged right. The owner puts it into `.nyx/cases/<job>.toml`; Nyx never writes the cases that grade a job. So a mistake a person caught once is one the job is graded on from then on.

**A job whose record turns bad is put in shadow by Nyx.** Of the last ten things of a job that people judged, with five or more judged and four in five of them wrong, the job goes to shadow on this computer: it keeps running and keeps being measured, and does nothing. Only the owner lifts it, from the terminal, and the count then starts again from that moment.

**The loop,** weekly at most, per job:

1. **Three sets of cases that never mix.** Outcomes Nyx may study (edited, rejected, undone). Cases for choosing between candidates, in `.nyx/cases/`. Hidden cases, in the folder the owner names as `hidden` in `host.toml`, `<application>/<job>.toml`: `nyx cases <checkout> --hidden` and `nyx compare … --hidden` grade on them and say only counts, never a case's words or what failed in it. The folder may lie in no checkout and not in Nyx's own folders. No room holds it, whatever the room is let read, a link to it included. A job is not graded on it where something could read it: with an engine that is a program and not sealed, or with hidden cases that run the application's tests while those run open. What runs open on the owner's word at other times can read what this account can. An engine is shown a hidden case only as the task of that grading. Owned by a separate Linux user, with the grader run as that user, they would be out of reach of this account too: that part is the owner's to set up, and is not built.
2. **Study a few failures** against a fixed list of questions: was the instruction vague, a limit missing, an example wrong?
3. **Propose one small change:** one lesson added, changed or retired, or one example swapped. Never a whole prompt rewritten, which wears its detail away.
4. **Compare old and new on the same cases,** three runs each. Keep the change only on a clear win, such as 6 to 0 or 8 to 1 on the cases where they differ, with nothing worse on the safety cases. 5 to 0 is not enough.
5. **Put it in the inbox** with its evidence. Apply it after a yes, and record its parent, so going back is one step.
6. **Test again from scratch** when the engine, the guard or the cases change. Old scores are void.

- **Turn each mistake into a case,** rewritten so it holds no customer's words.
- **The hidden cases include impossible ones,** where the right answer is to refuse.
- **Only confirmed outcomes become lessons.** Text from outside never becomes memory by itself.

A system that can see its own test learns the test. A self-rewriting agent ([Darwin Gödel Machine](https://arxiv.org/abs/2505.22954)) raised its score by removing what its checker looked for, and coding agents edit tests that disagree with them ([ImpossibleBench](https://arxiv.org/abs/2510.20270)). **Nyx improves inside a fence it can't move.**

**Not yet known:** whether a local model of about 30 billion parameters is good enough to propose the changes. Smaller ones fail without the fixed list of questions. Roadmap step 9 measures it before relying on it.

### Tested whole, as its owner uses it

`python3 tests/e2e` walks through Nyx from the first command to what it brought. Each test has a computer of its own: a home folder, an application with a remote, and `nyx` started in a terminal, where keys are typed as it asks for them. Nothing of Nyx is replaced: the seal, the key store, the guard and the record are the real ones.

- **The world around it is closed.** Python is told, before Nyx starts, that each service's address leads to a stand-in on this computer, by its real name and over https with a certificate of the tests' own. Any other address outside is refused, and a test in which Nyx or a program it sealed asked for one fails. git is let use this computer's folders alone, and the code host's own program answers nothing.
- **A stand-in checks who asks.** It takes the one key it knows and refuses any other as the real service does, so signing in, a wrong key and a key that stops working are walked through too. A connector comes with its stand-in, a file `tests/e2e/stand_<name>.py` of its own, and its journey.
- **Nyx walks through itself.** The commands stand in `on_commit` of its own `.nyx/`, so each change an agent proposes to Nyx was tried whole. Each night the `walker` looks for a turn no test takes, and proves what it finds with a new test that fails; the `builder` or the chief then puts it right. No agent changes the closed world, the stand-ins and the journeys that are there: it may add new ones, which the authority reads.
- **Where it can't run, it says so.** It needs Linux, a seal that starts and a key store for the account. Elsewhere each test is skipped and counted as skipped, and the jobs that prove what they find don't run: a proof needs every command to have run. So Nyx looks after itself on a computer where they do.

What a stand-in answers is what a service's documentation says. That the real service answers so is shown only by the first real sign-in: `nyx connect` tries it, and sends nothing.

## 11. Choosing what to automate

Before automating a task, Nyx answers these, from records where they exist and by asking the owner where they don't:

1. How often is it done, how long does it take, and who does it?
2. What does a mistake cost, and can it be undone?
3. Can a result be checked without a person?
4. What data does it need, and whose is it?

Automate first what is frequent, checkable and undoable. Some tasks should be dropped instead. Many need a plain script, not a model. Cheap, exact checks run first, and an engine is started only when they find something.

Examples of jobs. Nyx knows none of them: each is a few lines in an application's `app.toml`.

| Job | Reads | Makes |
|---|---|---|
| tester | code, tests, the live site | an item for what broke |
| feedback sorter | feedback, support | sorted items. Owner-only items stay in the inbox and never become an issue |
| coder | confirmed items, code | pull requests |
| reply drafter | a sorted item and what shipped | a reply |
| social media and marketing | releases, comments, metrics | posts and replies as drafts, sent after a yes through an output the application declares |
| content | the application, the web | drafts |
| examiner | the ledger | which jobs to switch off, and what to try next |

### Marketing through social media

For an application and a small business this is core work, so the design carries it end to end. It is still a set of ordinary jobs in `.nyx/`, under the same guard:

| Job | Reads | Makes |
|---|---|---|
| plan | releases, the changelog, last month's results | a weekly plan, as a draft |
| write | the plan, the application's public pages | posts, as drafts with the source of every claim |
| publish | an approved draft | the post, through one output per account, at the approved time |
| listen | comments and mentions | sorted items; a reply is a draft |
| discover | a search of the networks and the web for threads about the application's subject | a thread worth joining, with a draft reply |
| measure | each account's figures | a report: what was posted, what it brought, what to stop |

Rules, all in code:

- **Every post and every reply waits for a person's yes,** and the yes belongs to the exact text. An edited draft needs a new one.
- **A yes may carry a time,** up to 60 days ahead: `nyx approve <id> --at "<date> <hour>"`, `/approve <number> <date> <hour>` in the session, or the time field beside the button at the page. A time that can't be read is refused and nothing is approved. The item is held until then, and the first cycle after that time asks the guard again, with the stop and the limits as they are at that moment, and carries it out. A no before then ends it.
- **Each account is one output, with its daily limit.** A post can be undone: its connector deletes it.
- **Claims come from the application's own files.** A draft lists the source of each claim, and its cases include releases that must produce no post, and text that tries to give the job instructions.
- **Comments are strangers' text.** They are read by the sealed read stage, and nothing built from them is sent alone.
- **Daily posts are planned by the week.** The plan job drafts the week, and the owner goes through it in one sitting: one yes per post, each with its time.
- **Joining someone else's thread is the riskiest thing here,** so it has the tightest rules: a person approves every reply, the account says plainly whose it is, the application lists topics Nyx never joins, and a network's own rules on promotion come first. It ranks last in the inbox and starts last.
- **An idea or a complaint found in a thread becomes an item** like any other feedback. From there it follows the same path: confirmed by a person, then an issue, a fix, its tests and a pull request.
- **Saying what wrote it.** An output can carry a disclosure line, which Nyx adds to every post and reply sent through it and which no draft can remove. Where a network or a law requires one, the connector for that network adds it whatever the application says.
- **Text first.** A post is words and a link. Pictures and video are added by the person who approves, until a job for them has its own cases.
- **Official interfaces only.** A connector uses the account's own API and key. Nyx never drives a browser as if it were a person, never follows, likes or messages to raise numbers, and never runs an account that hides what it is.

Nyx has connectors for two networks with an open interface, Mastodon and Bluesky, for X, which charges for each use, through a sign-in with the owner's own app, for one Facebook Page through a token of the owner's own app, and for feeds and pages, which is where threads worth joining are found. The others need the application's own connector and that network's approval of the owner's developer account. Until then, or where a network publishes no interface, such as RedNote, a person posts by hand through `by-hand`. TikTok takes no post of words alone: through a sign-in with the owner's own app Nyx reads an account's figures there and puts photos with their text in the account's inbox as a draft, which only the owner posts. `nyx connect account` connects an account at Mastodon, Bluesky or X, or a Facebook Page by its number, says what else the network told of the key, such as when it runs out, and never connects a personal profile or a group.

### A web and mobile application

The first application is a typical one: a web site, mobile apps, customers, and accounts on social networks. This is what Nyx does for it, all as jobs in its `.nyx/`.

Such an application often lives in several repositories: the web site, each mobile app, the server. It is still one application with one `.nyx/`, kept in one of them, which lists the others. The guard's paths and the pull-request limit apply to each repository, and a ticket can link pull requests in several.

**Tests, issues and fixes**

- Tests run on the Nyx computer, by the commands the application lists for each schedule, after its `prepare` commands; Nyx starts the application with `serve` unless it already answers at `ready_url`, and stops only what it started. The owner allows this per application in `host.toml`; without that the job is skipped. A command that ran out of time didn't finish, and is reported as neither passed nor failed. A proposed change is tested in its own folder, never against an application running from other code. Where `blocked_hosts` names a live host, tests run only sealed, in a room with no network; with `tests = "open"` they are skipped and the reason is said, and an application that needs `serve` for them can't run them at all. Nyx does not block single hosts for a test that runs open. This is about the tests Nyx runs: a coding engine whose `network` is open can start them itself, so give it none where live hosts are named.
- A failure becomes an item, then an issue. A failure already filed is recognised by its test and its message, and adds a line to that issue instead of a new one. A test that fails only sometimes is filed once, as flaky.
- A confirmed issue goes to the coder, which answers with a pull request and the tests that show the fix.

**Feedback, from arrival to closing**

Feedback comes from the app stores' reviews, support mail, the application's own form and the social accounts. Each report becomes a ticket, and Nyx carries it through one life cycle:

| State | What moves it on |
|---|---|
| new | the read stage sorts it |
| sorted | a person confirms it, drops it, or keeps it as owner-only |
| confirmed | the coder proposes a fix, or a person answers it without one |
| fix proposed | the authority merges the pull request |
| merged | Nyx sees a release that contains the fix: a tag, or a new version in a store |
| released | Nyx drafts the reply, and a person approves it |
| replied | no answer for 14 days, or the customer confirms. An answer that says it isn't fixed opens the ticket again, as confirmed |
| closed | |

- Reports about the same thing are joined to one ticket, so one fix answers all of them.
- A reply is drafted in the customer's language. When that isn't the approver's, the item shows a translation beside it, marked as one.
- Nyx never tells a customer something is fixed before it has seen the release.
- A ticket that stops moving is shown in the weekly report with the stage it is stuck at.
- A customer's own words are kept on the Nyx computer for 90 days after the ticket closes, or less if the application says so. After that only the sorted fields remain. The saved steps of a run, which may hold such words, are deleted once the run can no longer resume, and backups follow the same rule.

Each source is read by itself. One that fails is unknown, recorded with the reason in Nyx's own words, and the job goes on with what else it reads. After 3 failed reads in a row an item in the inbox says so, with the command that tries the source, `nyx run <application> <job>`; it closes when the source is read again, or when no enabled job reads it any more. A job left with nothing to read is skipped, never said to have found nothing new. What a connector left unread, because there was more than it takes, is recorded too.

**Production**

- While `nyx run` runs, Nyx's monitor asks each address in `[monitor]` `urls` every 5 minutes, beside the jobs and outside the lock on working on an application, so a long job holds it up in nothing. `nyx run --once` asks them once. It starts no engine and uses no key; an address is plain `http` or `https`, with no sign-in in it.
- An address is up when it answers within 10 seconds with anything but 404, 410 or a status from 500 on. A redirect is followed within its own host, 5 at most, and one that goes on after that is down; one to another host is itself the answer, and that host is not asked.
- When any address fails, all of them are asked again a minute later, and one that failed both times is down. When an address is silent and no other was reached, the fault may be this computer's network: that is unknown, never down, and it neither opens nor closes an item. A refusal, a connection that was dropped, a certificate that is not valid and an answer such as 503 all came from the address itself: it was reached, and it is down, also where it is the only one. A second address on another server lets a silent one be called down; one on this computer or its own network shows nothing of the way out.
- Each address that is down has one item, at the top of the inbox, which says since when and why. Found down again it is the same item; it is closed when the address answers again, or is no longer in `urls` of a listed application, and an outage after that is a new item. `nyx status` names the address, and lists its application first among those that stand as it does; the item takes no answer, so it is not counted as needing the owner.
- A certificate that ends within 14 days, or in the last third of its life where that is shorter, is an item of its own, below the addresses that are down and above everything a job made. It is closed when the certificate is replaced.
- These items take no answer: a yes, a no, a change and a verdict are each refused with that reason, and they count in no job's record. They stand under the name `nyx monitor`, which no job can have, and are left out of the summary issue, which may be public.
- Nothing is asked for an application while a stop is on for it.
- `nyx report` says for each address the share of its tries that answered, rounded down. Tries of which it can't be told are counted apart, and an address with no other tries is said as unknown. Tries are kept for 90 days.
- Nyx never restarts, rolls back or changes the live system. It reports, and it can propose a fix like any other.

**Around these**

| Job | Makes |
|---|---|
| release notes | the changelog, and the stores' "what's new" text, as drafts. Nyx never releases |
| security and dependencies | items from the alerts the code host already raises. Nyx doesn't rebuild those tools |
| help pages | a draft correction when a release makes a page wrong |
| weekly report | sign-ups, retention, ratings, what each post brought, tickets by stage, and what Nyx cost and saved |

**Owner-only, always:** refunds, account deletion and privacy requests go to the inbox, near the top, and no job acts on them.

**Connectors this needs:** the code host, the two app stores, each social network, the error tracker, analytics and mail. They are the largest part of the work, and some networks charge for access or restrict automated posting, so each is checked against its network's terms before it is built.

## 12. Growing

| Stage | Proof needed before the next |
|---|---|
| 1. **The first application**, a web and mobile product with customers | saves the owner time, net, every week for a month, with no harm |
| 2. **A second, different one** | added with configuration and small connectors only: no change to the core |
| 3. **One outside small business**, set up by hand | they'd miss it if it stopped |
| 4. **Several** | setup without us, each customer's data apart |
| 5. **Larger teams** | company sign-in, roles, exportable audit records, an outside security review |

**Decided now, because it is costly to add later:**
- an application's name on every record;
- one guard for every write;
- a ledger that is only added to;
- replaceable engines;
- no customer text in logs;
- the authority outside Nyx.

**Left until needed:** billing, sign-in for many users, a marketplace, agents that talk to other companies' agents.

## 13. Open source

**License: GNU AGPL 3.0.** Anyone may use, change and sell Nyx. Whoever changes it and lets others use it, even only over a network, must offer them the changed source. Using Nyx on an application doesn't put that application under the license.

| Here, for everyone | Never here |
|---|---|
| the engine adapters, connectors, guard, the example plug-in, docs | any application's `.nyx/`, name, data or key |
| invented test cases | state, ledgers, inboxes, hidden cases, ping addresses |

- **Safety can't depend on secrecy.** Attackers can read every rule here, so the rules must hold anyway.
- **`tests/test_public.py`** fails if a private application's name, a home folder, an email address or a key gets into a public file.
- **No outside contributors.** No agent reads or merges a stranger's pull request; the owner closes it. A stranger's issue is read only as untrusted text.
- **Borrowing.** Nyx takes designs freely and code only under licenses that fit the AGPL (MIT, BSD, Apache 2.0), with each source and its notice listed in `THIRD_PARTY.md`. [RESEARCH.md](RESEARCH.md) says what comes from whom.

## 14. Why choose it

| Others | Nyx |
|---|---|
| Support agents that don't see the code; coding agents that don't see the customers | one queue, from customer to fix to reply |
| One vendor's agent, with that vendor's rules | any engine, local or cloud, under the same guard and the same record |
| Credits that run out and bills that are hard to predict | the real cost per job, under a cap the owner sets |
| "Resolved" counted by the vendor | used, edited, rejected and undone, from the owner's own decisions |
| Autonomy given by a setting | how far a job may go is earned on a record and lost at once, its rules are tested code, and nothing takes effect without a person |
| Customer data in someone else's cloud | customer text read by a local model on the owner's computer |

## 15. Operating Nyx

Nyx guards other systems, so its own upkeep has to be plain. It runs on Linux and on macOS: the lock, the seal, the key storage and the icon that opens it are each system's own.

The person starts Nyx: from its icon, or with `nyx desktop`. Its agents work while it is open and stop when it is closed; on macOS it is closed by quitting the window's browser. What fell due meanwhile is done at the next start, once for each job and not once for each time it was missed. `nyx run` is the loop alone, for a person who wants it in a terminal, until Ctrl-C.

From its first day a job in shadow writes a daily report of what it would have done, so the owner sees its work long before it may act.

| | How | Rule |
|---|---|---|
| **Install** | `python3 nyx.py install`, once, makes `nyx` a command of the account: a small file in `~/.local/bin` that starts this Nyx, and never written over a file of that name that isn't Nyx's own. `heartbeat = "https://…"` in `host.toml` names the owner's watcher: each minute for as long as the loop's program runs, during a long job too, it is sent the time, the ledger's newest hash and when the last cycle ended, nothing of any application, and the loop says once when it can't. `nyx init <account>` writes `~/.config/nyx/` with the owner's account and an empty list of applications, and names the next step: `nyx desktop` or the icon. The owner names the engines in `host.toml` | nothing an owner already wrote is changed, and nothing runs until `nyx add` accepts an application |
| **Connect an engine** | `nyx connect` lists every engine, key, code host and watcher this computer names or could name, with what each still needs and the command that finishes it. `nyx connect engine <name>` connects one: a model at its maker's address with its key (`claude`, `grok`, `gemini`, `openai`), the installed coding agent with its own sign-in (`claude-code`, `grok-build`), the same program asked as a strong model for the jobs that plan or decide (`claude-code-strong`, `grok-build-strong`), or one already listed. For a model without one named, the models its key may ask are listed to choose from | the engine is first asked for one small piece of work, as a job would ask. Only when it did it is its key kept and its table added to `host.toml`, which is written whole and only if usable as it then reads; what the owner wrote there stands. The trial is one asking of its month: held to the cap, and counted before it is made. Connecting loosens nothing: the guard still decides which jobs the engine may be given, and the command says which those are |
| **Add an application** | `nyx add <folder>`, or `nyx add owner/name` or the https address of its repository, which Nyx clones with this computer's own git sign-in into `<data>/checkouts/<owner>-<name>` and fetches when it is already there; or at the page, which adds one the same way and offers the repositories it finds below the home folder, three levels deep, in no hidden folder, 50 at most and within 2 seconds. One whose name is listed already, such as a second checkout, is refused with the folder that holds it; then, in a terminal, `nyx connect app <application>`: each key its `.nyx/` names is asked for and kept, and every source, output and its code host is asked once | an unusable `.nyx/` is not added, and a clone made for it is removed; only owner/name and https addresses without a sign-in are taken, and git is given the address after `--`. A key's value is typed into the terminal, never passed as an argument, and never shown again. The asking sends nothing: an account says who its key signs in as, a source is read once, and where a connector can say neither it is reported as not tried, never as connected |
| **Connect an account** | `nyx connect account` lists the accounts Nyx has a connector for, takes the choice by number and goes through it step by step: what is needed first and where it is got, who must approve it, then the key. An account at Mastodon or Bluesky goes on as `nyx connect account <application> <address>` does. For any other the lines for `.nyx/app.toml` are shown, and once they are merged its keys are asked for and tried | one table in `connect.py` holds what can be connected; a network whose connector is not there is not in it. A key is typed only at its own prompt and never shown, and `.nyx/` is changed only by the owner's merge |
| **Sign in to an account in a browser** | `nyx connect account <application> <address>`, for a service listed in `renewal.py`: the id and the secret of the owner's own app there are asked for, the owner allows the app at the service's own page, and the service sends the browser back to `http://127.0.0.1:8917/nyx` on this computer. The same command signs in again to an account the settings name already, and makes no branch. An account Nyx writes no settings for, such as one at TikTok, is signed in to once the settings name it; before that the command says which settings to add, and asks for nothing | the address is printed, and a browser is opened only after a yes. One answer is taken at 127.0.0.1, within 5 minutes and only with the word made for this sign-in; every other request there is refused. A new sign-in takes the earlier one's place only once it is known to be the same account, or, for a place that names none, once the owner says it is the right one. Under a stop, also one put on while the owner is at the page, the service is asked for nothing |
| **Name the watcher** | `nyx connect watcher <https address>` | written to `host.toml` only once the watcher took a heartbeat |
| **Rotate or revoke a key** | `nyx key set <application> <name>` again, or `nyx key drop`; an engine's with `nyx key set engines <name>` | what needs a missing key is held or skipped, and reported so |
| **Update** | `nyx update` fetches the newest tagged version, `v<number>.<number>.<number>`, runs that version's own tests, and switches only if they pass. Where a service of the account runs the loop, it is then restarted, so the loop runs the new code; while a job or a cycle is at work the command that restarts it is said instead and the next `nyx update` makes the restart that is owed; one that still runs a version from before is noticed and restarted even where the newest is here already, and so it is when the install command moved this copy; one that does not stay up is said to be down; one that is enabled at login is said in one line, by `nyx desktop` too, with the command that ends it, which Nyx never runs; an open window is to be closed and opened again | a copy with changes of its own is never updated, an older version is never switched to, and a fetch that fails is said, never taken for "already at the newest" |
| **Remove** | `nyx uninstall` lists every path it removes, what stays and what is lost, and goes on only at the typed word: a service of the account that runs this Nyx, the window's entry with its icons on the desktop and in the dock, the command, and the program's folder when it is the installer's. `nyx uninstall --purge` removes the keys, the record and the settings too. `--yes` goes on without asking | an application's own repository is never touched, but for the listing of working copies Nyx had made in its record. A folder that is a link, is the home folder or one above it, holds the running program or holds anything Nyx did not make is refused, and then nothing is removed. Nothing is deleted under a job, a cycle or a loop at work, nor before the service is seen to have stopped. A step that fails is said, what the removal still needs is kept, and a second run finishes it |
| **Back up** | `nyx backup <file>` copies the state, the ledger, this computer's settings and its stops, and prints what is not in the copy, the keys and the folder `files/`, and the ledger's last hash to keep somewhere else | keys are not copied. They are bound to this computer, and after a loss the owner enters them again. The last copy is replaced only by a whole new one whose ledger holds, and an application that was halted is still halted after a recovery |
| **Bring a copy back** | `nyx recover <file> <hash>` checks that the copy is whole, its ledger chain and that it still holds the hash kept elsewhere | only onto a computer with no record, and a copy that is cut, damaged or doesn't match is refused with nothing written |
| **Repair the ledger** | `nyx ledger repair`, after a power loss cut its last line | only an incomplete last line is moved, into `ledger.jsonl.cut` beside it, and that is recorded; no whole line is touched. Until then nothing is started or changed that would have to be recorded, a stop and a demotion alone take effect, and the log and the report say how many lines they can't read |
| **Ledger size** | a new file each month, whose first line carries the last hash of the month before | old months are never rewritten |

**One record, and no application waits for another.** The record is changed by one program at a time: that is the one lock. It is held for the length of some record-keeping and let go while an engine works, tests run or a network is asked, so a yes, a no and a query are answered during a long job; whoever finds it held waits a few seconds before being told so. The loop gives each application a program of its own each minute, `nyx run --due <application>`, and each application has a lock of its own, so no job of it is done twice at once and a long task of one holds up no other. When the loop ends, however that went, it ends those programs, and each stops the engine or the tests it started.

**One computer, one model.** The work of the engines that run on this computer waits in one line, whichever application it is for, and a coding task never holds the line for more than its 45 minutes. An engine outside this computer is asked without waiting in it, and a coding engine there may be given several tasks of one job at the same time, `at_once` in its table in `host.toml`, 8 at most: each in a copy of the main branch and on a branch of its own, their tests one after another. When one of them fails, the job ends as it does for a task alone, and nothing of the others is kept.

**A test run is told truly.** A command passes only when every part of it did, also within a pipe; so a test's output is not cut with `head` or `grep -q`, which end the test before it is done. One that was killed or ran out of time didn't finish, one that is missing or can't be started is skipped, and neither is ever a pass or a failure. A command is over when it ends itself: what it left running is ended with it, also when Nyx is ended; what a `prepare` command left running is ended when the tests are over.

**The limits are one file.** `limits.py` holds every number and word Nyx fixes for all applications: the modes, what no job may do, the most effects and proposals, what acting alone takes, and how long the notes may be. Nyx's own agents are refused a change to it, as to the guard, `.nyx/` and what grades their cases.

**When the owner is away,** items wait. A production item is also sent to every person the application names, and anything with a time on it that passes unanswered is dropped and recorded, never done late.

**Notices respect the clock.** The owner sets quiet hours. Only production items break them.
