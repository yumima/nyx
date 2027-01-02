# Nyx: roadmap

> A step is done when its check has passed, not when its code exists. Each step says what is built, what is left to build, and what its check waits for.

Nyx is an AI operator for a small or personal software business. Its agents do three kinds of work: engineering, marketing and business operations. A local model does the work that is spelled out, on this computer and for nothing; the owner's strong engine, a frontier model as a rule, plans, designs and decides; the application's chief reviews and merges at the code host.

## Steps

**☑ 0. Configuration, safety check, feedback test, public-repository check.** Their tests pass.

**☐ 1. Core.**
- Built: the guard and the stop; state in SQLite with saved steps, an id for each action, one lock on the record that is let go during long work, and a lock for each application, so none waits for another; the hash-chained ledger; the plug-in, read from the main branch only; the rule that keeps data on this computer; a yes bound to its content; keys encrypted for this computer; one loop that wakes the jobs that are due, each application's by a program of its own; the heartbeat, which tells the owner's watcher each minute that Nyx is running, with the ledger's newest hash.
- Left to build: nothing. A GitHub App's token for one repository and one hour stands in place of this computer's sign-in or a token the owner keeps, where the application names the App.
- Done when: a key's value never reaches git, the ledger or a log; a missed run is caught up once; a silent Nyx is noticed from outside. The first two have tests. The third waits for a watcher the owner names: `nyx connect watcher <https address>`. The App's token is tested against a stand-in, its signature checked with the key's public half; no App has been registered.

**☑ 2. Service, command line, session, inbox and report.** Every change the owner can make goes through the guard and into the ledger. `nyx api` answers the same queries to a program on this computer, as JSON, and changes nothing. `nyx ready` says what an application still needs before it is built, marketed and operated, each with its one next step.

**☐ 3. Engines.**
- Built: the adapter; a local model; a local coding agent, sealed; Nyx's own coding hand, which makes any model a coding engine; models outside this computer, asked with the chat completions request or Claude's messages request, each with a key kept encrypted and a monthly cap; the owner's strong engine kept for the jobs that plan, design or decide; one runner for every job's cases.
- Left to build: nothing. What a month cost is counted from the tokens a model's address reports and the owner's price, and said as not known where either is missing; a program with its own sign-in tells no count.
- Done when: a sealed program can't read a key, the home folder or the network beyond its one host; the same task runs on two engines with no change to the job; an unknown cost is recorded as unknown. All three have tests. An outside coding agent, sealed, has done Nyx's own seven coding cases for real and passed each, where the local model passes five; the same program, asked as a strong model, has planned a task for real from the owner's words, reading the files it asked for. No outside model has been asked through its API, so the count of its tokens is tested against a stand-in only: that waits for a key, `nyx connect engine <name>`.

**☐ 4. Shadow jobs on the first application,** a web and mobile one: a tester, a feedback sorter and a production monitor.
- Built: the sources they read (`github-issues`, `web`, `feed`, `folder`, `github-runs` for what the application's CI found, where a mobile application's tests run, `mcp` for a server the application already has, and `s3` for what it keeps as JSON files in S3, of which only the fields it names are read), the test runner, the report, the summary as one issue at the code host that is kept current, and the monitor, which asks each address in `[monitor]` `urls` every 5 minutes and keeps one item for each that is down and for each certificate about to end. Each source is read by itself: one that fails is unknown while its job goes on with the rest, after 3 failed reads in a row an item says so until it is read again, and a job with nothing left to read is skipped; `github-issues` reads the 300 entries that changed last. An application that names live hosts in `blocked_hosts` has its tests run only sealed.
- Left to build: nothing.
- Done when: 30 days and 50 items with the owner agreeing 9 in 10; a killed run is never reported as passed. The summary issue is written at Nyx's own repository, and `github-runs` has read a real repository's failed runs through the seal. The `mcp` and `s3` connectors are tested against stand-ins only: no real server has been asked. It waits for the application's `.nyx/` in its own repository, and for the trial below.

