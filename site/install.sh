#!/bin/sh
# Nyx: install or update, for this account, on Linux.
# One folder, ~/.local/share/nyx (or $NYX_HOME), and one command, ~/.local/bin/nyx. No administrator rights.
set -eu

say() { printf '%s\n' "$*"; }
fail() { printf 'nyx: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = Linux ] || fail "Nyx runs on Linux only, for now"
command -v git > /dev/null || fail "git is needed, and is not installed"
command -v python3 > /dev/null || fail "Python 3.11 or later is needed, and python3 is not installed"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || fail "Python 3.11 or later is needed; this is $(python3 -V 2>&1)"

dir="${NYX_HOME:-$HOME/.local/share/nyx}"
if [ -d "$dir/.git" ]; then
    git -C "$dir" fetch -q --tags origin
elif [ -e "$dir" ]; then
    fail "$dir is there and is not Nyx's; move it away, or name another folder in NYX_HOME"
else
    mkdir -p "$(dirname "$dir")"
    git clone -q https://github.com/yumima/nyx "$dir"
fi

# The newest tagged version; before the first one, the main branch.
tag="$(git -C "$dir" tag --sort=-v:refname | head -n 1)"
if [ -n "$tag" ]; then
    git -C "$dir" checkout -q "$tag"
else
    git -C "$dir" checkout -q main
    git -C "$dir" merge -q --ff-only origin/main
fi

python3 "$dir/nyx.py" install
say ""
say "Next:  nyx demo             a cycle, a yes and the record, on a made-up application"
say "       nyx init <account>   this computer's settings, then name a model in ~/.config/nyx/host.toml"
say "       nyx help             every command"
command -v bwrap > /dev/null || say "Without bubblewrap (bwrap), connectors and sealed engines are skipped: install it from your distribution."
