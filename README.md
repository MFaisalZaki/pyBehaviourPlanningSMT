# pyBehaviourPlanningSMT
Implementation for the `Behaviour Planning: A Toolbox for Diverse Planning` paper.

# Installation
Installation is easy; just run `python -m venv venv && source venv/bin/activate && pip install .` The package requires python `>=3.10,<3.14` and is tested on python3.10, 3.12 and 3.13.

# How to use
For classical tasks, two planners select the plans for a diversity indicator while planning:

```python
from unified_planning.io import PDDLReader
from behaviour_planning_smt import BehaviourSpace, BCoveragePlanner, BMaxSumPlanner

task = PDDLReader().parse_problem('PATH-TO-DOMAIN-FILE', 'PATH-TO-PROBLEM-FILE')

# The goal ordering, and the number of these objects that a plan uses.
space = BehaviourSpace(task, ['go', ('ru', ['rover0', 'rover1'])], quality_bound=1.0)

result = BCoveragePlanner(space).plan(k=5, timeout=600)   # or BMaxSumPlanner(space)
print(result.status, result.optimal_length, result.horizon)
for p in result.plans:
    print(p.plan.behaviour_str, p.behaviour['ru'], p.cost, p.plan)
```

* `BCoveragePlanner` returns as many distinct behaviours as there are, up to `k`, each with a cheapest plan.
* `BMaxSumPlanner` starts with a shortest plan and then adds the new behaviour farthest from those it has (the largest sum of dissimilarities), with its cheapest plan.
* `BehaviourSpace(task, [])` is the top-k version: `k` distinct plans, whatever their behaviour.

Plans have at most `floor(shortest length * quality_bound)` actions; cost is unit. When there are fewer behaviours than `k`, every further round adds one plan per behaviour. `status` is `complete`, `exhausted` (fewer than `k` plans exist within the bound), `unsolvable` or `timeout`, which still returns the plans found.

To score a plan set, use [Behaviour Spaces](https://github.com/MFaisalZaki/BehaviourSpaces4DiversityPlanning). [eval/](eval/) runs all of them on the IPC instances with [up-lab](https://github.com/MFaisalZaki/uplab), through the engine `behaviour_planning_smt.up_engine:BehaviourPlannerSMT`.

Numeric and oversubscription tasks are not supported: `BehaviourSpace` raises an `UnsupportedTaskError`.

Runnable tutorials live in [tutorials/](tutorials/), starting with [01_getting_started.py](tutorials/01_getting_started.py). They plan a bundled task, so `pip install .` is the only setup needed.

## Features
| Name | Feature | Configuration |
| ---- | ------- | ------------- |
| `go` | The order in which the goals are achieved | none |
| `ru` | The number of the given objects that a plan uses | a list of object names, or the path of a resources file |

A resources file has one entry per line, `(:resource NAME MINVALUE MAXVALUE STEPSIZE)`. For the rover domain:
```
(:resource rover0 0 100 5)
(:resource rover1 0 100 5)
(:resource rover2 0 100 5)
```
`NAME` is an object of the task. A plan uses it when one of its actions takes it as an argument. `ru` reads nothing but the name: the three numbers are required by the parser and then ignored. The format does not support comments.

# Tests
```
pip install '.[test]'
pytest -n auto                                # HYPOTHESIS_PROFILE=thorough for ten times the examples
```
The tests are properties, checked with [Hypothesis](https://hypothesis.readthedocs.io) on random tasks against every plan there is, found by brute force. With `up_lab_worker` installed they also test the engines.

# Citation
```
@article{abdelwahed2024behaviour,
  title={Behaviour Planning: A Toolbox for Diverse Planning},
  author={Abdelwahed, Mustafa F and Espasa, Joan and Toniolo, Alice and Gent, Ian P},
  journal={arXiv preprint arXiv:2405.04300},
  year={2024}
}
```
