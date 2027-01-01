# CLAUDE.md

Nyx is an independent, open-source (AGPL 3.0) agent framework. It looks after other applications and the businesses behind them; each one has its own plug-in, a `.nyx/` folder in its own repository or in a private one of its owner's. The models and coding agents that do the work are engines the owner chooses, and each application has a chief, a stronger agent that reviews and merges what they propose at the code host; Nyx is the guard, the record and the rules around them. Read `docs/DESIGN.md` before changing anything, and `docs/ROADMAP.md` for what comes next.

**State:** jobs run end to end with a local model and a local coding agent as engines: `.nyx/` read from the main branch (`nyx.py`), the cycle, its schedule, the test runner and the coding flow (`run.py`), the guard (`guard.py`), the limits (`limits.py`), the state (`state.py`), the ledger (`ledger.py`), connectors (`connectors.py`, and those that reach a network in `network/`) run sealed (`seal.py`) with keys (`keys.py`), engines (`engines.py`), Nyx's own coding hand for a model (`coder.py`), the code host (`codehost.py`), what the chief decides (`decide.py`), which engine is right for which job (`staff.py`), whether a goal was reached (`goal.py`), going live (`deploy.py`), the merge (`merging.py`), the case runner (`cases.py`), the monitor of live addresses (`monitor.py`), what an outage starts (`outage.py`), a change seen running before it is merged (`preview.py`), the service (`service.py`), what a strong engine suggests for what waits for the owner (`suggest.py`), its read-only interface for a program (`api.py`), the session (`session.py`), the admin page (`ui.py`), the commands typed in its field (`typed.py`), its window on a desktop (`desktop.py`), upkeep (`ops.py`), connecting what is outside (`connect.py`), on a page of each application's own (`links.py`), the picture of a post (`pictures.py`), one occasion told at every account (`campaign.py`), what people write to an account (`hearing.py`), asking an application's chief (`chief.py`), talking with it (`voice.py`), signing in to a service in the owner's browser (`signin.py`), keys that Nyx renews (`renewal.py`), what one page shows, read once (`drawing.py`), what an application still needs (`ready.py`), a new application from its owner's words (`newapp.py`), a project that is there opened with a goal (`opening.py`) and the demonstration (`demo.py`). Nyx looks after itself as one of its applications, whose `.nyx/` its maintainer keeps apart: this repository holds none. Its web page is `site/`. `docs/ROADMAP.md` says what waits for the owner and what is not built.

## Commands

```sh
python3 tests                                 # every unit test, some files at once; run before every commit
python3 tests --system                        # only those that depend on the system: what GitHub runs on Linux and macOS
python3 tests/e2e                             # Nyx whole, in a closed world with stand-ins; half a minute, before every commit too
nyx check                                     # every application in ~/.config/nyx/apps
nyx status                                    # nyx help all lists every command
nyx cases examples/template                   # grade every job on its cases; needs an engine in host.toml
```

## Rules

- **This repository is public.** Never name a private application, person, path, address or key, in files or commit messages. `tests/test_public.py` checks the files, not the messages.
- **Nyx knows nothing about any application, and has no list of jobs.** An application declares its own sources, outputs and jobs in its `.nyx/`. Nyx fixes only the three kinds of action (inside, proposal, effect) and the rules for each, with their numbers in `limits.py`.
- **Describe the final state.** No version labels, no "was", no compatibility with an older form: the files say what is correct now.
- **Safety lives in code, not in prompts.** An application's settings can tighten the rules, never loosen them. Every guard gets a test that shows it refusing.
- **No job approves, merges or releases. A plan or a change gets its yes from the owner or from the chief they named (`decide.py`), within limits held in code, and Nyx merges only on such a yes, exactly what was shown (`merging.py`). An application goes live on its owner's own press alone (`deploy.py`). No agent changes `.nyx/`, the guard, the limits or the cases that grade it.** Nyx reads `.nyx/` only from the main branch of the repository that holds it.
- **No rule depends on an engine.** What an engine changed is read with git, never taken from its report.
- **Borrow designs freely; copy code only under MIT, BSD or Apache 2.0,** and list the source and its notice in `THIRD_PARTY.md`.
- **Skipped is skipped, unknown is unknown.** Never report either as passed or 0.
- **Parse once at the edge.** The guard turns the proposal, the settings and the situation into fixed, typed records and refuses what doesn't fit; rules never handle a value of the wrong kind.
- **The guard takes nothing from a stage but the proposal.** Who said yes, what an item was made from, counts and changed paths come from Nyx's own record or from git.
- **Nyx itself needs nothing but this computer.** The only outside services are the ones a job works with (the owner's engines, the application's code host and networks), each behind a connector. Without one, the jobs that need it are skipped and reported as skipped.
- Python 3.11 or later, standard library only, plain scripts. Add a dependency, a framework or a web page only when a roadmap step can't be done without it.
- **Another `HOME` keeps nothing apart.** The desktop's settings, the services and the key store belong to the live session, whatever `HOME` says. Try an install, an update or a removal only with `python3 tests/apart.py <command>`, never by setting `HOME`.
- **Read where you write.** Before something of the owner's is read, changed and written back, make sure both go to the same place, or leave it alone and say why.
- **What another program does is tried on that program.** A stand-in repeats what its writer believed. Beside it stands one test with the real program, in a session of its own (`tests/test_kept_apart.py`).
- **"As it should be" needs a before.** To say that something of the owner's is unchanged, compare it with what was kept from before. A line such as "did not change its list" is a finding to follow, not noise.
- Commit and push only when the owner says so.
