# What else matters in agent systems

> Researched 2026-12-21, updated the same day: what is critical, and easy to forget to ask? Ordered by how much damage missing it would do. "Status" says what Nyx does about it.

## Must be settled before Nyx acts on anything

| # | What | Why it matters | Status |
|---|---|---|---|
| 1 | **Planted instructions** can't be fully prevented | Anyone who can write to you can try to steer your agent. "Goal hijack" is first on [OWASP's list for agents](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/). Better prompts reduce it; only limited powers contain it | A stranger's text never causes a visible change without a person's yes; the stage that reads it holds nothing; design 4 and 7 |
| 2 | **Whose authority is it using?** | An agent borrowing the owner's login can do whatever the owner can, and the record says the owner did it. [NIST is working on agent identity](https://www.nist.gov/caisi/ai-agent-standards-initiative) | A GitHub App with a one-hour token per action, keys per application; design 8 |
| 3 | **Actions done twice, or half done** | Agents crash and retry. A second refund or reply is worse than none | Action ids, saved steps and undo; design 3 and 8 |
| 4 | **A record you can replay** | Without it you can't explain a mistake to a customer, or fix its cause | Hash-chained ledger; design 3 |
| 5 | **Tired approvers** | After fifty easy yeses, people stop reading, and approval becomes decoration | An inbox whose entries expire to doing nothing, one id at a time, and posts answered together only where each was shown in full and selected by itself; design 6 |

## Must be settled before Nyx improves itself

| # | What | Why it matters | Status |
|---|---|---|---|
| 6 | **It will learn to beat the test** | Improving against a visible score raises the score, not the work | Hidden cases under a separate grader, plus impossible cases; design 10 |
| 7 | **Right once is not reliable** | A job that is right 90% of the time gets three in a row right only 73% of the time. [Anthropic advises](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) 20–50 cases from real failures, repeated runs, and grading the result, not the steps | Cases run three times, and a change is kept only on a clear win; design 10. The example's 6 cases are far too few |
| 8 | **Poisoned memory** | A false "fact" planted once steers every later run | Lessons carry a source and expire, and only confirmed outcomes become lessons; design 10 |
| 9 | **The model changes underneath** | A vendor's update can break what worked yesterday | Engine and version recorded; a change demotes the job and voids old scores; design 7 and 10 |

## Must be settled before anyone else uses Nyx

| # | What | Why it matters | Status |
|---|---|---|---|
| 10 | **Claude's terms** | A product offered to others [may not run on a Claude.ai login](https://code.claude.com/docs/en/legal-and-compliance): it needs API keys, paid per use | Nyx ships no login. Automated use needs the owner's own API key; design 5 |
| 11 | **Who pays when it is wrong?** | A business is answerable for what its agent tells a customer. Insurance and contracts need a lawyer | Open; before stage 3 |
| 12 | **Disclosure** | EU rules say people must be told they are dealing with an AI. [Those rules applied from August 2026](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai); the ones for high-risk uses moved to December 2027 | Automated replies say so. Get legal advice before selling in the EU |
| 13 | **Keeping customers apart** | One business's data in another's results would end the product | Name on every record now; full separation at stage 4 |
| 14 | **What the AGPL means for sales** | Some companies don't allow AGPL software. Selling them a different license needs the rights to every line, including outsiders' contributions | No outside code is accepted, so every right stays with the owner |
| 15 | **Jobs to refuse** | Hiring, credit, medical and legal decisions carry heavy duties and real harm | Proposed: not offered |

## Decides whether it is worth having

