"""ForbiddenBehaviorSMTPlanner counts the behaviours the other planners count."""

from hypothesis import assume, given, settings

from behaviour_planning_smt.fbi.planner import ForbiddenBehaviorSMTPlanner
from oracle import text
from strategies import cases, errands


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
