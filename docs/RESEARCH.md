# What else matters in agent systems

> Researched 2026-12-21: what is critical, and easy to forget to ask? Ordered by how much damage missing it would do. "Status" says what Nyx does about it.

## Must be settled before Nyx acts on anything

| # | What | Why it matters | Status |
|---|---|---|---|
| 1 | **Planted instructions** can't be fully prevented | Anyone who can write to you can try to steer your agent. "Goal hijack" is first on [OWASP's list for agents](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/). Better prompts reduce it; only limited powers contain it | Rule of two, checked by `nyx.py check` |
| 2 | **Whose authority is it using?** | An agent borrowing the owner's login can do whatever the owner can, and the record says the owner did it. [NIST is working on agent identity](https://www.nist.gov/caisi/ai-agent-standards-initiative) | One key per job; roadmap 1 |
| 3 | **Actions done twice, or half done** | Agents crash and retry. A second refund or reply is worse than none | Action ids and undo, design 6 |
| 4 | **A record you can replay** | Without it you can't explain a mistake to a customer, or fix its cause | Ledger; roadmap 1 |
| 5 | **Tired approvers** | After fifty easy yeses, people stop reading, and approval becomes decoration | Batched, few, reversible; design 6 |

## Must be settled before Nyx improves itself

| # | What | Why it matters | Status |
|---|---|---|---|
| 6 | **It will learn to beat the test** | Improving against a visible score raises the score, not the work | Hidden cases; design 7 |
| 7 | **Right once is not reliable** | A job that is right 90% of the time gets three in a row right only 73% of the time. [Anthropic advises](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) 20–50 cases from real failures, repeated runs, and grading the result, not the steps | Cases run three times; roadmap 5. The example's 6 cases are far too few |
| 8 | **Poisoned memory** | A false "fact" planted once steers every later run | Facts carry a source and expire; design 7 |
| 9 | **The model changes underneath** | A vendor's update can break what worked yesterday | Versions recorded; all cases re-run on any change |

## Must be settled before anyone else uses Nyx

| # | What | Why it matters | Status |
|---|---|---|---|
| 10 | **Claude's terms** | A product offered to others [may not run on a Claude.ai login](https://code.claude.com/docs/en/legal-and-compliance): it needs API keys, paid per use | Nyx ships no login; each user brings their own access. Costs must be re-worked at stage 3 |
| 11 | **Who pays when it is wrong?** | A business is answerable for what its agent tells a customer. Insurance and contracts need a lawyer | Open; before stage 3 |
| 12 | **Disclosure** | EU rules say people must be told they are dealing with an AI. [Those rules applied from August 2026](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai); the ones for high-risk uses moved to December 2027 | Automated replies say so. Get legal advice before selling in the EU |
| 13 | **Keeping customers apart** | One business's data in another's results would end the product | Name on every record now; full separation at stage 4 |
| 14 | **What the AGPL means for sales** | Some companies don't allow AGPL software. Selling them a different license needs the rights to every line, including outsiders' contributions | No outside code is accepted, so every right stays with the owner |
| 15 | **Jobs to refuse** | Hiring, credit, medical and legal decisions carry heavy duties and real harm | Proposed: not offered |

## Decides whether it is worth having

| # | What | Why it matters | Status |
|---|---|---|---|
| 16 | **Value** | Gartner expected over 40% of agent projects to be cancelled by the end of 2027, for cost, unclear value and weak controls (reported by [Forbes](https://www.forbes.com/sites/robertszczerba/2026/07/07/why-40-of-agentic-ai-projects-may-be-canceled-by-2027/); not read at the source) | Each job has a purpose; weekly report of owner minutes saved |
| 17 | **Often it shouldn't be an agent** | [Anthropic's own advice](https://www.anthropic.com/engineering/building-effective-agents) is the simplest solution that works | Scripts by default; design 8 |
| 18 | **Cost that creeps** | Retries and long context multiply quietly | Caps, 0 by default |
| 19 | **What you install** | Add-ons, models and connectors run with your access | Fixed versions; nothing installed by an agent |
| 20 | **One fault spreading** | One wrong label can become an issue, a fix and a release | Separate roles; stop after three failures |
| 21 | **When the owner is away** | A small business has nobody on call | Does less, never more |

## Standards worth following

| Standard | What it is for | Decision |
|---|---|---|
| **MCP** | connecting agents to tools | Use an existing connector when it is read-only or can be narrowed. Its [security rules](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices) forbid passing one service's key to another |
| **OpenTelemetry** | a common format for records of AI runs | Name the ledger's fields after it when an outside tool needs to read them |
| **A2A** | agents of different companies talking | Not needed; section 9 of the design |

## Build or buy

Existing products such as n8n, Dify and Microsoft's Copilot Studio already connect services and run steps. **We build,** because what we need most is what they do least: a separate reviewer, tests as proof, and freedom that is earned. **For an outside business,** use such a product's connectors where they fit, and check its license first: n8n's, for example, is reported not to be fully open source. If Nyx turns out to be mostly connectors, we should buy, not build.

## Not covered

Prices and licenses of the products above were read only in third-party articles. OWASP's ten items were not read in full. Nothing here is legal advice.
