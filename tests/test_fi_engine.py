"""The Forbid Iterative baseline (eval/fi) against every shortest plan there is.

Needs up_fi, which compiles Forbid Iterative, and is skipped without it."""

import sys
from pathlib import Path

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from unified_planning.shortcuts import MinimizeActionCosts

from oracle import text
from strategies import cases, errands

pytest.importorskip('up_lab_worker', reason="the engine implements up-lab-worker's plan-set mixin")
pytest.importorskip('up_fi', reason="the plans are Forbid Iterative's")
sys.path.insert(0, str(Path(__file__).parents[1] / 'eval' / 'fi'))

from fi_behaviour_selection import FIBehaviourSelection  # noqa: E402
from unified_planning.engines.results import PlanGenerationResultStatus as Status  # noqa: E402


@settings(max_examples=25)
@given(cases(errands()), st.sampled_from(['B-Coverage', 'B-MaxSum']), st.integers(1, 12), st.booleans())
def test_the_selection_from_all_shortest_plans(case, indicator, k, costly):
    """With a pool of every shortest plan, k of them are returned, with as many
    behaviours as there are, up to k."""
    assume(case.shortest > 0)
    problem = case.problem
    shortest = {text(plan) for plan in case.plans if len(plan[0]) == case.shortest}
    if costly:   # the costs do not count
        problem = problem.clone()
        problem.add_quality_metric(MinimizeActionCosts({a: i + 2 for i, a in enumerate(problem.actions)}))
    resources = {'kinds': ['robot']}
    engine = FIBehaviourSelection(indicator, ['go', 'ru'], resources, pool_factor=max(10, len(shortest) + 1))
    result = engine.get_plan_set(problem, k)
    found = [text(plan) for plan in result.plans]
    assert result.status == Status.SOLVED_SATISFICING and result.metrics['optimal_length'] == str(case.shortest)
    assert len(set(found)) == len(found) == min(k, len(shortest)) and set(found) <= shortest
    assert all(step.action is problem.action(step.action.name) for plan in result.plans for step in plan.actions)

    # Goals achieved by one action are tied for the SMT planner; Behaviour Spaces puts
    # them in an order, so it may see fewer behaviours, and does not see more.
    robots = engine.resource_names(problem)
    behaviours = {case.truth.behaviour(plan, robots) for plan in case.plans if len(plan[0]) == case.shortest}
    ties = any(len(set(ranks)) < len(ranks) for ranks, _ in behaviours)
    count = int(result.metrics['behaviours'])
    assert count <= min(k, len(behaviours)) and (ties or count == min(k, len(behaviours)))
    everything = engine.get_plan_set(problem, len(shortest))
    assert count == min(k, int(everything.metrics['behaviours']))


@settings(max_examples=10)
@given(cases(errands()))
def test_out_of_time(case):
    assume(case.shortest > 0)
    result = FIBehaviourSelection().get_plan_set(case.problem, 2, timeout=0.01)
    assert result.status == Status.TIMEOUT and result.plans == [] and result.metrics['outcome'] == 'timeout'
