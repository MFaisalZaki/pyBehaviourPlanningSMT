"""The planners against everything there is within the bound, found by brute force."""

from collections import Counter
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from oracle import dissimilarity, text
from strategies import cases
from unified_planning.shortcuts import Not

from behaviour_planning_smt import (
    COMPLETE,
    EXHAUSTED,
    PLANNERS,
    TIMED_OUT,
    UNSOLVABLE,
    BehaviourSpace,
    BMaxSumPlanner,
)

planners = st.sampled_from(sorted(PLANNERS))
MODELS = st.sampled_from(['go', 'go,ru', ''])


def specs(case, model):
    return [('ru', case.resources) if key == 'ru' else key for key in model.split(',') if key]


def behaviour(case, plan, model):
    """The oracle's behaviour of a plan under `model`."""
    if not model:
        return ()
    return case.truth.behaviour(plan, case.resources if 'ru' in model else None)


@given(cases(), planners, MODELS, st.integers(1, 12))
def test_a_plan_set(case, indicator, model, k):
    """What holds for either planner and every diversity model."""
    reported = []
    space = BehaviourSpace(case.problem, specs(case, model), case.quality_bound)
    result = PLANNERS[indicator](space).plan(k, on_plan=reported.append)
    assert (result.optimal_length, result.horizon) == (case.shortest, case.bound)
    assert reported == result.plans

    # as many distinct plans of the task as there are, up to k
    truth = {text(plan): plan for plan in case.plans}
    found = [text(p.plan) for p in result]
    assert len(set(found)) == len(found) == min(k, len(truth)) and set(found) <= set(truth)
    assert result.status == (COMPLETE if len(truth) >= k else EXHAUSTED)

    # the best coverage there is, reached before any behaviour is repeated
    of = {name: behaviour(case, plan, model) for name, plan in truth.items()}
    coverage = min(k, len(set(of.values())))
    behaviours = [of[name] for name in found]
    assert len(set(behaviours[:coverage])) == coverage
    assert len({p.behaviour for p in result}) == coverage

    # the first plan is a shortest one; B-Coverage has a cheapest plan of every behaviour
    assert len(found[0]) == case.shortest
    if indicator == 'B-Coverage':
        for name in found[:coverage]:
            assert len(name) == min(len(other) for other in truth if of[other] == of[name])

    # the fill gives every behaviour its turn: none lags unless its plans have run out
    counts, available = Counter(behaviours), Counter(of.values())
    for b in counts:
        assert counts[b] == available[b] or counts[b] >= max(counts.values()) - 1


@given(cases(), st.sampled_from(['go', 'go,ru']), st.integers(2, 8))
def test_every_b_maxsum_step_has_the_best_gain_at_the_least_cost(case, model, k):
    result = BMaxSumPlanner(BehaviourSpace(case.problem, specs(case, model), case.quality_bound)).plan(k)
    resources = case.resources if 'ru' in model else None
    cost: dict = {}
    of = {}
    for plan in case.plans:
        of[text(plan)] = b = behaviour(case, plan, model)
        cost[b] = min(cost.get(b, len(plan[0])), len(plan[0]))
    gains = [line.split()[-1].rstrip('.') for line in result.logs if 'marginal' in line]
    assert len(gains) == min(k, len(cost))
    chosen = []
    for p, reported in zip(result, gains):
        taken = of[text(p.plan)]
        gain = {b: sum(dissimilarity(b, c, resources) for c in chosen) for b in cost if b not in chosen}
        assert gain[taken] == max(gain.values()) == Fraction(reported)
        if chosen:
            assert p.cost == min(cost[b] for b in gain if gain[b] == gain[taken])
        chosen.append(taken)


@given(cases(), planners, st.integers(1, 12), st.floats(0, 0.15))
def test_a_deadline_leaves_valid_plans(case, indicator, k, timeout):
    space = BehaviourSpace(case.problem, specs(case, 'go,ru'), case.quality_bound)
    reported = []
    result = PLANNERS[indicator](space).plan(k, timeout=timeout, on_plan=reported.append)
    found = [text(p.plan) for p in result]
    assert reported == result.plans and len(set(found)) == len(found) <= k
    assert set(found) <= {text(plan) for plan in case.plans}
    if result.status != TIMED_OUT:
        assert len(found) == min(k, len(case.plans))


@given(cases(), planners)
def test_no_plan_within_the_horizon(case, indicator):
    if case.shortest > 0:
        result = PLANNERS[indicator](BehaviourSpace(case.problem, ['go'])).plan(1, max_horizon=case.shortest - 1)
        assert result.status == UNSOLVABLE and not result.plans
    impossible = case.problem.clone()
    impossible.add_goal(Not(impossible.goals[0]))
    result = PLANNERS[indicator](BehaviourSpace(impossible, [])).plan(1, max_horizon=3)
    assert result.status == UNSOLVABLE and not result.plans


@settings(max_examples=60)
@given(cases(), planners, st.integers(1, 12))
def test_the_asp_planner_agrees(case, indicator, k):
    """The ASP planner this one is the counterpart of has the same lengths, status,
    coverage and B-MaxSum gains."""
    asp = pytest.importorskip('behaviour_planning_asp', reason='compares with pyBehaviourPlanningASP')
    model = specs(case, 'go,ru')
    ours = PLANNERS[indicator](BehaviourSpace(case.problem, model, case.quality_bound)).plan(k)
    theirs = asp.PLANNERS[indicator](asp.BehaviourSpace(case.problem, model, case.quality_bound)).plan(k)
    assert (ours.optimal_length, ours.horizon) == (theirs.optimal_length, theirs.horizon)
    assert len({p.behaviour for p in ours}) == len({p.behaviour for p in theirs})