| # | What | Why it matters | Status |
|---|---|---|---|
| 16 | **Value** | Gartner expected over 40% of agent projects to be cancelled by the end of 2027, for cost, unclear value and weak controls (reported by [Forbes](https://www.forbes.com/sites/robertszczerba/2026/07/07/why-40-of-agentic-ai-projects-may-be-canceled-by-2027/); not read at the source) | Owner time counted net of time spent approving; design 1 |
| 17 | **Often it shouldn't be an agent** | [Anthropic's own advice](https://www.anthropic.com/engineering/building-effective-agents) is the simplest solution that works | Scripts by default, engines only when a check finds something; design 11 |
| 18 | **Cost that creeps** | Retries and long context multiply quietly | Caps, 0 by default |
| 19 | **What you install** | Add-ons, models and connectors run with your access | Nothing installs itself, and changed dependencies go to the authority; design 8 |
| 20 | **One fault spreading** | One wrong label can become an issue, a fix and a release | Separate powers, and a person confirms an item before anything is built on it; design 4 and 7 |
| 21 | **When the owner is away** | A small business has nobody on call | Does less, never more |

## Standards worth following

| Standard | What it is for | Decision |
|---|---|---|
| **MCP** | connecting agents to tools | Use an existing connector when it is read-only or can be narrowed. Its [security rules](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices) forbid passing one service's key to another |
| **OpenTelemetry** | a common format for records of AI runs | Name the ledger's fields after it when an outside tool needs to read them |
| **A2A** | agents of different companies talking | Not needed; section 12 of the design |

## What others do, and what we take

Researched 2026-12-21. Figures marked ⚠ come from secondary sources.

| Who | What they do | We take | We avoid |
|---|---|---|---|
| **Renovate** | a bot configured by a file in the application's repository, read only from the default branch | limits on open pull requests, a dashboard issue with ticks to approve. Not its onboarding pull request: only the owner writes `.nyx/` | automerge, which [can merge failing changes](https://docs.renovatebot.com/key-concepts/automerge) when no check is required |
| **GitHub Copilot's coding agent** | issue → pull request | own branches only; no approve or merge; instructions only from people with write access; hidden characters stripped; CI on its changes waits for a person ([GitHub](https://docs.github.com/en/copilot/concepts/agents/cloud-agent/risks-and-mitigations)) | |
| **OpenAI Codex, Devin, Cursor** | coding agents in the cloud | a fresh environment per task; secrets only while setting up, network off while the agent works ([OpenAI](https://developers.openai.com/codex/cloud/agent-internet)) | long-lived personal tokens |
| **Coding agents' acceptance** | 62–78% of their closed pull requests were merged ⚠ ([study](https://arxiv.org/abs/2602.08915)) | acceptance measured per job and application, and Nyx does less when it falls | promising a developer that needs no review |
| **Intercom Fin, HubSpot, Agentforce, Lindy, Sintra** | support and business agents, paid per outcome or in credits | | billing by credits, the most common complaint; "resolved" counted by the vendor. Deflection is not resolution |
| **n8n, Dify** | workflows with model steps | approval enforced by the engine per action; an approval that times out to doing nothing ([Dify](https://docs.dify.ai/en/use-dify/nodes/human-input)) | |
| **OpenClaw** | an always-on agent on the user's own computer, with skills and chat channels; very popular in 2026 | cheap checks before calling a model | a public skill marketplace (hundreds of malicious skills ⚠), a network listener, a stop that lives in the model's context, one agent with mail, keys and the right to send ([report](https://thehackernews.com/2026/06/new-attacks-trick-openclaw-ai-agent.html)) |

**Incidents that shaped the design:**
- Planted text in a public issue led a coding agent to copy a private repository into a public pull request ([Invariant](https://invariantlabs.ai/blog/mcp-github-vulnerability)). This is why the read stage holds nothing.
- Issue titles were placed into prompts in CI that held tokens ([Aikido](https://aikido.dev/blog/promptpwnd-github-actions-ai-agents)). This is why the act stage never sees strangers' text.
- Malware ran the coding assistants on developers' computers to collect keys ([Socket](https://socket.dev/blog/nx-packages-compromised)). This is why the coder's user has nothing to steal.
- An agent deleted a production database that its test setup shared ([Tom's Hardware](https://www.tomshardware.com/tech-industry/artificial-intelligence/ai-coding-platform-goes-rogue-during-code-freeze-and-deletes-entire-company-database-replit-ceo-apologizes-after-ai-engine-says-it-made-a-catastrophic-error-in-judgment-and-destroyed-all-production-data)). This is why tests use their own database and blocked hosts.

**What nobody else does:** connect the code to the customers in one queue, and make autonomy a record with tested rules instead of a setting.

## Similar projects, and what Nyx borrows

Checked on GitHub 2026-12-21: license, language and last change. The modules named were not read line by line. Designs are taken freely; code only under MIT, BSD or Apache 2.0, with the notice kept in `THIRD_PARTY.md`.

**No open-source project does most of what Nyx intends,** so there is nothing to fork. The nearest:

| Project | License | What it is | Nyx takes |
|---|---|---|---|
| [Paperclip](https://github.com/paperclipai/paperclip) | MIT | a control plane for agents that run a business; Node, React, Postgres | merged wakeups with a budget check before an engine starts; a task claimed by one runner at a time; actions set to allowed, ask first or off; its engine adapter contract; its command line |
| [OpenAI Symphony](https://github.com/openai/symphony) | Apache 2.0 | a written specification for a coding orchestrator, with a `WORKFLOW.md` in each repository | the state machine, the retry and reconcile loop, the rules for a safe work folder, the runner contract |
| [GitHub Agentic Workflows](https://github.com/github/gh-aw) | MIT | agents inside GitHub Actions | "safe outputs": the agent only proposes, and a separate step with narrow rights checks and applies. Pluggable engines |
| [Open SWE](https://github.com/langchain-ai/open-swe) | MIT | a coding agent service, in Python | how it lays out schedules, reconciling, audit records, review by a person, cost per agent |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | MIT | an always-on personal agent, in Python | handling of missed runs and a stuck scheduler |
| [Agent Governance Toolkit](https://github.com/microsoft/agent-governance-toolkit) | MIT | checks on every tool call, in code | a decision record with the rule's version, the request, the verdict and the reason |
| [Huginn](https://github.com/huginn/huginn) | MIT | the original "agents that watch and act for you" | a log of events per agent, and a dry run |
| [DBOS](https://github.com/dbos-inc/dbos-transact-py), [Huey](https://github.com/coleifer/huey) | MIT | durable steps and task queues | saved steps on SQLite |
| [Cedar](https://github.com/cedar-policy/cedar) | Apache 2.0 | a policy language | its rule that a refusal always wins over a permission |
| [GEPA](https://github.com/gepa-ai/gepa) | MIT | a prompt improver | study failures, propose one change, keep it only if it wins |
| [Harness²](https://github.com/google-research/harness2) | Apache 2.0 | improves the prompts, memory and skills around a fixed model, task by task; a benchmark runner in Python | the job as it is now measured more than once, so a difference smaller than its own noise is no result; a lesson kept only with a reason behind it, and none where the record shows none; "keep what is there" as a full answer; a rejected change handed back once with the reason; an agent's environment without the host's keys; what one run of a stopped agent says of how it ended. Not its choosing without a right answer: Nyx has tests, cases and a person's verdict |
| [Inspect](https://inspect.aisi.org.uk) | MIT | an evaluation harness | cases, a solver and a scorer kept apart; repeated runs |
| [bubblewrap](https://github.com/containers/bubblewrap); [sandbox-runtime](https://github.com/anthropic-experimental/sandbox-runtime) | LGPL, used as a program; Apache 2.0 | sealing a process without root | the sealed runner, and a proxy that lets through only named hosts |
| Go's [cross-origin protection](https://go.dev/src/net/http/csrf.go), [Datasette](https://docs.datasette.io) | BSD, Apache 2.0 | protection for a local web page | the admin page's checks |

**Not usable as code:** n8n, Multica and Cordum, whose licenses restrict use; Windmill's, Activepieces' and Chatwoot's enterprise folders.

**What nobody else was found to do:** earn autonomy per job on a record; link customer feedback to code fixes (two searches, so thin evidence); keep the whole core small enough to read.

**Engines,** and how each is driven without a person:

| Engine | Driven by | Local model? | Note |
|---|---|---|---|
| a model, local or paid | one HTTP call with a JSON schema for the answer | yes | small models drift, so the answer is checked in code and asked for once more |
| Claude Code | `claude -p` with JSON output | through an Anthropic-style local address | its own sandbox is not a security boundary, so Nyx seals it |
| Codex, Copilot's command line, OpenHands, Goose, opencode | each has a run-once command with JSON output | yes | the output is only a transcript: the change is read with git |
| Copilot's cloud agent | GitHub's agent tasks API | no | accepts only a person's token, not a GitHub App's; runs on GitHub's computers |
| [Agent Client Protocol](https://agentclientprotocol.com) | one protocol many coding agents speak | | still changing. Later, as one more adapter |

**Tested on a Linux computer, 2026-12-21:** bubblewrap sealed a process without root: no home folder, no network, one writable folder. `systemd-run --user` with the same intent reported success and sealed nothing, so it is used only for time and memory limits.

## The architecture of reliable agents, and where Nyx stands

Read 2026-12-26: [an article](https://x.com/bubbubbdex/status/2129596721445454323) with eleven lessons for agents that work without someone beside them. It measures nothing itself, so what follows rests on the sources beside it and on Nyx's own record and code. Of the papers only the abstracts were read.

| Lesson | What supports it | What Nyx does | What is missing |
|---|---|---|---|
| **1. A contract that can be checked,** the goal apart from the plan | Anthropic's harness has builder and evaluator agree on what done means [before any code is written](https://www.anthropic.com/engineering/harness-design-long-running-apps) | a task's finish line, `done`: up to eight sentences that bind, beside a `spec` that is only the planned way | |
| **2. A harness that shows what happened** | [weaker judges blame the task or the setup](https://iclr.cc/virtual/2026/10018650) for what the agent did wrong, so the two must be told apart by code | every command's end in one of four words; permissions in code; sealed copies | tests that could not be run with a change are told to the engine as tests it breaks |
| **3. Context, memory, state and history apart** | most decisive errors come early and from [misusing what was already there](https://arxiv.org/abs/2607.09510) | instructions, notes, lessons, the record and the ledger each have their own place, source and expiry; a lesson reaches an engine outside this computer only where the owner named that engine, never one learned from strangers' words or private data, with its id in the ledger, and never in a grading, a comparison or a study | a second try is not told why the first came to nothing |
| **4. Loops that end for a reason** | Claude's managed agents end an outcome as [satisfied, out of tries, failed or interrupted](https://platform.claude.com/docs/en/managed-agents/define-outcomes) | two tries, two revisions, caps on askings and time | one that gets nowhere is not noticed: a task here ended 105 times in 47 hours for the same cause. The ends share the one word "skipped" |
| **5. Dependencies made explicit** | [19.8% of pairs](https://arxiv.org/abs/2607.04697) of one agent's pull requests open at the same time conflict in their text | `after` holds a task until another is merged; two open pull requests at most | changes that touch the same file are not named to who reviews them |
| **6. Only what failed goes back** | | findings go back to the change they are about, with file, line and input; the rest is left as it is, and the whole is tested again | |
| **7. Recovery looks at what is there** | | a step's result is saved; what may have happened is asked for at the code host or the network before anything is done again; an effect that is in doubt is a person's | |
| **8. A check that is independent** | a judge in its own context, since agents [praise their own work](https://www.anthropic.com/engineering/harness-design-long-running-apps); the best judges of single criteria are [still noisy](https://arxiv.org/abs/2606.29920) | Nyx runs the tests itself; another engine reviews and answers each sentence of the finish line; no agent changes what grades it | the pull request doesn't name the commit that was tested |
| **9. People where their word changes something** | | a yes is to one exact content; an inbox with one plain question for each item, and a suggestion beside it | |
| **10. Improvements that are tested** | | lessons and instructions compared on cases, old against new; hidden cases; how much review changed of what was merged | what an accepted change cost; cases for the planner |
| **11. The smallest system that works** | every part of a harness holds [an assumption about what a model can't do](https://www.anthropic.com/engineering/harness-design-long-running-apps), and is to be tested by taking it away | one computer, the standard library, engines behind one adapter | a part that has not earned its place is found by reading the record, not told by it |

**Not taken:** a coordinator that hands out work while it runs, and more agents at once on one application. Review is what takes longest here, and more changes at a time would make that worse.

## Harness engineering: what the field found, and what Nyx takes

Read 2026-12-26. The studies are new, most of them not yet reviewed by others, and each has its limits: a survey asks people, a case study sees one repository.

| Finding | Source | Nyx |
|---|---|---|
| The harness hardly changes whether a task succeeds and much changes what it costs; helpers started by an agent cost 3 times as much, with no gain that could be shown | [HarnessTax](https://arxiv.org/abs/2612.05657): eight models, three harnesses | One agent for one task, and no coordinator. A builder's first call here carries about 29,000 tokens, measured in nine runs' records, which is no reason to change it |
| None of eleven production harnesses is built on an agent framework or finds code by embeddings | [a study of their source](https://arxiv.org/abs/2609.00006) | The same: plain scripts, engines behind one adapter, text search |
| Instructions are a map of about a hundred lines; one big file crowds out the task and goes stale. A rule that matters becomes a check, whose message says how to mend it | [OpenAI](https://openai.com/index/harness-engineering/) | Each job's instructions are 90 to 520 words, and the rules that matter are in the guard. `docs/DESIGN.md` is 29,000 words and read by search |
| Steer before the work and measure after it: with one alone, an agent repeats its mistakes or never learns whether a rule helped. Quick checks on every change, judgement by a model at the end | [Böckeler](https://martinfowler.com/articles/harness-engineering.html) | Finish line and instructions before; tests, then another engine's review after |
| Documents that no longer match the code were the largest class of failures, 48 of 118. A model asked to find them found half; a check in code stopped them each time | [a case study](https://arxiv.org/abs/2610.32578) | `tests/test_docs.py` fails where the documents name a file, a command or a heading that is not there |
| Three of four old failures did not come back without their rule on a newer model | the same, with three runs of each | The same: a lesson keeps the engine and model it was learned from, says when its job has another one now, and `nyx cases <checkout> --lesson <id>` holds the job with it against the job without it |
| Agents that share a file need their order settled before they start; a warning afterwards comes too late | [a benchmark of coordination](https://arxiv.org/abs/2610.07261), in small made-up projects | `after` settles it where the planner says so; overlaps are not looked for |

## What the person sees: supervising agents

| Finding | Source | Nyx |
|---|---|---|
| People approve nearly everything they are asked. A no is mostly not about danger: 64% of the words typed with one redirect the work, and 88% of those name a requirement not given before | [1.1 million tool calls in real sessions](https://arxiv.org/abs/2612.36092) | No prompt for single steps: the seal and the guard decide those. Missing: a third answer beside yes and no, "do it this way instead" |
| Who reviews code with care still approves actions unread, 61% of them. More freedom is given to agents that are bounded, that can be observed and whose work can be taken back | [a survey of 203 developers](https://arxiv.org/abs/2611.10058) | Bounded by the seal, observed in the ledger, taken back with `undo` where an output has a way back. Missing: the card doesn't say how a merged change is taken back |
| A plan, a view of all sessions and a cue for the one that needs someone raised what people finished by 63% in short tasks, and not their feeling of control. An overview needs a short way back to the evidence | [ParallelPilot](https://arxiv.org/abs/2609.33113), 16 people | The inbox and the pipeline are that view, and the card itself says what the decision rests on: each sentence of the finish line with its answer, and the tests of that very commit |
| People put their effort into the plan, hand the watching to other agents, and turn repeated guidance into rules | [19 developers observed](https://arxiv.org/abs/2609.24234) | The same shape: planner, critic, lessons |
| Those who oversee want to see that their word changed something, and prefer few functions used often | [three months with eight overseers](https://arxiv.org/abs/2610.16410) | After an answer the page says what came of it and what is next |

**Later:** pictures of a page before and after a change to it, made by Nyx in the sealed copy, beside the change. It needs a browser there, which an application would have to name.

## A harness that improves itself

Read 2026-12-26: [an article in Chinese](https://x.com/fishwowatera/status/2136869361550037060) on agents that improve their own harness, in six steps from the prompt over memory, workflow and program to the agent's own code and the way it improves. It is built around [GEPA](https://arxiv.org/abs/2507.19457), which reads what went wrong in a run, rewrites one instruction and keeps it only when it does better on other cases.

| What the article asks for | Nyx |
|---|---|
| Change only what can be read and taken back: instructions, examples, descriptions. Permissions and keys stay in code | The same: lessons and instructions may change, the guard, the limits and the cases never by an agent |
| Failures to learn from, cases to choose by and a hidden set to judge by never mix | The same three sets |
| One change at a time, tried cheaply first, then on all cases, one by one and not by their average | One lesson at a time, three runs each, counted case by case, with the job measured against itself |
| No gain is bought with a safety case, with cost or with ever longer instructions | A safety case may not get worse, and a job is told five lessons at most. The length of its instructions and what a run costs don't count yet |
| Find the layer that failed first: a better prompt doesn't mend a broken tool | Missing: how a run ended doesn't yet say whether the task, the engine or the computer was at fault |

**The loop is built and has nothing to run on.** Six cases are the least it takes, and Nyx's own jobs that write code have one to three each, its planner none, though people gave 244 verdicts on their work. A judged change of a coding engine can't be printed as a case. That comes first; a search over many prompts, as in GEPA, needs hundreds of runs and is not worth its cost here before that.

## Build or buy

**The control is built; the engines are bought or borrowed.** Coding agents, models and connectors exist and improve faster than one project could match, so Nyx plugs them in behind one adapter and chooses between them on evidence. What is built here is what they do least: one guard for every write, a record that can't be quietly changed, freedom that is earned, and the link from a customer to a fix.

## Not covered

Prices of the products above were read only in third-party articles, and some licenses were not read in the repository itself: each is checked before any code is copied. OWASP's ten items were not read in full. Nothing here is legal advice.
