"""The engines up-lab runs say what the planners they wrap say."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from unified_planning.shortcuts import MinimizeActionCosts, RealType

from oracle import text
from strategies import cases

pytest.importorskip('up_lab_worker', reason="the engine implements up-lab-worker's plan-set mixin")

from unified_planning.engines.results import PlanGenerationResultStatus as Status  # noqa: E402

from behaviour_planning_smt import PLANNERS, BehaviourSpace  # noqa: E402
from behaviour_planning_smt.up_engine import BehaviourPlannerSMT  # noqa: E402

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
