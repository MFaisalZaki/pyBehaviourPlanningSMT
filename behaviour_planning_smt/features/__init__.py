"""Features of a behaviour space and their registry of short keys."""

from __future__ import annotations

from typing import Any

from behaviour_planning_smt.features.base import Feature
from behaviour_planning_smt.features.goal_ordering import GoalOrderingFeature
from behaviour_planning_smt.features.resource_count import ResourceCountFeature

FEATURES: dict[str, type[Feature[Any]]] = {
    GoalOrderingFeature.key: GoalOrderingFeature,
    ResourceCountFeature.key: ResourceCountFeature,
}

__all__ = ['FEATURES', 'Feature', 'GoalOrderingFeature', 'ResourceCountFeature']
