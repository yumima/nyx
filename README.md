# Nyx

A framework for agents that look after a small business that runs on software, its code and its customers, while the owner sleeps. Nyx proposes; the application's own authority decides. It never merges, approves or releases.

Nyx is the control, not the model. The models and coding agents that do the work are engines you choose per task: a local model through [hearth](https://github.com/yumima/hearth), a local coding agent, or a cloud one. Every engine works under the same guard and the same record.

Each application carries its own plug-in, a `.nyx/` folder in its own repository: how to test it, where its feedback comes from, who its authority is, what is off limits, which jobs to run, and the names of its keys. The keys themselves stay encrypted on the Nyx computer, never in git. Each job says what it may read, what it may write, and how much it may do alone.

| Mode | The job may |
|---|---|
| `shadow` | do its work and keep the result on the Nyx computer |
| `draft` | propose: an item, a pull request, a draft |
| `approve` | send something, after a person says yes |
| `auto` | act alone, where nothing reaches a customer and everything can be undone |

```sh
python3 -m unittest discover tests
python3 evals/triage.py examples/template      # can a local model sort feedback? (needs hearth)
cp -r examples/template/.nyx ~/code/my-app/    # add an application, then fill in its app.toml
python3 nyx.py check ~/code/my-app             # is it usable and safe?
```

Python 3.11 or later, nothing to install. List your applications in `~/.config/nyx/apps`, one path per line, and `check` with no path covers them all. **In a public repository, everyone can read `.nyx/`**: never put a key or a customer's words in it.

**What exists:** the configuration, its safety check, the guard, and the feedback test. **No agent runs yet.**

| Read | For |
|---|---|
| [docs/DESIGN.md](docs/DESIGN.md) | how Nyx works |
| [docs/RESEARCH.md](docs/RESEARCH.md) | what else matters in agent systems, similar projects, and what Nyx borrows |
| [docs/ROADMAP.md](docs/ROADMAP.md) | what gets built, in order |

Free software under the [GNU AGPL 3.0](LICENSE). Outside code isn't accepted; bug reports are welcome.
