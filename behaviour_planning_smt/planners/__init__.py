"""The diversity planners and their registry by indicator name."""

from __future__ import annotations

from behaviour_planning_smt.planners.b_coverage import BCoveragePlanner
from behaviour_planning_smt.planners.b_maxsum import BMaxSumPlanner
from behaviour_planning_smt.planners.base import (
    COMPLETE,
    EXHAUSTED,
    TIMED_OUT,
    UNSOLVABLE,
    DiversePlanner,
    DiversePlanningResult,
)

PLANNERS: dict[str, type[DiversePlanner]] = {
    BCoveragePlanner.indicator: BCoveragePlanner,
    BMaxSumPlanner.indicator: BMaxSumPlanner,
}

__all__ = ['COMPLETE', 'EXHAUSTED', 'PLANNERS', 'TIMED_OUT', 'UNSOLVABLE',
           'BCoveragePlanner', 'BMaxSumPlanner', 'DiversePlanner', 'DiversePlanningResult']
