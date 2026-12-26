"""Goal ordering: the order in which a plan first achieves each goal."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from itertools import groupby

import z3

from behaviour_planning_smt.features.base import Feature, Terms
from behaviour_planning_smt.task import Program

# The rank of each goal, in the order of the task's goals.
Ranks = tuple[int, ...]


class GoalOrderingFeature(Feature[Ranks]):
    """The order in which the goal's conjuncts are first achieved.

    A goal's rank is the number of goals first achieved strictly before it, so
    goals achieved by one action share a rank, as do those that hold initially
    (rank 0). The dissimilarity is the fraction of goals whose rank differs.
    """

    key = 'go'

    def __init__(self, task, config=None) -> None:
        super().__init__(task, config)
        if not task.goals:
            raise ValueError('The goal-ordering feature needs at least one conjunctive goal atom.')

    @property
    def scale(self) -> int:
        return len(self.task.goals)

    def encode(self, program: Program) -> None:
        super().encode(program)
        goals, times = range(self.scale), range(program.length + 1)
        seen: list[list[z3.BoolRef]] = []
        for g in goals:
            row: list[z3.BoolRef] = []
            for t in times:
                row.append(program.define(f'seen_{g}_{t}', z3.Or(
                    program.holds(self.task.goals[g], t), row[-1] if row else z3.BoolVal(False, program.ctx))))
            seen.append(row)
        # before[i, j]: goal i is first achieved strictly before goal j.
        self._before = {(i, j): z3.Bool(f'before_{i}_{j}', program.ctx) for i in goals for j in goals if i != j}
        for (i, j), before in self._before.items():
            program.solver.add(z3.Implies(before, z3.Not(seen[j][0])))
            for t in times:
                program.solver.add(z3.Or(before, z3.Not(seen[i][t]), seen[j][t]))
                if t > 0:
                    program.solver.add(z3.Or(z3.Not(before), z3.Not(seen[j][t]), seen[i][t - 1]))

    def _earlier(self, goal: int) -> list[z3.BoolRef]:
        return [before for (_, j), before in self._before.items() if j == goal]

    def _rank_is(self, goal: int, rank: int) -> z3.BoolRef:
        def meaning():
            if self.scale == 1:
                return z3.BoolVal(rank == 0, self.program.ctx)
            return z3.PbEq([(before, 1) for before in self._earlier(goal)], rank)
        return self.literal((goal, rank), meaning)

    def read(self, model: z3.ModelRef) -> Ranks:
        return tuple(sum(z3.is_true(model.eval(b, model_completion=True)) for b in self._earlier(g))
                     for g in range(self.scale))

    def literals(self, value: Ranks) -> list[z3.BoolRef]:
        return [self._rank_is(goal, rank) for goal, rank in enumerate(value)]

    def similarity(self, values: Sequence[Ranks]) -> Terms:
        shared = Counter((goal, rank) for value in values for goal, rank in enumerate(value))
        return [(self._rank_is(goal, rank), count) for (goal, rank), count in shared.items()]

    def format(self, value: Ranks) -> str:
        """``a < b`` for strictly before, ``a = b`` for at the same time."""
        ordered = sorted(zip(value, self.task.labels))
        return ' < '.join(' = '.join(label for _, label in tied)
                          for _, tied in groupby(ordered, key=lambda pair: pair[0]))
