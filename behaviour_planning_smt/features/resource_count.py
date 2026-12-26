"""Resource count: how many of a set of named objects a plan uses."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import z3
from behaviour_spaces.dimensions.declarations import parse_declarations

from behaviour_planning_smt.features.base import Feature, Terms
from behaviour_planning_smt.task import Program


class ResourceCountFeature(Feature[int]):
    """The number of listed objects (the *resources*) among the arguments of the
    plan's actions.

    ``config`` is a path to a file of ``(:resource NAME MIN MAX STEP)`` lines, of
    which only the name is read, or a sequence of object names. The dissimilarity
    is the difference in counts over ``n - 1`` for ``n`` resources, at most 1.
    """

    key = 'ru'

    def __init__(self, task, config: str | Sequence[str] | None = None) -> None:
        super().__init__(task, config)
        if isinstance(config, str):
            self.resources = list(parse_declarations([Path(config).read_text()], 'resource'))
        else:
            self.resources = list(config or ())
        if not self.resources:
            raise ValueError('The resource-count feature needs at least one resource.')
        if len(set(self.resources)) != len(self.resources):
            raise ValueError(f'Duplicate resources in {self.resources}.')
        unknown = set(self.resources) - {o.name for o in task.problem.all_objects}
        if unknown:
            raise ValueError(f'Not objects of the task: {sorted(unknown)}.')

    @property
    def scale(self) -> int:
        return max(1, len(self.resources) - 1)

    def encode(self, program: Program) -> None:
        super().encode(program)
        self._used = [program.define(f'used_{i}', program.uses(name)) for i, name in enumerate(self.resources)]

    def _count_is(self, count: int) -> z3.BoolRef:
        return self.literal(count, lambda: z3.PbEq([(used, 1) for used in self._used], count))

    def read(self, model: z3.ModelRef) -> int:
        return sum(z3.is_true(model.eval(used, model_completion=True)) for used in self._used)

    def literals(self, value: int) -> list[z3.BoolRef]:
        return [self._count_is(value)]

    def similarity(self, values: Sequence[int]) -> Terms:
        weights = {count: sum(max(0, self.scale - abs(count - value)) for value in values)
                   for count in range(len(self.resources) + 1)}
        return [(self._count_is(count), weight) for count, weight in weights.items() if weight]
