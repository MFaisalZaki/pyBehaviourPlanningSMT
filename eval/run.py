#!/usr/bin/env python3
"""The evaluation of pyBehaviourPlanningASP on this directory's experiments:
experiment.yaml, or numerical.yaml and oversubscription.yaml with --experiment.

Preparing, running and reporting an experiment is the same for both planners, so
this runs that repository's eval/run.py, from the checkout run.sh made in .asp,
with this directory in place of its own. See ``eval/run.sh --help``.
"""

import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

if __name__ == '__main__':
    evaluation = runpy.run_path(str(HERE / '.asp' / 'eval' / 'run.py'))
    main = evaluation['main']
    main.__globals__['HERE'] = HERE   # experiment.yaml, experiments/, .venv and run.sh are ours
    main.__globals__['SMOKE_TASKS'] += ['delivery/pfile1', 'rover/pfile1']   # those of numerical.yaml
    main(sys.argv[1:])
