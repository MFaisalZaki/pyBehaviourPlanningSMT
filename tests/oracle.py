"""What the planners should find, computed without a solver: every plan within a
bound by forward search, with the behaviour read off its states."""

from __future__ import annotations

from fractions import Fraction
from itertools import product

from unified_planning.plans import ActionInstance


class GroundTask:
    """A task of tests/strategies.py run directly: an add wins over a delete."""

    def __init__(self, problem) -> None:
        self.problem = problem
        self.initial = frozenset(self._key(atom) for atom, value in problem.initial_values.items() if value.is_true())
        literals = [goal for goal in problem.goals if not goal.is_or()]
        self.goals = sorted({(str(goal), *self._literal(goal, {})) for goal in literals})
        self.disjunctions = [goal for goal in problem.goals if goal.is_or()]
        self.actions = []
        for action in problem.actions:
            for args in product(*(list(problem.objects(p.type)) for p in action.parameters)):
                binding = {p.name: o.name for p, o in zip(action.parameters, args)}
                effects = [(self._literal(e.fluent, binding)[0], e.value.is_true(),
                            e.condition) for e in action.effects]
                parameters = tuple(map(problem.environment.expression_manager.ObjectExp, args))
                self.actions.append((ActionInstance(action, parameters), binding, action.preconditions, effects))

    def _key(self, atom, binding=None):
        args = (binding[a.parameter().name] if a.is_parameter_exp() else a.object().name for a in atom.args)
        return (atom.fluent().name, *args)

    def _literal(self, expression, binding):
        if expression.is_not():
            return self._key(expression.arg(0), binding), False
        return self._key(expression, binding), True

    def _holds(self, expression, state, binding=None) -> bool:
        if expression.is_bool_constant():
            return expression.is_true()
        if expression.is_or():
            return any(self._holds(e, state, binding) for e in expression.args)
        atom, wanted = self._literal(expression, binding)
        return (atom in state) == wanted

    def _apply(self, state, action):
        _, binding, conditions, effects = action
        if not all(self._holds(condition, state, binding) for condition in conditions):
            return None
        fires = [(atom, value) for atom, value, when in effects if self._holds(when, state, binding)]
        return (state - {a for a, v in fires if not v}) | {a for a, v in fires if v}

    def _done(self, state):
        return (all((atom in state) == wanted for _, atom, wanted in self.goals)
                and all(self._holds(goal, state) for goal in self.disjunctions))

    def plans(self, bound: int):
        """Every plan of at most `bound` actions that stops when the goal first
        holds, as ``(actions, states)``, shortest first."""
        found, frontier = [], [((), (self.initial,))]
        for cost in range(bound + 1):
            following = []
            for steps, states in frontier:
                if self._done(states[-1]):
                    found.append((steps, states))
                elif cost < bound:
                    for action in self.actions:
                        state = self._apply(states[-1], action)
                        if state is not None:
                            following.append(((*steps, action), (*states, state)))
            frontier = following
            if len(frontier) > 20000:
                raise OverflowError
        return found

    def soft_plans(self, bound: int):
        """Every sequence of 1 to `bound` applicable actions, as ``(actions, states)``,
        after which some goal holds: the plans of the task with soft goals."""
        found, frontier = [], [((), (self.initial,))]
        for _ in range(bound):
            frontier = [((*steps, action), (*states, state)) for steps, states in frontier
                        for action in self.actions if (state := self._apply(states[-1], action)) is not None]
            if len(frontier) > 2000:
                raise OverflowError
            found += [plan for plan in frontier if self.achieved(plan)]
        return found

    def achieved(self, plan) -> list[int]:
        """The numbers of the goals that hold at the end of the plan."""
        return [i for i, (_, atom, wanted) in enumerate(self.goals) if (atom in plan[1][-1]) == wanted]

    def shortest(self, limit: int) -> int | None:
        """The length of a shortest plan, by breadth-first search over states."""
        layer, seen = {self.initial}, {self.initial}
        for cost in range(limit + 1):
            if any(map(self._done, layer)):
                return cost
            layer = {s for state in layer for a in self.actions if (s := self._apply(state, a)) is not None} - seen
            seen |= layer
        return None

    def behaviour(self, plan, resources=None):
        """``(ranks, count)``: the rank of every goal and, given resources, how many are used."""
        steps, states = plan
        first = [next(t for t, state in enumerate(states) if (atom in state) == wanted)
                 for _, atom, wanted in self.goals]
        ranks = tuple(sum(other < mine for other in first) for mine in first)
        if resources is None:
            return (ranks,)
        return ranks, len({name for _, binding, _, _ in steps for name in binding.values()} & set(resources))


def text(plan) -> tuple[str, ...]:
    """An oracle plan's or a Unified Planning plan's identity."""
    steps = plan.actions if hasattr(plan, 'actions') else [step[0] for step in plan[0]]
    return tuple(map(str, steps))


def dissimilarity(a, b, resources=None) -> Fraction:
    """The mean of the features' dissimilarities, straight from their definitions."""
    parts = [Fraction(sum(x != y for x, y in zip(a[0], b[0])), len(a[0]))]
    if resources is not None:
        parts.append(min(Fraction(1), Fraction(abs(a[1] - b[1]), max(1, len(resources) - 1))))
    return sum(parts) / len(parts)
