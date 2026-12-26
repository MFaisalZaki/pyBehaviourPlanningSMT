"""The encoded task and the features: the solver's models are the task's plans,
and their behaviours are those of the plans' states."""

from collections import Counter

import z3
from hypothesis import given
from hypothesis import strategies as st
from oracle import text
from strategies import arbitrary, cases, errands

from behaviour_planning_smt import BehaviourSpace
from behaviour_planning_smt.task import SAT, UNSAT, Deadline, Program

FOREVER = Deadline(None)


def program(space, bound):
    result = Program(space.task)
    while result.length < bound:
        result.extend()
    result.solver.add(result.reached(bound))
    space.model.encode(result)
    return result


def models(space, encoded, *assumptions):
    """Every plan the solver has under the assumptions."""
    encoded.solver.push()
    found = []
    while True:
        outcome, model = encoded.solve(FOREVER, *assumptions)
        if outcome == UNSAT:
            break
        assert outcome == SAT
        found.append(space.read(encoded, model))
        encoded.solver.add(z3.Or(z3.BoolVal(False, encoded.ctx), *map(z3.Not, found[-1].variables)))
    encoded.solver.pop()
    return found


def values(space, case, plan):
    """The oracle's behaviour in the order in which the feature keeps the goals."""
    (ranks, *rest), order = case.truth.behaviour(plan, case.resources), [t for t, _, _ in case.truth.goals]
    return (tuple(ranks[order.index(label)] for label in space.task.labels), *rest)


@given(st.one_of(cases(arbitrary()), cases(errands())))
def test_the_models_are_the_plans_within_the_bound_with_their_behaviours(case):
    space = BehaviourSpace(case.problem, ['go', ('ru', case.resources)])
    found = models(space, program(space, case.bound))
    assert Counter((text(p.plan), p.behaviour.values) for p in found) == \
        Counter((text(plan), values(space, case, plan)) for plan in case.plans)
    assert all(p.cost == len(p.plan.actions) and p.plan.behaviour_attr == p.behaviour for p in found)


@given(cases(), st.data())
def test_a_behaviours_literals_hold_for_exactly_its_plans(case, data):
    space = BehaviourSpace(case.problem, ['go', ('ru', case.resources)])
    encoded = program(space, case.bound)
    plans = models(space, encoded)
    wanted = data.draw(st.sampled_from(plans)).behaviour
    literals = space.model.literals(wanted)
    assert Counter(text(p.plan) for p in models(space, encoded, *literals)) == \
        Counter(text(p.plan) for p in plans if p.behaviour == wanted)
