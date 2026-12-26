"""Behaviour planning with an SMT solver: diverse planning over a behaviour space.

Features map every plan to a behaviour, and the planners return plans whose
behaviours are distinct (B-Coverage) or far apart (B-MaxSum), within a cost bound,
straight out of z3. ``behaviour_planning_smt.fbi.planner`` has the planner for
numeric and oversubscription tasks.
"""

from behaviour_planning_smt.behaviour_space import BehaviourSpace
from behaviour_planning_smt.diversity_model import (
    Behaviour,
    BehaviourPlan,
    DiversityModel,
)
from behaviour_planning_smt.features import (
    FEATURES,
    Feature,
    GoalOrderingFeature,
    ResourceCountFeature,
)
from behaviour_planning_smt.planners import (
    COMPLETE,
    EXHAUSTED,
    PLANNERS,
    TIMED_OUT,
    UNSOLVABLE,
    BCoveragePlanner,
    BMaxSumPlanner,
    DiversePlanner,
    DiversePlanningResult,
)
from behaviour_planning_smt.task import UnsupportedTaskError

__all__ = [
    'BehaviourSpace', 'Behaviour', 'BehaviourPlan', 'DiversityModel',
    'Feature', 'GoalOrderingFeature', 'ResourceCountFeature', 'FEATURES',
    'DiversePlanner', 'BCoveragePlanner', 'BMaxSumPlanner', 'DiversePlanningResult', 'PLANNERS',
    'COMPLETE', 'EXHAUSTED', 'TIMED_OUT', 'UNSOLVABLE', 'UnsupportedTaskError',
]
