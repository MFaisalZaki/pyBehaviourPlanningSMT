"""The behaviour space: a planning task joined with a diversity model."""

from __future__ import annotations

from collections.abc import Sequence

import z3

from behaviour_planning_smt.diversity_model import (
    BehaviourPlan,
    DiversityModel,
    FeatureSpec,
)
from behaviour_planning_smt.task import EncodedTask, Program


class BehaviourSpace:
    """A planning task, a diversity model and a cost bound.

    `features` are feature objects or specs; see :meth:`DiversityModel.from_specs`.
    `quality_bound` is the cost bound as a factor of the shortest plan's length:
    plans of up to ``floor(shortest * quality_bound)`` actions are admitted. With
    `validate` every plan is checked with Unified Planning's validator.
    """

    def __init__(self, problem, features: Sequence[FeatureSpec] = (), quality_bound: float = 1.0,
                 validate: bool = False) -> None:
        if quality_bound < 1.0:
            raise ValueError(f'The quality bound must be at least 1.0, got {quality_bound}.')
        self.task = EncodedTask(problem)
        self.model = DiversityModel.from_specs(self.task, features)
        self.quality_bound = quality_bound
        self.validate = validate

    def horizon_bound(self, shortest: int) -> int:
        return int(shortest * self.quality_bound)

    def read(self, program: Program, model: z3.ModelRef) -> BehaviourPlan:
        """A model as a plan with its behaviour. The behaviour is also on the
        Unified Planning plan, as ``behaviour_attr`` and, readable, ``behaviour_str``."""
        plan, variables = program.read(model)
        if self.validate:
            valid, reason = self.task.validate(plan)
            if not valid:
                raise RuntimeError(f'The encoding produced an invalid plan: {reason}')
        behaviour = self.model.behaviour(model)
        plan.behaviour_attr = behaviour
        plan.behaviour_str = self.model.describe(behaviour)
        return BehaviourPlan(plan, behaviour, variables)
