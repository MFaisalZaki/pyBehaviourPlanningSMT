# Evaluation

The SMT planners against the ASP planners and Forbid Iterative, run with
[up-lab](https://github.com/MFaisalZaki/uplab). It is the evaluation of
[pyBehaviourPlanningASP](https://github.com/MFaisalZaki/pyBehaviourPlanningASP) with
the SMT planners added: the same 1076 instances, requests (k = 5, 10, 100, 1000 at
quality bound 1.0), limits (30 minutes, 16 GB), stages and reports.

```bash
eval/run.sh --smoke                  # three small tasks, on this machine
eval/run.sh --partition compute      # the whole evaluation, prepared for Slurm
eval/.venv/bin/uplab run eval/experiments/bplan-smt        # submit it
eval/.venv/bin/uplab status eval/experiments/bplan-smt     # follow it
eval/run.sh --report --dir eval/experiments/bplan-smt      # afterwards: the reports
eval/run.sh --local --include 'rovers/*' --max-per-domain 5   # a part of it, here
```

`run.sh` checks out up-lab (`.uplab`) and the ASP repository (`.asp`) at pinned
commits. From the latter come the instance list, the ASP planner, the Forbid
Iterative engine and the script that prepares, runs and reports, so none of these is
kept twice. `eval/.asp/eval/README.md` explains that script: what to do when a job
stops, how to submit runs yourself, and every file it writes.

It needs Python 3.13, `git`, `make` and a C++ compiler: Forbid Iterative is
compiled, and so is numpy 1.26, which pyPMT requires and which has no wheel for
Python 3.13. The first call therefore takes several minutes.

## What is run

| variant | planner |
|---|---|
| `bp-smt-topk`, `bp-smt-coverage`, `bp-smt-maxsum` | this repository |
| `bp-asp-topk`, `bp-asp-coverage`, `bp-asp-maxsum` | pyBehaviourPlanningASP |
| `fi-coverage`, `fi-maxsum` | Forbid Iterative, then a selection with Behaviour Spaces |

Eight variants, four requests and 1076 tasks are 34,432 runs. All variants are in one
experiment because `reports/diversity.csv` and `reports/diversity-summary.csv`
compare the instances that every variant solved. To leave a planner out, remove
its variants from `experiment.yaml`; the comparison is then over more instances.

Every plan set is scored after the runs by Behaviour Spaces, one scorer for every
variant. It differs from the planners in one case: goals achieved by one action
are tied for the planners, while the scorer lists them in a fixed order.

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
