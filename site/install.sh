#!/bin/sh
# Nyx: install or update, for this account, on Linux or macOS.
# One folder, ~/.local/share/nyx (or $NYX_HOME), and one command, ~/.local/bin/nyx. No administrator rights.
set -eu

say() { printf '%s\n' "$*"; }
fail() { printf 'nyx: %s\n' "$*" >&2; exit 1; }

system="$(uname -s)"
[ "$system" = Linux ] || [ "$system" = Darwin ] || fail "Nyx runs on Linux and macOS; this is $system"

# What is missing is named with the command that installs it, and installed on a yes.
# Nothing is installed unasked: without a terminal to ask on, the command is only shown.
manager=""
for m in apt-get dnf pacman zypper apk brew; do
    if command -v "$m" > /dev/null; then manager="$m"; break; fi
done
# The command that installs the packages named, for this distribution; nothing where it is not known.
installs() {
    case "$manager" in
        apt-get) cmd="apt-get install -y $*" ;;
        dnf) cmd="dnf install -y $*" ;;
        pacman) cmd="pacman -S --needed --noconfirm $*" ;;
        zypper) cmd="zypper install -y $*" ;;
        apk) cmd="apk add $*" ;;
        brew) printf 'brew install %s' "$*"; return 0 ;;   # Homebrew installs for this account, and refuses an administrator
        *) return 1 ;;
    esac
    if [ "$(id -u)" -ne 0 ]; then
        command -v sudo > /dev/null || return 1
        cmd="sudo $cmd"
    fi
    printf '%s' "$cmd"
}
# (Run as curl ... | sh, the script itself is on the standard input: the answer is read from the terminal.)
asks() { (exec < /dev/tty) 2> /dev/null; }
yes() {
    printf '%s [y/N] ' "$1" > /dev/tty
    read -r answer < /dev/tty || answer=""
    case "$answer" in y | Y | yes | Yes) return 0 ;; *) return 1 ;; esac
}
# The first Python 3.11 or later here, under any of its names.
python() {
    for p in python3 python3.14 python3.13 python3.12 python3.11; do
        if command -v "$p" > /dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2> /dev/null; then
            printf '%s' "$p"
            return 0
        fi
    done
    return 1
}

missing="" packages=""
command -v git > /dev/null || { missing="git"; packages="git"; }
py="$(python)" || {
    if command -v python3 > /dev/null && [ "$manager" != brew ]; then   # Homebrew installs a newer one beside the system's
        fail "Python 3.11 or later is needed; this is $(python3 -V 2>&1). Install a newer one beside it (python3.11 or later, where the distribution has it), then run this again"
    fi
    missing="${missing:+$missing and }Python 3.11 or later"
    case "$manager" in pacman | brew) packages="${packages:+$packages }python" ;; *) packages="${packages:+$packages }python3" ;; esac
}
if [ -n "$missing" ]; then
    cmd="$(installs $packages)" || fail "$missing is needed, and is not installed: install it, then run this again"
    say "Nyx needs $missing, not installed here."
    asks || fail "install it with:  $cmd   then run this again"
    yes "Install it now with:  $cmd  ?" || fail "not installed. When you are ready:  $cmd   then run this again"
    $cmd < /dev/tty || fail "that did not work; see above"   # from the terminal: its own input is this script, which it must not read
    command -v git > /dev/null || fail "git is still not found"
    py="$(python)" || fail "Python 3.11 or later is still not found; this is $(python3 -V 2>&1)"
fi

dir="${NYX_HOME:-$HOME/.local/share/nyx}" before=""
if [ -d "$dir/.git" ]; then
    before="$(git -C "$dir" rev-parse HEAD)"
    say "Nyx is here already, $(git -C "$dir" describe --tags --always). Looking for a newer version..."
    git -C "$dir" fetch -q --tags origin
elif [ -e "$dir" ]; then
    fail "$dir is there and is not Nyx's; move it away, or name another folder in NYX_HOME"
else
    mkdir -p "$(dirname "$dir")"
    say "Fetching Nyx into $dir..."
    git clone -q https://github.com/hanlexon/nyx "$dir"
fi

# The newest tagged version, of three numbers or four, as `nyx update` reads them; before the first one, the main branch.
tag="$(git -C "$dir" tag --sort=-v:refname | grep -E '^v[0-9]+(\.[0-9]+){2,3}$' | head -n 1)"
if [ -n "$tag" ]; then
    if [ -n "$before" ] && [ "$before" = "$(git -C "$dir" rev-parse "$tag^{commit}")" ]; then say "$tag is the newest version."; else say "$([ -n "$before" ] && echo Moving to || echo Installing) $tag..."; fi
    git -C "$dir" checkout -q "$tag"
else
    git -C "$dir" checkout -q main
    git -C "$dir" merge -q --ff-only origin/main
fi

git -C "$dir" config nyx.installer yes   # so that `nyx uninstall` knows the folder for its own, wherever it is
"$py" "$dir/nyx.py" install
if [ -n "$before" ] && [ "$before" != "$(git -C "$dir" rev-parse HEAD)" ]; then   # a loop that runs has the earlier version in it until it is started again
    say "Bringing your settings, record and folders to this version..."
    "$py" "$dir/nyx.py" update --moved || true
    say "Updated to $(git -C "$dir" describe --tags --always)."
fi
# Its icon, once: one that was taken off the desktop or the dock stays off. nyx desktop --install keeps the mark itself:
# yes, or the places, desktop and dock, where it failed and a later install could still do it. Only those are tried again.
mark="$(git -C "$dir" config nyx.icon || true)"
if [ "$mark" != yes ] && { [ "$system" = Darwin ] || [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; }; then
    # shellcheck disable=SC2086   # the places are words of their own
    if told="$("$py" "$dir/nyx.py" desktop --install $mark)"; then
        say "$told"
        if say "$told" | grep -Eq '^(already )?(on the desktop: |in the dock$)'; then say "Open Nyx from its icon."; fi   # only where one is there
    fi
fi
say ""
say "Next:  nyx demo             what Nyx does, part by part, on made-up applications"
say "       nyx init <account>   this computer's settings, then name a model in ~/.config/nyx/host.toml"
say "       nyx help             every command"
say "To remove it: nyx uninstall"
if [ "$system" = Linux ] && ! command -v bwrap > /dev/null; then   # macOS seals with a tool of its own
    say ""
    say "Without bubblewrap (bwrap), connectors and sealed engines are skipped."
    if cmd="$(installs bubblewrap)"; then
        if asks && yes "Install it now with:  $cmd  ?"; then
            $cmd < /dev/tty || say "That did not work; Nyx is installed without it."
        else
            say "To install it later:  $cmd"
        fi
    else
        say "Install it from your distribution."
    fi
fi
