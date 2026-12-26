"""ForbiddenBehaviorSMTPlanner counts the behaviours the other planners count, and
those of numeric and oversubscription tasks."""

import unified_planning.shortcuts as ups
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from behaviour_planning_smt.bss.behaviour_space import plan_length
from behaviour_planning_smt.fbi.planner import ForbiddenBehaviorSMTPlanner
from oracle import text
from strategies import cases, errands, soften


@settings(max_examples=40)
@given(cases(errands()))
def test_it_finds_every_behaviour(tmp_path_factory, case):
    assume(case.shortest > 0)
    resources = tmp_path_factory.mktemp('resources') / 'resources.txt'
    resources.write_text(''.join(f'(:resource {name} 0 100 5)\n' for name in case.resources))
    dims = [['go', {}], ['ru', str(resources)], ['cb', {'quality-bound': case.quality_bound}]]
    # its cost bound makes the length a dimension too
    behaviours = {(case.truth.behaviour(plan, case.resources), len(plan[0])) for plan in case.plans}
    planner = ForbiddenBehaviorSMTPlanner(case.problem, dims, horizon_length=case.shortest)
    plans = planner.plan(len(behaviours) + 1)
    assert len(plans) == min(len(behaviours) + 1, len(case.plans))
    assert {text(plan) for plan in plans} <= {text(plan) for plan in case.plans}
    assert len({plan.behaviour_str for plan in plans}) == len(behaviours)


def soft_plans(case, budget):
    assume(case.shortest > 0)
    try:
        return case.truth.soft_plans(budget)
    except OverflowError:
        assume(False)


@settings(max_examples=60)
@given(cases(errands()), st.data())
def test_soft_goals(case, data):
    """Every plan within the budget that ends with some goal, also one that goes on
    after a goal, and every pair of a length and a utility among them."""
    utilities = data.draw(st.lists(st.integers(1, 4), min_size=len(case.truth.goals), max_size=len(case.truth.goals)))
    q = data.draw(st.sampled_from([0.5, 0.75, 1.0]))
    budget = int(case.shortest * q)
    assume(budget > 0)
    expected = soft_plans(case, budget)
    behaviours = {(len(p[0]), sum(utilities[i] for i in case.truth.achieved(p))) for p in expected}
    problem = soften(case, utilities)
    assert plan_length(problem) == case.shortest
    k = data.draw(st.integers(1, len(expected) + 1))
    planner = ForbiddenBehaviorSMTPlanner(problem, [['cb', {'quality-bound': q}], ['uv', {}]],
                                          horizon_length=case.shortest)
    plans = planner.plan(k)
    assert len({text(plan) for plan in plans}) == len(plans) == min(k, len(expected))
    assert {text(plan) for plan in plans} <= {text(plan) for plan in expected}
    assert len({plan.behaviour_str for plan in plans}) == min(k, len(behaviours))
    assert planner.status == ('complete' if k <= len(expected) else 'exhausted')


@settings(max_examples=60)
@given(cases(errands()), st.data())
def test_final_values_of_numeric_fluents(case, data):
    """``fn`` tells plans apart by the box of the final value, the first and the last
    box taking what is outside the range."""
    assume(case.shortest > 0)
    problem = case.problem.clone()
    fuel = problem.add_fluent('fuel', ups.RealType(), default_initial_value=0)
    start = data.draw(st.integers(-3, 6))
    problem.set_initial_value(fuel(), start)   # explicit, as in PDDL: pyPMT ignores defaults
    change = {action.name: data.draw(st.integers(-3, 3)) for action in problem.actions}
    for action in problem.actions:
        action.add_increase_effect(fuel, change[action.name])
    low, step = data.draw(st.integers(0, 3)), data.draw(st.integers(1, 3))
    high = low + data.draw(st.integers(1, 6))
    boxes = len(range(low, high, step))

    def box(plan):
        final = start + sum(change[instance[0].action.name] for instance in plan[0])
        return min(max((final - low) // step, 0), boxes - 1)

    behaviours = {(len(plan[0]), box(plan)) for plan in case.plans}
    dims = [['cb', {'quality-bound': case.quality_bound}], ['fn', [f'(:function fuel {low} {high} {step})']]]
    plans = ForbiddenBehaviorSMTPlanner(problem, dims, horizon_length=case.shortest).plan(len(behaviours) + 1)
    assert len(plans) == min(len(behaviours) + 1, len(case.plans))
    assert {text(plan) for plan in plans} <= {text(plan) for plan in case.plans}
    assert len({plan.behaviour_str for plan in plans}) == len(behaviours)
