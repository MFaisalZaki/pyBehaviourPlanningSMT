# Diversity indicators Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** B-Coverage, B-MaxSum and top-k planning in the SMT planner, evaluated with up-lab.

**Architecture:** One incremental z3 solver per call over pyPMT's step encoding: assumptions pick the length, features are Boolean and pseudo-Boolean constraints, selection and fill run on the same solver.

**Tech Stack:** z3, pyPMT, unified-planning, up-fast-downward, behaviour-spaces, up-lab, Hypothesis.

**Spec:** docs/superpowers/specs/2026-12-26-diversity-indicators-design.md

## Global Constraints

- Branch `update-diversity-indicators`, from `paper-refactor`.
- Package keeps `python >=3.10`; the up-lab engine needs 3.13.
- Tests are Hypothesis properties. No unit test cases.
- Behaviour, status names, engine metrics as in the ASP package.

## Review Focus

- Goal already true at the start: one empty plan, status `exhausted`.
- One action achieving two goals: equal ranks, a behaviour of its own.
- `move(a, a)`: add wins, the action is not lost.
- `r1` and `r10` both objects: only the listed one counts.
- Deadline during any phase: status `timeout`, the plans found so far are returned.

### Task 1: The encoded task

**Files:** Create `behaviour_planning_smt/task.py`, `tests/strategies.py`, `tests/oracle.py`, `tests/test_task.py`

**Interfaces:** Produces `EncodedTask(problem)` with `ctx`, `solver`, `length`, `goals: tuple[str]`, `extend()`, `at_most(h) -> z3.BoolRef`, `reached(h) -> z3.BoolRef`, `goal_at(i, t)`, `uses(object_name) -> z3.BoolRef`, `plan(model) -> (SequentialPlan, tuple[z3.BoolRef])`; `UnsupportedTaskError`. `oracle.all_plans(problem, bound)` enumerates by brute force with add-wins semantics.

- [ ] Property: for random tasks, the plans of the solver within a bound are exactly the oracle's
- [ ] Implement, run `pytest tests/test_task.py`, commit

### Task 2: Features and diversity model

**Files:** Create `behaviour_planning_smt/diversity_model.py`, `behaviour_planning_smt/features/{__init__,base,goal_ordering,resource_count}.py`, `tests/test_features.py`

**Interfaces:** Produces `Behaviour`, `BehaviourPlan`, `DiversityModel.from_specs(task, specs)` with `behaviour(model)`, `literals(behaviour)`, `similarity(chosen) -> (terms, total)`, `FEATURES`.

- [ ] Property: the behaviour read from the solver is the one computed from the plan's states
- [ ] Property: with a behaviour's literals asserted, the solver returns only that behaviour
- [ ] Implement, run, commit

### Task 3: The planners

**Files:** Create `behaviour_planning_smt/behaviour_space.py`, `behaviour_planning_smt/planners/{__init__,base,b_coverage,b_maxsum}.py`, `tests/test_planners.py`; modify `behaviour_planning_smt/__init__.py`

**Interfaces:** Produces `BehaviourSpace(problem, features, quality_bound=1.0, validate=False)`; `BCoveragePlanner(space).plan(k, timeout, max_horizon, on_plan) -> DiversePlanningResult`; `PLANNERS`, statuses.

- [ ] Properties against the oracle: valid, distinct, within the bound; coverage is `min(k, behaviours)`; each behaviour's first plan is a cheapest one; every B-MaxSum step has the best gain and is cheapest; the fill is balanced; `exhausted` means all plans; a deadline returns a prefix
- [ ] Property: the same behaviours and gains as the ASP planners (skipped if not installed)
- [ ] Implement, run, commit

### Task 4: The old planner's `go`, `ru` and parsers

**Files:** Modify `bss/behaviour_space.py`, `bss/encodings/common.py`, `bss/features/{landmark_predicate_ordering,goal_predicate_ordering,resources,functions}.py`, `pyproject.toml`; create `tests/test_forbidden_behaviour_planner.py`

- [ ] Property: on random tasks the old planner finds as many behaviours as the oracle has
- [ ] Implement, run the tutorials, commit

### Task 5: Engine and evaluation

**Files:** Create `behaviour_planning_smt/up_engine.py`, `eval/{experiment.yaml,run.py,run.sh,README.md}`, `tests/test_up_engine.py`; modify `README.md`, `.gitignore`, `pyproject.toml`; create `tutorials/07_diversity_indicators.py`

**Interfaces:** Produces `behaviour_planning_smt.up_engine:BehaviourPlannerSMT(indicator, features, resources, max_horizon, validate)`.

- [ ] Property: the engine's metrics and completeness agree with the planner's result
- [ ] `eval/run.sh --smoke` ends with every run solved and valid; then a subset, reports read
- [ ] Commit, push
