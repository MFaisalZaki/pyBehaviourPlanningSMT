#!/usr/bin/env bash
# Sets up up-lab and runs the evaluation of the behaviour planners.
#
#   eval/run.sh --smoke                    a few small tasks on this machine
#   eval/run.sh --partition compute        the whole evaluation, prepared for
#                                          Slurm; prints the command that submits
#   eval/run.sh --help                     every option
#
# Two repositories are checked out at the commits below: up-lab, which is
# installed into eval/.venv, and pyBehaviourPlanningASP (eval/.asp), which has the
# instances, the ASP planner, the Forbid Iterative engine and the evaluation's
# script. UPLAB_DIR and ASP_DIR name checkouts of your own to use instead.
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

if [ -n "${ASP_DIR:-}" ]; then
    ln -sfn "$(cd "$ASP_DIR" && pwd)" "$here/.asp"
elif [ ! -L "$here/.asp" ]; then
    checkout "$here/.asp" https://github.com/MFaisalZaki/pyBehaviourPlanningASP.git 558333996a9b8373ae89ac0c1955047d4d904cc4
fi

if [ -n "${UPLAB_DIR:-}" ]; then
    uplab="$UPLAB_DIR"
    installed="$uplab"
else
    uplab="$here/.uplab"
    installed=32da2710d828e9dd1529b0260f949623dd1eeed1
    checkout "$uplab" https://github.com/MFaisalZaki/uplab.git "$installed"
fi
if [ ! -x "$venv/bin/uplab" ] || [ "$(cat "$venv/.uplab-installed" 2>/dev/null)" != "$installed" ]; then
    "$uplab/setup.sh" --venv "$venv" >/dev/null
    echo "$installed" > "$venv/.uplab-installed"
    echo "up-lab installed in $venv from $uplab"
fi
exec "$venv/bin/python" "$here/run.py" "$@"
