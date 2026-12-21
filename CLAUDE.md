# CLAUDE.md

Nyx is an independent, open-source (AGPL 3.0) agent platform. It manages other applications; each one carries its own plug-in, a `.nyx/` folder in its own repository. Read `docs/DESIGN.md` before changing anything, and `docs/ROADMAP.md` for what comes next.

**State:** the configuration, its safety check, the feedback test, and the guard with its stop (`guard.py`) exist. No agent runs yet. **Next: roadmap step 1, the core: state and action ids.**

## Commands

```sh
python3 -m unittest discover tests            # under a second; run before every commit
python3 nyx.py check                          # every application in ~/.config/nyx/apps
python3 evals/triage.py examples/template     # needs hearth; about 15 seconds
```

## Rules

- **This repository is public.** Never name a private application, person, path, address or key, in files or commit messages. `tests/test_public.py` checks the files, not the messages.
- **Nyx knows nothing about any application.** Something one application needs goes in its `.nyx/`, never in Nyx.
- **Safety lives in code, not in prompts.** An application's settings can tighten the rules, never loosen them. Every guard gets a test that shows it refusing.
- **No agent merges on its own authority, releases, or changes `.nyx/`, the guard, the limits or the cases that grade it.** Nyx reads `.nyx/` only from the main branch.
- **Skipped is skipped, unknown is unknown.** Never report either as passed or 0.
- Python 3.11 or later, standard library only, plain scripts. Add a dependency, a framework or a web page only when a roadmap step can't be done without it.
- Commit and push only when the owner says so.
