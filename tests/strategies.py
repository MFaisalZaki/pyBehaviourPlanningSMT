"""Random small planning tasks, of two families: arbitrary ones, for the encoding
(negative and disjunctive conditions, conditional effects, actions that add and
delete the same fact), and errands, which have many behaviours of different costs."""

from __future__ import annotations

from dataclasses import dataclass

import unified_planning.shortcuts as ups
from hypothesis import assume
from hypothesis import strategies as st
from unified_planning.exceptions import UPConflictingEffectsException
from unified_planning.model.metrics import Oversubscription

from oracle import GroundTask

ups.get_environment().credits_stream = None

LIMIT = 5   # the longest shortest plan


@dataclass
class Case:
    """A solvable task with every plan within the cost bound."""

    problem: ups.Problem
    resources: list[str]
    quality_bound: float
    truth: GroundTask
    shortest: int
    bound: int
    plans: list

    def __repr__(self) -> str:
        return f'q={self.quality_bound} resources={self.resources} shortest={self.shortest}\n{self.problem}'


@st.composite
def arbitrary(draw):
    # r1 and r10: a name inside another. A fluent r with r1 and r_1, likewise.
    robot, thing = ups.UserType('robot'), ups.UserType('thing')
    objects = [ups.Object(name, robot) for name in ('r1', 'r10', 'r2')[:draw(st.integers(1, 3))]]
    objects += [ups.Object(name, thing) for name in ('x', 'x_y')[:draw(st.integers(1, 2))]]
    problem = ups.Problem('random')
    fluents = [problem.add_fluent('p', ups.BoolType(), default_initial_value=False, a=thing),
               problem.add_fluent('p_x', ups.BoolType(), default_initial_value=False, a=robot),
               problem.add_fluent('q', ups.BoolType(), default_initial_value=False, a=robot, b=thing),
               problem.add_fluent('done', ups.BoolType(), default_initial_value=False)]
    problem.add_objects(objects)

    def atom(terms):
        fluent = draw(st.sampled_from([f for f in fluents
                                       if all(any(t.type == p.type for t in terms) for p in f.signature)]))
        return fluent(*(draw(st.sampled_from([t for t in terms if t.type == p.type])) for p in fluent.signature))

    def literal(terms):
        expression = atom(terms)
        return ups.Not(expression) if draw(st.booleans()) else expression

    def condition(terms):
        return ups.Or(literal(terms), literal(terms)) if draw(st.integers(0, 3)) == 0 else literal(terms)

    for number in range(draw(st.integers(1, 3))):
        types = draw(st.lists(st.sampled_from([robot, thing]), min_size=1, max_size=2))
        action = ups.InstantaneousAction(f'act{number}', **{f'v{i}': t for i, t in enumerate(types)})
        for _ in range(draw(st.integers(0, 1))):
            action.add_precondition(condition(action.parameters))
        for _ in range(draw(st.integers(1, 3))):
            when = condition(action.parameters) if draw(st.integers(0, 4)) == 0 else True
            try:
                action.add_effect(atom(action.parameters), draw(st.integers(0, 3)) > 0, when)
            except UPConflictingEffectsException:
                assume(False)
        problem.add_action(action)
    if draw(st.booleans()):   # move(x, x) adds what it deletes
        move = ups.InstantaneousAction('move', a=thing, b=thing)
        p, done = fluents[0], fluents[3]
        move.add_precondition(p(move.a))
        move.add_effect(p(move.a), False)
        move.add_effect(p(move.b), True)
        move.add_effect(done, True)
        problem.add_action(move)
    for _ in range(draw(st.integers(0, 2))):
        problem.set_initial_value(atom(objects), True)
    for _ in range(draw(st.integers(1, 3))):
        problem.add_goal(literal(objects) if draw(st.integers(0, 3)) == 0 else atom(objects))
    if draw(st.integers(0, 3)) == 0:
        either, other = atom(objects), atom(objects)
        assume(either != other)   # else it simplifies to a goal atom
        problem.add_goal(ups.Or(either, other))
    return problem


@st.composite
def errands(draw):
    """Robots get things done in any order. What varies is who can do what, what
    has to come first, whether a robot costs an action to start, and whether an
    action gets two things done at once."""
    robot, thing = ups.UserType('robot'), ups.UserType('thing')
    robots = [ups.Object(name, robot) for name in ('r1', 'r10', 'r2', 'r3')[:draw(st.integers(1, 4))]]
    things = [ups.Object(name, thing) for name in ('x', 'x_y', 'z')[:draw(st.integers(2, 3))]]
    problem = ups.Problem('errands')
    done = problem.add_fluent('done', ups.BoolType(), default_initial_value=False, a=thing)
    on = problem.add_fluent('on', ups.BoolType(), default_initial_value=False, r=robot)
    able = problem.add_fluent('able', ups.BoolType(), default_initial_value=False, r=robot, a=thing)
    problem.add_objects(robots + things)

    start = ups.InstantaneousAction('start', r=robot)
    start.add_precondition(ups.Not(on(start.r)))
    start.add_effect(on(start.r), True)
    do = ups.InstantaneousAction('do', r=robot, a=thing)
    do.add_precondition(on(do.r))
    do.add_precondition(able(do.r, do.a))
    do.add_effect(done(do.a), True)
    problem.add_actions([start, do])
    if draw(st.booleans()):
        both = ups.InstantaneousAction('both', r=robot, a=thing, b=thing)
        for a in (both.a, both.b):
            both.add_precondition(able(both.r, a))
            both.add_effect(done(a), True)
        both.add_precondition(on(both.r))
        problem.add_action(both)
    if draw(st.booleans()):
        first, then = draw(st.permutations(things))[:2]
        late = ups.InstantaneousAction('late', r=robot)
        late.add_precondition(done(first))
        late.add_effect(done(then), True)
        problem.add_action(late)

    for r in robots:
        problem.set_initial_value(on(r), draw(st.booleans()))
        for a in things:
            problem.set_initial_value(able(r, a), draw(st.integers(0, 3)) > 0)
    for a in things:
        problem.add_goal(done(a))
    return problem


@st.composite
def cases(draw, family=None):
    problem = draw(st.one_of(arbitrary(), errands(), errands()) if family is None else family)
    quality_bound = draw(st.sampled_from([1.0, 1.0, 1.5, 2.0]))
    truth = GroundTask(problem)
    goals = {(atom, wanted) for _, atom, wanted in truth.goals}
    assume(goals and all((atom, not wanted) not in goals for atom, wanted in goals))
    shortest = truth.shortest(LIMIT)
    assume(shortest is not None)
    bound = min(int(shortest * quality_bound), LIMIT + 1)
    assume(bound == int(shortest * quality_bound))
    try:
        plans = truth.plans(bound)
    except OverflowError:
        assume(False)
    assume(len(plans) <= 1000)
    robots = [o.name for o in problem.all_objects if o.type.name == 'robot']
    resources = draw(st.lists(st.sampled_from(robots), min_size=1, unique=True))
    return Case(problem, resources, quality_bound, truth, shortest, bound, plans)


def soften(case, utilities):
    """The task with a utility for each goal, in the oracle's order, instead of goals."""
    problem = case.problem.clone()
    goals = sorted(problem.goals, key=str)
    assert [str(goal) for goal in goals] == [name for name, _, _ in case.truth.goals]
    problem.clear_goals()
    problem.add_quality_metric(Oversubscription(dict(zip(goals, utilities))))
    return problem
