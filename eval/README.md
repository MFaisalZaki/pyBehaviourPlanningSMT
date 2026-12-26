# Evaluation

The SMT planners against Forbid Iterative on the 1076 classical instances of
`instances.yaml`, run with
[up-lab](https://github.com/MFaisalZaki/uplab): k = 5, 10, 100 and 1000 plans at
quality bound 1.0, 30 minutes and 16 GB per run. Every run is planned, its plans are
validated, and Behaviour Spaces scores their diversity.

```bash
eval/run.sh --smoke                  # three small tasks, on this machine
eval/run.sh --partition compute      # the whole evaluation, prepared for Slurm
eval/.venv/bin/uplab run eval/experiments/bplan-smt        # submit it
eval/.venv/bin/uplab status eval/experiments/bplan-smt     # follow it
eval/run.sh --report                 # when it has ended: the reports
eval/run.sh --partition compute --without fi                  # without Forbid Iterative
eval/run.sh --local --include 'rovers/*' --max-per-domain 5   # a part of it, here
```

`run.sh` checks up-lab out at a pinned commit (`.uplab`) and installs it (`.venv`).
Every repository it downloads is public.

It needs Python 3.13, `git`, `make` and a C++ compiler: Forbid Iterative is compiled,
and so is numpy 1.26, which pyPMT requires and which has no wheel for Python 3.13. The first call therefore takes several
minutes.

## What is run

| variant | planner |
|---|---|
| `bp-smt-topk` | k distinct plans, without a diversity model |
| `bp-smt-coverage` | B-Coverage over `go` and, in domains with resources, `ru` |
| `bp-smt-maxsum` | B-MaxSum over the same |
| `fi-coverage`, `fi-maxsum` | Forbid Iterative, then a selection for the same indicator (`fi/`) |

Five variants, four requests and 1076 tasks are 21,520 runs; 12,912 without Forbid
Iterative. A planner left out can be added later: prepare and submit again without
`--without`, and only the runs that have no result are run.

[Forbid Iterative](https://github.com/IBM/forbiditerative), through
[up-fi](https://github.com/MFaisalZaki/up-fi), does not plan for a diversity model. Its
top-k planner finds the `pool_factor * k` shortest plans within the bound, in at most
`pool_time` of the time limit, and Behaviour Spaces selects k of them.

Behaviour Spaces is the
one scorer for every variant. It differs from the planners in one case: goals achieved
by one action are tied for the planners, while the scorer lists them in a fixed order.

## On Slurm

`uplab run` queues a small controller job. It submits the runs as job arrays, 100 at a
time (`array_parallelism`), and collects the results when the last one has ended.

* The controller submits itself again before its own time limit. If it is cancelled
  or lost, repeat `uplab run`: it submits what is left.
* A run that reaches its time or memory limit is recorded as `TIMEOUT` or `MEMOUT`
  with the plans it had found, and is not submitted again.
* A run that is lost otherwise is submitted once more.
* If the controller ended before collecting,
  `eval/.venv/bin/uplab collect eval/experiments/bplan-smt -j 8` loads what there is.

The runs use this checkout: do not edit the planner or `git pull` while they are
queued. An experiment directory holds absolute paths, so do not move it.

## Results

In `eval/experiments/<name>/`:

| | |
|---|---|
| `reports/coverage.csv` | per request, variant and domain: the instances solved, with at least k distinct valid plans |
| `reports/diversity.csv`, `diversity-summary.csv` | the indicators, on the instances that every variant solved |
| `reports/plansets.csv`, `errors.csv` | per run: plans asked, returned, valid, distinct; and the errors |
| `exports/` | every recorded value as CSV: `runs.csv`, `plans.csv`, `tasks.csv`, `metrics.csv` |
| `runs/<run-id>/` | what was asked, the result, the plans, their validation and scores |

## The numerical and oversubscription experiments

Two more experiments run `ForbiddenBehaviorSMTPlanner`, with the same commands and
`--experiment`:

```bash
eval/run.sh --experiment eval/numerical.yaml --smoke
eval/run.sh --experiment eval/numerical.yaml --partition compute
eval/.venv/bin/uplab run eval/experiments/bplan-smt-numerical
eval/run.sh --experiment eval/numerical.yaml --report

eval/run.sh --experiment eval/oversubscription.yaml --smoke      # and so on
```

| | `numerical.yaml` | `oversubscription.yaml` |
|---|---|---|
| tasks | the 1310 of pyPMT's numeric-domains (`numerical-instances.yaml`) | the 1076 classical ones, with optional goals worth 2, 4, 6, ... in the order of the problem file |
| planners | `fbi-smt` | `fbi-smt`, and `symk`: SymK's k shortest plans within the budget (`symk/`) |
| behaviour | `go`, `cb` and, in 13 domains, `fn` | `cb` and `uv` |
| quality bounds | 1.0, 2.0 times the length of pyPMT's first plan | 0.25, 0.5, 0.75, 1.0 times that of a shortest plan for all goals |
| k | 5, 10, 100, 1000 | 5, 10, 100, 1000 |
| runs | 10,480 | 34,432 |

Behaviour Spaces scores these runs too, and differs from the planner in two
dimensions. Its `uv` counts a goal that held at any time and says which goals they
were, where the planner's is the total utility at the end. Its `cb` is the plan's
cost under the task's metric, where the planner's is the length. The planner's own
count is `engine.behaviours` in `exports/runs.csv`.
