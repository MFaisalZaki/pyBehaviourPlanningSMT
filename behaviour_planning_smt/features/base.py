"""The feature abstraction of a behaviour space.

A *feature* is a dimension, an extracting function that reads a plan's value and
a dissimilarity measure on the dimension. All three are stated as constraints,
so that the solver plans over behaviours itself. Scoring a finished plan set is
Behaviour Spaces' job, not this package's.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Hashable, Sequence
from typing import Any, Generic, TypeVar

import z3

from behaviour_planning_smt.task import EncodedTask, Program

V = TypeVar('V', bound=Hashable)

# Weighted literals: the sum of the weights of those that are true.
Terms = list[tuple[z3.BoolRef, int]]


class Feature(ABC, Generic[V]):
    """One dimension of a behaviour space; `V` is the type of its values.

    A registered feature is built as ``cls(task, config)``, `config` being what
    the user passed with the key. :meth:`encode` binds it to a program; the
    methods below it speak of the plan that program is solved for.
    """

    key: str = ''

    def __init__(self, task: EncodedTask, config: Any = None) -> None:
        self.task = task

    @property
    @abstractmethod
    def scale(self) -> int:
        """The denominator of the dissimilarity: ``dissimilarity * scale`` is an
        integer from 0 to `scale`."""

    def encode(self, program: Program) -> None:
        """State the extracting function in `program`, at its present length."""
        self.program = program
        self._literals: dict[Hashable, z3.BoolRef] = {}

    def literal(self, name: Hashable, meaning) -> z3.BoolRef:
        """The Boolean defined by the constraint ``meaning()``, stated when first asked for."""
        if name not in self._literals:
            self._literals[name] = self.program.define(f'{self.key}_{name}', meaning())
        return self._literals[name]

    @abstractmethod
    def read(self, model: z3.ModelRef) -> V:
        """The value of the model's plan."""

    @abstractmethod
    def literals(self, value: V) -> list[z3.BoolRef]:
        """Literals that are all true exactly when the plan has this value."""

    @abstractmethod
    def similarity(self, values: Sequence[V]) -> Terms:
        """Terms whose sum is ``scale - scale * dissimilarity`` between the plan's
        value and each of `values`, added up. Only the values in question need
        literals this way."""

    def format(self, value: V) -> str:
        """A readable rendering of a value."""
        return str(value)

    def __repr__(self) -> str:
        return f'{type(self).__name__}({self.key!r})'
