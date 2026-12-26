"""The engines up-lab runs say what the planners they wrap say."""

import sys
from pathlib import Path

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from unified_planning.shortcuts import MinimizeActionCosts, RealType

from oracle import text
from strategies import cases, errands, soften

pytest.importorskip('up_lab_worker', reason="the engine implements up-lab-worker's plan-set mixin")

from unified_planning.engines.results import PlanGenerationResultStatus as Status  # noqa: E402

from behaviour_planning_smt import PLANNERS, BehaviourSpace  # noqa: E402
from behaviour_planning_smt.up_engine import BehaviourPlannerSMT, ForbiddenBehaviourPlannerSMT  # noqa: E402

sys.path.insert(0, str(Path(__file__).parents[1] / 'eval' / 'symk'))
from symk_oversubscription import SymKOversubscription  # noqa: E402

indicators = st.sampled_from(sorted(PLANNERS))


@given(cases(), indicators, st.sampled_from(['kinds', 'names', 'none']), st.integers(1, 12))
def test_the_engine_reports_the_planners_result(case, indicator, source, k):
    robots = [o.name for o in case.problem.all_objects if o.type.name == 'robot']
    resources = {'kinds': {'kinds': ['Robot']}, 'names': case.resources, 'none': None}[source]
    names = {'kinds': robots, 'names': case.resources, 'none': []}[source]
    reported = []
    engine = BehaviourPlannerSMT(indicator, ['go', 'ru'], resources)
    result = engine.get_plan_set(case.problem, k, quality_bound=case.quality_bound, on_plan=reported.append)

    specs = ['go'] + ([('ru', names)] if names else [])
    expected = PLANNERS[indicator](BehaviourSpace(case.problem, specs, case.quality_bound)).plan(k)
    assert result.status == Status.SOLVED_SATISFICING
    assert reported == result.plans and len(result.plans) == len(expected)
    assert result.complete is (True if len(case.plans) < k else None)
    assert result.metrics == {
        'outcome': expected.status, 'features': 'go,ru' if names else 'go',
        'behaviours': str(len({p.behaviour for p in expected})),
        'optimal_length': str(case.shortest), 'cost_bound': str(case.bound)}


@given(cases(), indicators, st.data())
def test_action_costs_do_not_count(case, indicator, data):
    """A task with costs, read from numeric fluents, is planned by length, and its
    plans are plans of the task as given."""
    costly = case.problem.clone()
    price = costly.add_fluent('price', RealType(), default_initial_value=data.draw(st.integers(0, 9)))
    costly.add_quality_metric(MinimizeActionCosts({action: price() for action in costly.actions}))
    result = BehaviourPlannerSMT(indicator).get_plan_set(costly, 5, quality_bound=case.quality_bound)
    assert {text(plan) for plan in result.plans} <= {text(plan) for plan in case.plans}
    assert len(result.plans) == min(5, len(case.plans))
    assert all(step.action is costly.action(step.action.name) for plan in result.plans for step in plan.actions)


@given(cases(), indicators)
def test_a_numeric_task_is_refused(case, indicator):
    numeric = case.problem.clone()
    fuel = numeric.add_fluent('fuel', RealType(), default_initial_value=9)
    numeric.actions[0].add_decrease_effect(fuel, 1)
    engine = BehaviourPlannerSMT(indicator)
    engine.skip_checks = True
    result = engine.get_plan_set(numeric, 1)
    assert result.status == Status.UNSUPPORTED_PROBLEM and result.plans == []


@settings(max_examples=30)
@given(cases(errands()), st.sampled_from([0.5, 0.75, 1.0]), st.integers(1, 30))
def test_soft_goals(case, q, k):
    """On an oversubscription task the SMT engine returns plans that end with a goal
    within the budget, behaviours first, and SymK the shortest of them."""
    assume(case.shortest > 0)
    problem = soften(case, range(1, len(case.truth.goals) + 1))
    budget = int(case.shortest * q)
    try:
        expected = {text(plan): (len(plan[0]), sum(i + 1 for i in case.truth.achieved(plan)))
                    for plan in case.truth.soft_plans(budget)}
    except OverflowError:
        assume(False)
    reported = []
    smt = ForbiddenBehaviourPlannerSMT(['uv', 'fn']).get_plan_set(problem, k, quality_bound=q, timeout=60,
                                                                  on_plan=reported.append)
    announced = []
    symk = SymKOversubscription().get_plan_set(problem, k, quality_bound=q, timeout=60, on_plan=announced.append)
    assert reported == smt.plans and announced == symk.plans and smt.metrics['features'] == 'cb,uv'
    for result in (smt, symk):
        found = [text(plan) for plan in result.plans]
        assert result.metrics['cost_bound'] == str(budget)
        assert len(set(found)) == len(found) == min(k, len(expected)) and set(found) <= set(expected)
        assert all(step.action is problem.action(step.action.name) for plan in result.plans for step in plan.actions)
        assert bool(found) == (result.status == Status.SOLVED_SATISFICING)
    assert len({expected[text(plan)] for plan in smt.plans}) == min(k, len(set(expected.values())))
    assert sorted(len(plan.actions) for plan in symk.plans) == sorted(n for n, _ in expected.values())[:k]


@settings(max_examples=30)
@given(cases(errands()), st.integers(1, 12))
def test_numeric_tasks(case, k):
    """``fn`` reads a fluent of every object, and the first plan of pyPMT bounds the length."""
    assume(case.shortest > 0)
    problem = case.problem.clone()
    robot = problem.user_type('robot')
    used = problem.add_fluent('used', RealType(), default_initial_value=0, r=robot)
    for r in problem.objects(robot):
        problem.set_initial_value(used(r), 0)
    for name in ('start', 'do'):
        action = problem.action(name)
        action.add_increase_effect(used(action.r), 1)
    engine = ForbiddenBehaviourPlannerSMT(['go', 'fn'], {'fluents': {'used': [0, 20, 1]}})
    result = engine.get_plan_set(problem, k, quality_bound=1.0, timeout=60)
    length = int(result.metrics['reference_length'])
    assert result.metrics['features'] == 'cb,go,fn' and length >= case.shortest
    assert result.status == Status.SOLVED_SATISFICING and result.plans
    assert all(case.shortest <= len(plan.actions) <= length for plan in result.plans)
    shortest = {text(plan) for plan in case.plans if len(plan[0]) == case.shortest}
    if length == case.shortest:
        assert {text(plan) for plan in result.plans} <= shortest
        assert len(result.plans) == min(k, len(shortest))
        uses = [tuple(sum(str(a).startswith(('start', 'do')) and r.name in map(str, a.actual_parameters)
                          for a in plan.actions) for r in problem.objects(robot)) for plan in result.plans]
        assert int(result.metrics['behaviours']) >= len(set(uses))
