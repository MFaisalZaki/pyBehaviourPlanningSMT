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
from unified_planning.engines.compilers import Grounder
from unified_planning.exceptions import UPUsageError
from unified_planning.plans import Plan
from up_fast_downward.fast_downward_grounder import FastDownwardReachabilityGrounder
from up_lab_worker.mixins import PlanSetGenerationResult, PlanSetPlannerMixin
from up_lab_worker.stage.behaviour_spaces import functions_of_fluents, objects_of_kinds

from behaviour_planning_smt.behaviour_space import BehaviourSpace
from behaviour_planning_smt.bss.behaviour_space import plan_length
from behaviour_planning_smt.diversity_model import FeatureSpec
from behaviour_planning_smt.fbi.planner import ForbiddenBehaviorSMTPlanner
from behaviour_planning_smt.features import ResourceCountFeature
from behaviour_planning_smt.planners import COMPLETE, EXHAUSTED, PLANNERS, TIMED_OUT
from behaviour_planning_smt.task import UnsupportedTaskError

NAME = 'behaviour-planning-smt'
FORBIDDING_NAME = 'forbidden-behaviour-smt'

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


class ForbiddenBehaviourPlannerSMT(up.engines.Engine, PlanSetPlannerMixin):
    """``ForbiddenBehaviorSMTPlanner``, for numeric and oversubscription tasks.

    :param features: the diversity model, of ``'go'``, ``'uv'`` and ``'fn'``. The
        plan length (``cb``) is always part of it. ``uv`` needs an oversubscription
        task; ``fn`` is left out on a task without `functions`.
    :param functions: what ``fn`` reads: ``{'fluents': {'energy': [min, max, step]}}``
        for that numeric fluent of every object.

    The quality bound is a factor of the length of the first plan found: on an
    oversubscription task a shortest plan for all goals, which the bound may be
    below, and on a numeric one the plan of pyPMT's planner.
    """

    def __init__(self, features: Sequence[str] = ('go',),
                 functions: Mapping[str, Mapping[str, Sequence[int]]] | None = None) -> None:
        up.engines.Engine.__init__(self)
        if unknown := set(features) - {'go', 'uv', 'fn'}:
            raise UPUsageError(f"Unknown features {sorted(unknown)}; known: ['fn', 'go', 'uv'].")
        if functions is not None and set(functions) != {'fluents'}:
            raise UPUsageError(f"Functions are {{'fluents': {{...}}}}, got {dict(functions)}.")
        self.features = list(features)
        self.functions = functions

    @property
    def name(self) -> str:
        return FORBIDDING_NAME

    @staticmethod
    def supported_kind() -> up.model.ProblemKind:
        """What the grounder reads, without time. Costs are accepted and not used."""
        kind = Grounder.supported_kind()
        for time_kind in ('CONTINUOUS_TIME', 'DISCRETE_TIME'):
            kind.unset_time(time_kind)
        return kind

    @staticmethod
    def supports(problem_kind: up.model.ProblemKind) -> bool:
        return problem_kind <= ForbiddenBehaviourPlannerSMT.supported_kind()

    def dimensions(self, problem, quality_bound: float) -> list[list[Any]]:
        """The diversity model for `problem`, as ``ForbiddenBehaviorSMTPlanner`` takes it."""
        dims: list[list[Any]] = [['cb', {'quality-bound': quality_bound}]]
        for key in self.features:
            if key != 'fn':
                dims.append([key, {}])
            elif declared := functions_of_fluents(problem, (self.functions or {}).get('fluents', {})):
                dims.append(['fn', declared])
        return dims

    def _get_plan_set(self, problem, k: int | None, quality_bound: float | None, diversity: Any,
                      timeout: float | None, output_stream: IO[str] | None,
                      on_plan: Callable[[Plan], None] | None) -> PlanSetGenerationResult:
        if k is None:
            raise UPUsageError(f'{FORBIDDING_NAME} needs the number of plans k.')
        if diversity is not None:
            raise UPUsageError(f'{FORBIDDING_NAME} takes its diversity model from the engine parameters, '
                               'not from the request.')
        started = time.monotonic()
        dims = self.dimensions(problem, quality_bound or 1.0)
        length = plan_length(problem)
        metrics = {'features': ','.join(key for key, _ in dims)}
        if length is None:
            return PlanSetGenerationResult(
                PlanGenerationResultStatus.UNSOLVABLE_INCOMPLETELY, [], FORBIDDING_NAME, metrics=metrics,
                log_messages=[LogMessage(LogLevel.INFO, 'no first plan, so no plan length to bound')])
        metrics |= {'reference_length': str(length), 'cost_bound': str(int(length * (quality_bound or 1.0)))}
        if metrics['cost_bound'] == '0':
            return PlanSetGenerationResult(
                PlanGenerationResultStatus.UNSOLVABLE_INCOMPLETELY, [], FORBIDDING_NAME,
                metrics=metrics | {'outcome': EXHAUSTED},
                log_messages=[LogMessage(LogLevel.INFO, 'the quality bound leaves no room for an action')])
        planner = ForbiddenBehaviorSMTPlanner(problem, dims, horizon_length=length)
        if timeout is not None:
            timeout -= time.monotonic() - started
        plans: list[Plan] = []

        def found(plan: Plan) -> None:
            plans.append(plan)
            if on_plan is not None:
                on_plan(plan)

        planner.plan(k, timeout=timeout, on_plan=found)
        metrics |= {'outcome': planner.status, 'behaviours': str(len({p.behaviour_str for p in plans}))}
        if planner.status == TIMED_OUT:
            status = PlanGenerationResultStatus.TIMEOUT
        else:
            status = (PlanGenerationResultStatus.SOLVED_SATISFICING if plans
                      else PlanGenerationResultStatus.UNSOLVABLE_INCOMPLETELY)
        return PlanSetGenerationResult(
            status, plans, FORBIDDING_NAME, metrics=metrics)
