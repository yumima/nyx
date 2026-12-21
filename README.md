# Nyx

Agents that examine, run and improve a business's operations while its owner sleeps, inside limits the owner sets.

You tell Nyx about an application or business in one file in its own repository, `.nyx/app.toml`: how to test it, where its feedback comes from, what is off limits, and which jobs to run. Each job says what it may read, what it may write, and how much it may do alone.

| Mode | The job may |
|---|---|
| `watch` | report |
| `draft` | prepare something for a person |
| `approve` | act after a person says yes |
| `auto` | act alone |

```sh
python3 -m unittest discover tests
python3 evals/triage.py examples/template      # can a local model sort feedback? (needs hearth)
cp -r examples/template/.nyx ~/code/my-app/    # add an application, then fill in its app.toml
python3 nyx.py check ~/code/my-app             # is it usable and safe?
```

Python 3.11 or later, nothing to install. List your applications in `~/.config/nyx/apps`, one path per line, and `check` with no path covers them all. **In a public repository, everyone can read `.nyx/`**: never put a key or a customer's words in it.

**What exists:** the configuration, its safety check, and the feedback test. **No agent runs yet.**

| Read | For |
|---|---|
| [docs/DESIGN.md](docs/DESIGN.md) | how Nyx works |
| [docs/RESEARCH.md](docs/RESEARCH.md) | what else matters in agent systems, and what we do about it |
| [docs/ROADMAP.md](docs/ROADMAP.md) | what gets built, in order |

Free software under the [GNU AGPL 3.0](LICENSE). Outside code isn't accepted yet; ideas and bug reports are welcome.
