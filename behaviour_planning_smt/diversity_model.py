"""Diversity models, behaviours and behaviour plans."""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from math import prod
from typing import Any, Union

import z3
from unified_planning.plans import SequentialPlan

from behaviour_planning_smt.features import FEATURES, Feature
from behaviour_planning_smt.features.base import Terms
from behaviour_planning_smt.task import EncodedTask, Program

# A feature object, a bare key (`'go'`), or a key with its config (`('ru', 'resources.txt')`).
FeatureSpec = Union[Feature[Any], str, Sequence[Any]]


@dataclass(frozen=True)
class Behaviour:
    """A cell of the behaviour space: one value per feature, in model order."""

    keys: tuple[str, ...]
    values: tuple[Hashable, ...]

    def __getitem__(self, key: str) -> Hashable:
        return self.values[self.keys.index(key)]

    def as_dict(self) -> dict[str, Hashable]:
        return dict(zip(self.keys, self.values))

    def __str__(self) -> str:
        return '<' + ', '.join(f'{k}={v}' for k, v in self.as_dict().items()) + '>'


@dataclass
class BehaviourPlan:
    """A plan, the behaviour it exhibits, and the action variables it came from."""

    plan: SequentialPlan
    behaviour: Behaviour
    variables: tuple[z3.BoolRef, ...] = field(repr=False, compare=False)

    @property
    def cost(self) -> int:
        """Unit cost: the number of actions."""
        return len(self.variables)

    def __str__(self) -> str:
        return f'{self.behaviour} cost={self.cost} {self.plan}'


class DiversityModel:
    """A list of features. Its dissimilarity is the mean of theirs.

    Without features it is the *top-k version*: every plan has the one empty
    behaviour, so the planners return a shortest plan and then further distinct
    plans within the cost bound.
    """

    def __init__(self, features: Sequence[Feature[Any]] = ()) -> None:
        self.features = tuple(features)
        self.keys = tuple(feature.key for feature in self.features)
        if len(set(self.keys)) != len(self.keys):
            raise ValueError(f'Duplicate feature keys in {list(self.keys)}.')
        self._denominator = prod(feature.scale for feature in self.features)

    @classmethod
    def from_specs(cls, task: EncodedTask, specs: Sequence[FeatureSpec]) -> DiversityModel:
        features: list[Feature[Any]] = []
        for spec in specs:
            if isinstance(spec, Feature):
                features.append(spec)
                continue
            key, config = (spec, None) if isinstance(spec, str) else (*spec, None)[:2]
            if key not in FEATURES:
                raise ValueError(f'Unknown feature {key!r}; known: {sorted(FEATURES)}. The dimensions cb, uv and '
                                 'fn are those of ForbiddenBehaviorSMTPlanner.')
            features.append(FEATURES[key](task, config))
        return cls(features)

    def encode(self, program: Program) -> None:
        for feature in self.features:
            feature.encode(program)

    def behaviour(self, model: z3.ModelRef) -> Behaviour:
        """The behaviour of a model's plan."""
        return Behaviour(self.keys, tuple(feature.read(model) for feature in self.features))

    def literals(self, behaviour: Behaviour) -> list[z3.BoolRef]:
        """Literals that are all true exactly when the plan has this behaviour."""
        return [literal for feature, value in zip(self.features, behaviour.values)
                for literal in feature.literals(value)]

    def similarity(self, chosen: Sequence[Behaviour]) -> Terms:
        """The model's similarity to the behaviours `chosen`, as weighted
        literals. The features are averaged over a common denominator; see :meth:`gain`."""
        return [(literal, weight * self._denominator // feature.scale)
                for i, feature in enumerate(self.features)
                for literal, weight in feature.similarity([b.values[i] for b in chosen])]

    def gain(self, chosen: int, similarity: int) -> Fraction:
        """The sum of the dissimilarities to `chosen` behaviours, from the sum of
        the :meth:`similarity` terms: what the plan adds to B-MaxSum."""
        if not self.features:
            return Fraction(0)
        return chosen - Fraction(similarity, self._denominator * len(self.features))

    def describe(self, behaviour: Behaviour) -> str:
        """A readable rendering of a behaviour, feature by feature."""
        return '<' + ', '.join(f'{feature.key}={feature.format(value)}'
                               for feature, value in zip(self.features, behaviour.values)) + '>'
