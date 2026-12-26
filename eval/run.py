#!/usr/bin/env python3
"""The evaluation of pyBehaviourPlanningASP on this directory's experiment.yaml.

Preparing, running and reporting an experiment is the same for both planners, so
this runs that repository's eval/run.py, from the checkout run.sh made in .asp,
with this directory in place of its own. See ``eval/run.sh --help``.
"""

import runpy
import sys
from pathlib import Path

import up_lab.export

HERE = Path(__file__).resolve().parent

# up-lab's query for exports/metrics.csv with each metric's details joined inside
# both branches. At the pinned commit they are joined after the UNION, which takes
# over eight minutes on the smoke experiment; this gives the same rows in seconds.
METRICS = """SELECT DISTINCT ?run ?plan ?source ?metric ?value WHERE {
  { ?r a uplab:Run ; uplab:name ?run ; uplab:metric ?m .
    ?m uplab:name ?metric ; uplab:metricSource ?source ; uplab:value ?value }
  UNION
  { ?p a uplab:Plan ; uplab:index ?plan ; uplab:metric ?m ;
       prov:wasGeneratedBy/uplab:name ?run .
    ?m uplab:name ?metric ; uplab:metricSource ?source ; uplab:value ?value } }
  ORDER BY ?run ?plan ?source ?metric"""

if __name__ == '__main__':
    evaluation = runpy.run_path(str(HERE / '.asp' / 'eval' / 'run.py'))
    main = evaluation['main']
    main.__globals__['HERE'] = HERE   # experiment.yaml, experiments/, .venv and run.sh are ours
    up_lab.export._METRICS = METRICS
    main(sys.argv[1:])