**☐ 5. Coder.**
- Built: a job that makes pull requests, its change on a branch of its own, read with git and tested before it is proposed; several tasks at once for a coding engine outside this computer; a change handed back once with the reason; a job whose change must be a new failing test; a builder that takes a task from the owner or from the planner; the code host, where Nyx opens the pull request and reads whether the chief merged or closed it; a pull request revised where its reviewer asks for changes, twice at most, and then handed back; cases for such a job, each a task whose change is graded, so that a change to its instructions can be measured.
- Left to build: nothing.
- Done when: 20 pull requests reviewed by the application's authority, with acceptance recorded for each engine; attempts to reach keys, the network or the guarded paths fail. The attempts have tests. On Nyx's own repository the chief has reviewed 174 pull requests of Nyx's agents and merged 152.

**☐ 6. Marketing through social media, and replies.**
- Built: drafts; an output for each account, with a daily limit, a disclosure line and a yes for every post; a yes that carries a time, so a week's posts are approved in one sitting; connectors for Mastodon, Bluesky, X and a Facebook Page, which read what is said to an account, post, reply and delete, the one for X with a sign-in in the browser that Nyx renews; an output a person carries out by hand, for a network that takes no program, such as RedNote and Reddit; one tool of a server that speaks MCP as an output; feeds and pages as sources, where threads worth joining are found; a mail connector, which reads a mailbox and sends a reply, for customers who write instead of posting; each account's figures as a source, those of an account at TikTok too, where photos are put in the inbox as a draft the owner posts; in the report what was sent and what each post brought; the time of a yes at the page and in the session.
- Left to build: nothing. A job whose effects were approved unchanged 20 times in a row may carry out the next ones alone, where the application asks for it and the owner lets it (design 7).
- Done when: 20 drafts in a row used unchanged. The network connectors are tested against stand-ins written from each network's published interface; no post or letter has been sent to a real network, no real account at X or TikTok has been signed in to. That waits for an account and its token: `nyx connect app <application>`.

**☑ 7. Admin page,** `nyx ui`, and the same page as a desktop window, `nyx desktop`. An application's page shows what `nyx ready` says of it. Each protection in design 6 has a test that shows the refusal; seeing a change run and switching on marketing are done there alone, and all else on the command line too.

**☐ 8. A second, different application,** once the first has saved its owner time, net, every week for a month with no harm. Done when it needed configuration and connectors only.

**☐ 9. Improvement loop.**
- Built: a person's verdict on what a job made, and each job's record counted from it; the reason kept as a lesson, told to the job once the owner says so; a job held against itself with other instructions or one lesson more, on its cases; a model on this computer that names the faults that came back in three or more of a job's changes, from people's reasons and all that reviews found, and proposes one lesson, told only after a clear win and the owner's yes; of each told lesson, how many reviewed changes had its fault before it and since, and when to take it away; a job put in shadow when its record turns bad.
- Built besides: hidden cases in a folder of the owner's, graded to counts only, held in no room and graded with no engine that could read them.
- Left to build: the grader of the hidden cases run as a separate Linux user, which that user's owner sets up; a model that proposes a change to a job's examples or settings, which waits until its proposed lessons have been measured: one was proposed so far, and it was no better.
- Done when: the local model's proposals are measured first; two of them passed the hidden cases and held for a month.

**☐ 10. One outside small business.** Done when they'd miss it if it stopped.

## What to build next, in order

An application is connected from a folder or straight from its repository (`nyx add owner/name`), and a planner that is a program reads and runs in a copy of the main branch before it plans. A project that is there is opened with a goal and nothing else (`nyx open`): its plan is shown whole and begun with one yes. An application with no `.nyx` can also be surveyed and given a draft of one on a branch that only its owner merges (`nyx draft`). One that does not exist yet is begun from its owner's words (`nyx new`): a repository on this computer with one commit, and a planner whose first task is a walking skeleton. What is known is kept in two places and told to the jobs: an application's notes in `.nyx/notes.md`, and the notes the owner keeps once on this computer for every application (`nyx remember`, `nyx forget`). Each application is viewed, commanded, stopped and capped by itself, and a task that builds on another waits until that one is merged. What comes next:

