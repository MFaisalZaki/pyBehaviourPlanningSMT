#!/usr/bin/env bash
# Sets up up-lab and runs the evaluation of the behaviour planners.
#
#   eval/run.sh --smoke                    a few small tasks on this machine
#   eval/run.sh --partition compute        the whole evaluation, prepared for
#                                          Slurm; prints the command that submits
#   eval/run.sh --help                     every option
#
# up-lab is checked out at the commit below (eval/.uplab) and installed into
# eval/.venv. UPLAB_DIR names a checkout of your own to use instead.
# up-lab needs Python 3.13 or newer.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
venv="$here/.venv"

# checkout DIR URL REV: a clone of URL in DIR, at REV
checkout() {
    if [ ! -d "$1/.git" ]; then git clone --quiet "$2" "$1"; fi
    if [ "$(git -C "$1" rev-parse HEAD)" != "$3" ]; then
        git -C "$1" fetch --quiet origin
        git -C "$1" checkout --quiet "$3"
    fi
}

if [ -n "${UPLAB_DIR:-}" ]; then
    uplab="$UPLAB_DIR"
    installed="$uplab"
else
    uplab="$here/.uplab"
    installed=103a7e59b4f33711d46d0390417cfe7275e515b0
    checkout "$uplab" https://github.com/MFaisalZaki/uplab.git "$installed"
fi
if [ ! -x "$venv/bin/uplab" ] || [ "$(cat "$venv/.uplab-installed" 2>/dev/null)" != "$installed" ]; then
    "$uplab/setup.sh" --venv "$venv" >/dev/null
    echo "$installed" > "$venv/.uplab-installed"
    echo "up-lab installed in $venv from $uplab"
fi
exec "$venv/bin/python" "$here/run.py" "$@"
