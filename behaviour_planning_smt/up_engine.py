"""The diversity planners as a Unified Planning engine, the form up-lab runs.

`up-lab <https://github.com/MFaisalZaki/uplab>`_ installs its ``up-lab-worker``
distribution into the planner's environment and asks an engine for a plan set
through its ``PlanSetPlannerMixin``. This module needs that distribution and is
therefore not imported by the package; see ``eval/experiment.yaml`` for its use.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from typing import IO, Any

import unified_planning as up
from unified_planning.engines.results import (
    LogLevel,
    LogMessage,
    PlanGenerationResultStatus,
)
from unified_planning.exceptions import UPUsageError
from unified_planning.plans import Plan
from up_fast_downward.fast_downward_grounder import FastDownwardReachabilityGrounder
from up_lab_worker.mixins import PlanSetGenerationResult, PlanSetPlannerMixin
from up_lab_worker.stage.behaviour_spaces import objects_of_kinds

from behaviour_planning_smt.behaviour_space import BehaviourSpace
from behaviour_planning_smt.diversity_model import FeatureSpec
from behaviour_planning_smt.features import ResourceCountFeature
from behaviour_planning_smt.planners import COMPLETE, EXHAUSTED, PLANNERS, TIMED_OUT
from behaviour_planning_smt.task import UnsupportedTaskError

NAME = 'behaviour-planning-smt'

# The plans found before a timeout are still returned; up-lab keeps them.
_UP_STATUS = {
    COMPLETE: PlanGenerationResultStatus.SOLVED_SATISFICING,
    EXHAUSTED: PlanGenerationResultStatus.SOLVED_SATISFICING,
    TIMED_OUT: PlanGenerationResultStatus.TIMEOUT,
}


class BehaviourPlannerSMT(up.engines.Engine, PlanSetPlannerMixin):
    """One diversity planner with its diversity model.

    :param indicator: ``'B-Coverage'`` or ``'B-MaxSum'``, the planner to run.
    :param features: the diversity model: feature keys or ``[key, config]`` pairs.
        An empty list is the top-k version. A bare ``'ru'`` takes its resources from
        `resources` and is left out on a task that has none, so that one model
        serves domains with and without resources.
    :param resources: what ``ru`` counts: object names, or ``{'kinds': [...]}`` for
        every object of these types or, untyped, unary predicates true initially.
    :param max_horizon: bound of the search for the shortest plan.
    :param validate: check every plan with UP's validator before returning it.

    The cost bound is the request's ``quality_bound`` (1.0 when there is none), as
    a factor of the shortest plan *length*: the planner is unit-cost.
    """

    def __init__(self, indicator: str = 'B-Coverage', features: Sequence[FeatureSpec] = ('go',),
                 resources: Sequence[str] | Mapping[str, Sequence[str]] | None = None,
                 max_horizon: int = 1000, validate: bool = False) -> None:
        up.engines.Engine.__init__(self)
        if indicator not in PLANNERS:
            raise UPUsageError(f'Unknown indicator {indicator!r}; known: {sorted(PLANNERS)}.')
        if isinstance(resources, Mapping) and set(resources) != {'kinds'}:
            raise UPUsageError(f"Resources are object names or {{'kinds': [...]}}, got {dict(resources)}.")
        self.indicator = indicator
        self.features = list(features)
        self.resources = resources or []
        self.max_horizon = max_horizon
        self.validate = validate

    @property
    def name(self) -> str:
        return NAME

    @staticmethod
    def supported_kind() -> up.model.ProblemKind:
        """What the grounder reads, and numeric fluents, which action costs may
        use. A task that needs them otherwise is refused with ``UNSUPPORTED_PROBLEM``."""
        kind = FastDownwardReachabilityGrounder.supported_kind()
        kind.set_fluents_type('INT_FLUENTS')
        kind.set_fluents_type('REAL_FLUENTS')
        kind.set_actions_cost_kind('REAL_NUMBERS_IN_ACTIONS_COST')
        return kind

    @staticmethod
    def supports(problem_kind: up.model.ProblemKind) -> bool:
        return problem_kind <= BehaviourPlannerSMT.supported_kind()

    def feature_specs(self, problem) -> list[FeatureSpec]:
        """The diversity model for `problem`: `features` with a bare ``'ru'`` given
        its resources, or dropped when the task has none."""
        names = (objects_of_kinds(problem, list(self.resources['kinds'])) if isinstance(self.resources, Mapping)
                 else list(self.resources))
        ru = ResourceCountFeature.key
        return [(ru, names) if spec == ru else spec for spec in self.features if spec != ru or names]

    def _get_plan_set(self, problem, k: int | None, quality_bound: float | None, diversity: Any,
                      timeout: float | None, output_stream: IO[str] | None,
                      on_plan: Callable[[Plan], None] | None) -> PlanSetGenerationResult:
        if k is None:
            raise UPUsageError(f'{NAME} needs the number of plans k.')
        if diversity is not None:
            raise UPUsageError(f'{NAME} takes its diversity model from the engine parameters, not from the request.')
        started = time.monotonic()
        try:
            space = BehaviourSpace(problem, self.feature_specs(problem), quality_bound or 1.0, self.validate)
        except UnsupportedTaskError as refusal:
            return PlanSetGenerationResult(
                PlanGenerationResultStatus.UNSUPPORTED_PROBLEM, [], NAME,
                log_messages=[LogMessage(LogLevel.INFO, f'{NAME} cannot encode this task: {refusal}')])
        if timeout is not None:
            timeout -= time.monotonic() - started
        result = PLANNERS[self.indicator](space).plan(
            k, timeout=timeout, max_horizon=self.max_horizon,
            on_plan=None if on_plan is None else lambda p: on_plan(p.plan))
        metrics = {
            'outcome': result.status,
            'features': ','.join(space.model.keys),
            'behaviours': str(len({p.behaviour for p in result})),
        }
        if result.optimal_length is not None:
            metrics['optimal_length'] = str(result.optimal_length)
            metrics['cost_bound'] = str(result.horizon)
        return PlanSetGenerationResult(
            _UP_STATUS.get(result.status, PlanGenerationResultStatus.UNSOLVABLE_INCOMPLETELY),
            [p.plan for p in result], NAME, metrics=metrics,
            log_messages=[LogMessage(LogLevel.INFO, line) for line in result.logs],
            # fewer than k plans: the set is every plan within the cost bound
            complete=True if result.status == EXHAUSTED else None)