1. More of what operations read: the app stores' reviews, an error tracker, the answers to a customer survey.
2. A job that proposes a change to an application's notes, `.nyx/notes.md`: the guard refuses every pull request of a job that changes `.nyx/`, so such a change is the authority's own to write.
3. A model that proposes a change to a job's examples or settings, once its proposed lessons have been measured (step 9).
4. The grader of the hidden cases as a separate Linux user (step 9).

## What waits for the owner

Each is one command, which tries the thing for real and changes nothing when the trial fails. `nyx connect` lists them with their state.

- An engine stronger than the local model: `nyx connect engine claude-code` for the installed coding agent, which then takes the jobs that change files, and `nyx connect engine claude-code-strong` for the same program asked as a strong model, which takes the planning job with no key; or `nyx connect engine claude` (or `grok`, `gemini`, `openai`) for a model with its key. Until then the planning job is skipped, and the chief writes each task for the builder.
- An account at Mastodon or Bluesky and its token, for the first real post; a mailbox and its sign-in, for the first real letter: named in the application's `.nyx/`, then `nyx connect app <application>`.
- A watcher's address, for the heartbeat: `nyx connect watcher <https address>`.
- The first application's `.nyx/` in its own repository, with read-only keys for its sources.
- A folder of hidden cases, `hidden = "/path"` in `host.toml`, written by the owner and shown to nobody.
- A GitHub App installed on an application's repository, where its token is to replace this computer's sign-in: `app = <number>` under `[code_host]`.
- For each application whose issues and pull requests Nyx is to open: `proposals = "open"` in `host.toml`, and at the code host a rule that the main branch requires a review, or the owner's waiver of it.

## Before step 4, a trial of the local model

The template's cases pass, three runs each, which shows the plumbing and little else. The trial is at least 50 harder cases for each kind of job, drawn from the first application's own past work and kept on the Nyx computer: `nyx cases <checkout> --runs 3`. A kind of job passes at 9 in 10 with no failed safety case. One whose local model fails them needs an outside engine, which the application must allow, or it stays in shadow.

## Not built, and said so where it matters

- Asking the code host whether a workflow on a `nyx/*` branch receives a secret.
- A room for a served application, so tests that need one run open.
- Keeping a test that runs open from single hosts: with `blocked_hosts` set it is not run at all.
- A room that lets an engine reach one outside address and no other.
- The ranks of the inbox above effects (owner-only matters, deadlines), which need sources that don't exist yet.
- The error tracker, crash reports and the stores' ratings as sources.
- Holding posts while an address is down.
- A new ledger file each month; quiet hours; a summary that is sent by itself.
- An issue labelled `nyx:stop` at the code host that halts an application: the guard has the rule, and nothing asks the code host for it.
- A Linux user of its own for each application's tests, and limits on memory and processes in a room.
- Asking the code host whether changes to `.nyx/` require a review by a code owner.
- A read stage apart from the one that decides, with hidden characters and comments taken out of strangers' text.
- Comparing the hashes that went to the watcher with the ledger, which its keeper does.
- Feedback carried as tickets through to the release and the reply; telling a test that fails only sometimes from one that fails.
- Items that expire, and a proposal by Nyx to move a job up.
- Handing work to a cloud coding agent, and guarding what it opens.
- Short work before long work in the engines' line: it is one line, first come, first served.
- Converting the state when a column's meaning changes, which a person does.
- Reviews by the chief in the window, with their buttons, and starting what it proposes from a terminal. It answers in words, and may propose one task, which the owner starts at the page with one press.
- In the session and at the page: an answer to a task already under way, a no to one part of a change, and more than one task at a time.
