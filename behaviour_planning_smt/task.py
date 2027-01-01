"""The planning task as the diversity planners see it: grounded to
propositions, and encoded step by step into one incremental z3 solver.

Compilation is Unified Planning's and Fast Downward's, the transition and frame
axioms are pyPMT's. This module joins them and adds what behaviour planning
needs: plans that stop at the goal and occupy a prefix of the steps, so that one
formula holds the plans of every length up to its own.
"""

from __future__ import annotations

import time
from collections.abc import Iterator

import z3
from pypmt.encoders.basic import EncoderSequential
from unified_planning.engines import SequentialPlanValidator
from unified_planning.engines.compilers import Grounder
from unified_planning.engines.results import CompilerResult
from unified_planning.model import Effect, FNode, InstantaneousAction, Problem
from unified_planning.model.metrics import Oversubscription
from unified_planning.model.walkers import FreeVarsExtractor
from unified_planning.plans import ActionInstance, SequentialPlan
from unified_planning.shortcuts import CompilationKind, Compiler
from up_fast_downward.fast_downward_grounder import FastDownwardReachabilityGrounder

# Outcomes of one solve.
SAT, UNSAT, TIMEOUT = 'sat', 'unsat', 'timeout'


class UnsupportedTaskError(NotImplementedError):
    """The task is not classical planning."""


class Deadline:
    """A wall-clock budget shared by every solve of one planning call."""

    def __init__(self, timeout: float | None) -> None:
        self.at = None if timeout is None else time.monotonic() + timeout

    def remaining(self) -> float | None:
        """Seconds left, or None for no deadline."""
        return None if self.at is None else self.at - time.monotonic()

    def passed(self) -> bool:
        return self.at is not None and time.monotonic() >= self.at


def _atoms(expression: FNode) -> set[FNode]:
    return FreeVarsExtractor().get(expression)


def _conjuncts(expression: FNode) -> Iterator[FNode]:
    if expression.is_and():
        for argument in expression.args:
            yield from _conjuncts(argument)
    elif not expression.is_true():
        yield expression


def _is_literal(expression: FNode) -> bool:
    return expression.is_fluent_exp() or (expression.is_not() and expression.arg(0).is_fluent_exp())


def _add_wins(action: InstantaneousAction) -> InstantaneousAction:
    """`action` with its deletes restricted to what it does not also add, as PDDL
    has it. Stated on the lifted action, ``not (x = y)`` for ``move(x, y)``, because
    Unified Planning's grounder drops an instance whose effects conflict."""
    em = action.environment.expression_manager
    adds = [effect for effect in action.effects if effect.value.is_true()]
    result = action.clone()
    result.clear_effects()
    for effect in action.effects:
        condition = effect.condition
        if not effect.value.is_true():
            for add in adds:
                if add.fluent.fluent() == effect.fluent.fluent():
                    same = [em.Equals(a, b) for a, b in zip(add.fluent.args, effect.fluent.args) if a != b]
                    condition = em.And(condition, em.Not(em.And(add.condition, *same)))
            condition = condition.simplify()
        if not condition.is_false():
            result._add_effect_instance(Effect(effect.fluent, effect.value, condition, effect.kind, effect.forall))
    return result


def _ground_reachable(problem: Problem) -> CompilerResult:
    """`problem` grounded to the actions Fast Downward finds reachable.

    Fast Downward splits an action at a disjunction in its precondition, and its
    grounder then instantiates it twice. A task with disjunctions is split by Unified
    Planning first, only to see which instances are reachable, and those are
    instantiated once each, disjunctions and all."""
    grounder = FastDownwardReachabilityGrounder()
    if not problem.kind.has_disjunctive_conditions():
        return grounder.compile(problem, CompilationKind.GROUNDING)
    with Compiler(problem_kind=problem.kind,
                  compilation_kind=CompilationKind.DISJUNCTIVE_CONDITIONS_REMOVING) as compiler:
        split = compiler.compile(problem, CompilationKind.DISJUNCTIVE_CONDITIONS_REMOVING)
    reachable = grounder.compile(split.problem, CompilationKind.GROUNDING)
    instances: dict[InstantaneousAction, dict[tuple[FNode, ...], None]] = {a: {} for a in problem.actions}
    for action in reachable.problem.actions:
        instance = split.map_back_action_instance(reachable.map_back_action_instance(ActionInstance(action)))
        instances[instance.action][instance.actual_parameters] = None
    return Grounder({a: list(parameters) for a, parameters in instances.items()}).compile(
        problem, CompilationKind.GROUNDING)


def _classical(problem: Problem) -> Problem:
    """`problem` without its metrics and the numeric fluents only those read:
    the planners are unit-cost."""
    if any(isinstance(metric, Oversubscription) for metric in problem.quality_metrics):
        raise UnsupportedTaskError('the task has soft goals (oversubscription)')
    result = Problem(problem.name, problem.environment)
    defaults = problem.fluents_defaults
    for fluent in problem.fluents:
        if fluent.type.is_bool_type():
            result.add_fluent(fluent, default_initial_value=defaults.get(fluent, False))
    result.add_objects(problem.all_objects)
    result.add_actions(problem.actions)
    for goal in problem.goals:
        result.add_goal(goal)
    for atom, value in problem.explicit_initial_values.items():
        if atom.fluent().type.is_bool_type():
            result.set_initial_value(atom, value)
    if problem.trajectory_constraints or problem.timed_goals or problem.timed_effects:
        raise UnsupportedTaskError('the task has trajectory constraints or timed goals or effects')
    if not all(isinstance(action, InstantaneousAction) for action in problem.actions):
        raise UnsupportedTaskError('the task has durative actions')
    used = set().union(*(_atoms(goal) for goal in problem.goals))
    for action in problem.actions:
        for expression in action.preconditions + [e for f in action.effects for e in (f.fluent, f.value, f.condition)]:
            used |= _atoms(expression)
    numeric = sorted({atom.fluent().name for atom in used if not atom.fluent().type.is_bool_type()})
    if numeric:
        raise UnsupportedTaskError(f"the task's actions or goals use numeric or object fluents: {', '.join(numeric)}")
    unsupported = result.kind.features - FastDownwardReachabilityGrounder.supported_kind().features
    if unsupported:
        raise UnsupportedTaskError(f"the task has {', '.join(sorted(unsupported))}")
    return result


class EncodedTask:
    """A Unified Planning problem, grounded to propositions.

    `goals` are the ground literals of the goal's conjunction, sorted and without
    duplicates, and `labels` their names; a disjunction in the goal is planned
    for but is no goal atom. `steps` says of every ground action which action of
    the original problem it is, with its objects.
    """

    def __init__(self, problem: Problem) -> None:
        self.problem = problem
        ground = self._ground(problem)
        self._make_propositional(ground)

    def _ground(self, problem: Problem) -> Problem:
        with Compiler(name='up_quantifiers_remover') as compiler:
            compiler.skip_checks = True
            result = compiler.compile(_classical(problem), CompilationKind.QUANTIFIERS_REMOVING)
        lifted = result.problem.clone()
        # Neither the goal nor an impossible action matters to what is reachable,
        # and Fast Downward's PDDL has no way to write "false".
        lifted.clear_goals()
        lifted.clear_actions()
        lifted.add_actions([_add_wins(action) for action in result.problem.actions
                            if not any(p.simplify().is_false() for p in action.preconditions)])
        grounded = _ground_reachable(lifted)
        self.steps: list[ActionInstance] = []
        for action in grounded.problem.actions:
            instance = grounded.map_back_action_instance(ActionInstance(action))
            self.steps.append(ActionInstance(problem.action(instance.action.name), instance.actual_parameters))
        for goal in result.problem.goals:
            grounded.problem.add_goal(goal)
        return grounded.problem

    def _make_propositional(self, ground: Problem) -> None:
        """`self.compiled`: one fluent without parameters per ground atom that an
        action or the goal mentions, so that the encoding holds nothing else and
        no two atoms can share a name."""
        em = ground.environment.expression_manager
        conjuncts = [c for goal in ground.goals for c in _conjuncts(goal.simplify())]
        atoms = set().union(*map(_atoms, conjuncts))
        for action in ground.actions:
            for precondition in action.preconditions:
                atoms |= _atoms(precondition)
            for effect in action.effects:
                atoms |= {effect.fluent} | _atoms(effect.condition)
        compiled = Problem('propositional', ground.environment)
        names: dict[FNode, FNode] = {}
        for i, atom in enumerate(sorted(atoms, key=str)):
            names[atom] = em.FluentExp(compiled.add_fluent(f'p{i}', default_initial_value=False))
            compiled.set_initial_value(names[atom], ground.initial_value(atom))

        def rename(expression: FNode) -> FNode:
            return expression.substitute({atom: names[atom] for atom in _atoms(expression)})

        # pyPMT cannot encode a task without actions; this one is never applicable.
        never = compiled.add_fluent('never', default_initial_value=False)
        idle = InstantaneousAction('a_never', _env=ground.environment)
        idle.add_precondition(never)
        idle.add_effect(never, True)
        # Straight into the list: add_action compares each name with all others,
        # which takes minutes on tens of thousands of actions.
        actions = compiled.actions
        for i, action in enumerate(ground.actions):
            copy = InstantaneousAction(f'a{i}', _env=ground.environment)
            for precondition in action.preconditions:
                copy.add_precondition(rename(precondition))
            for effect in action.effects:
                copy.add_effect(names[effect.fluent], effect.value, rename(effect.condition))
            actions.append(copy)
        actions.append(idle)
        for conjunct in conjuncts:
            compiled.add_goal(em.FluentExp(never) if conjunct.is_false() else rename(conjunct))
        self.compiled = compiled
        self.labels: list[str] = []
        self.goals: list[FNode] = []
        for literal in sorted({c for c in conjuncts if _is_literal(c)}, key=str):
            self.labels.append(str(literal))
            self.goals.append(rename(literal))

    def validate(self, plan: SequentialPlan) -> tuple[bool, str | None]:
        """Check a plan against the original problem with Unified Planning's validator."""
        result = SequentialPlanValidator().validate(self.problem, plan)
        return bool(result), None if result else str(result.reason or result.log_messages)


class Program:
    """The task in one incremental solver, encoded up to `length` steps.

    Its models are the plans of at most `length` actions: at most one action per
    step, no gap before an action, and none once the goal holds, so the actions
    of a model are the plan and nothing else. :meth:`reached` and :meth:`at_most`
    are assumptions for :meth:`solve`; what the solver learns under one length
    stays for the next.
    """

    def __init__(self, task: EncodedTask) -> None:
        self.task = task
        self.length = 0
        self._encoder = EncoderSequential(task.compiled)
        self.ctx: z3.Context = self._encoder.ctx
        # Everything stated here is Boolean or pseudo-Boolean, which z3's
        # finite-domain solver takes natively.
        self.solver = z3.SolverFor('QF_FD', ctx=self.ctx)
        self._names = [action.name for action in task.compiled.actions]
        self._acted: list[z3.BoolRef] = []
        self._chosen: list[z3.ArithRef] = []
        self._reached: list[z3.BoolRef] = []
        self._step()   # pyPMT's first step also makes the variables of the initial state

    def _step(self) -> None:
        """Encode one more step."""
        t = len(self._acted)
        axioms = self._encoder.encode(t)
        if t == 0:
            self.solver.add(axioms['initial'])
            self._reached.append(self._goal(0))
        actions = self.actions_at(t)
        acted = z3.Bool(f'acted_{t}', self.ctx)
        self.solver.add(axioms['actions'], axioms['frame'], z3.AtMost(*actions, 1), acted == z3.Or(actions),
                        z3.Implies(acted, z3.Not(self._reached[t])))
        if t > 0:
            self.solver.add(z3.Implies(acted, self._acted[t - 1]))
        self._acted.append(acted)
        self._chosen.append(z3.Sum([z3.If(a, i, 0) for i, a in enumerate(actions, 1)]))
        self._reached.append(self._goal(t + 1))

    def _goal(self, t: int) -> z3.BoolRef:
        holds = [self.holds(goal, t) for goal in self.task.compiled.goals]
        return self.define(f'reached_{t}', z3.And(z3.BoolVal(True, self.ctx), *holds))

    def extend(self) -> None:
        """Admit plans of one more action."""
        self.length += 1
        if self.length > len(self._acted):
            self._step()

    # -- the vocabulary of the constraints --------------------------------------

    def define(self, name: str, meaning: z3.BoolRef) -> z3.BoolRef:
        """A new Boolean that is true exactly when `meaning` is."""
        literal = z3.Bool(name, self.ctx)
        self.solver.add(literal == meaning)
        return literal

    def holds(self, literal, t: int) -> z3.BoolRef:
        """Whether a literal of the compiled task holds after `t` actions."""
        return self._encoder._expr_to_z3(literal, t)

    def actions_at(self, t: int) -> list[z3.BoolRef]:
        """The action variables of step `t`, in the order of the task's `steps`."""
        return [self._encoder.get_action_var(name, t) for name in self._names]

    def uses(self, name: str) -> z3.BoolRef:
        """Whether the plan has an action with the object `name` as an argument."""
        users = [i for i, step in enumerate(self.task.steps)
                 if any(p.is_object_exp() and p.object().name == name for p in step.actual_parameters)]
        steps = [self.actions_at(t) for t in range(self.length)]
        return z3.Or(z3.BoolVal(False, self.ctx), *(actions[i] for actions in steps for i in users))

    def reached(self, t: int) -> z3.BoolRef:
        """The goal holds after `t` steps: the plan has at most `t` actions."""
        return self._reached[t]

    def at_most(self, cost: int) -> z3.BoolRef:
        """The plan has at most `cost` actions."""
        if cost >= len(self._acted):
            return z3.BoolVal(True, self.ctx)
        return z3.Not(self._acted[cost])

    # -- solving -----------------------------------------------------------------

    def solve(self, deadline: Deadline, *assumptions: z3.BoolRef) -> tuple[str, z3.ModelRef | None]:
        """``(SAT, model)``, ``(UNSAT, None)`` or ``(TIMEOUT, None)``."""
        left = deadline.remaining()
        if left is not None:
            if left <= 0:
                return TIMEOUT, None
            self.solver.set('timeout', max(1, int(left * 1000)))
        # The finite-domain solver takes literals only, not the constant true.
        result = self.solver.check(*(a for a in assumptions if not z3.is_true(a)))
        if result == z3.sat:
            return SAT, self.solver.model()
        if result == z3.unsat:
            return UNSAT, None
        if left is None:
            raise RuntimeError(f'z3 gave up: {self.solver.reason_unknown()}')
        return TIMEOUT, None

    def read(self, model: z3.ModelRef) -> tuple[SequentialPlan, tuple[z3.BoolRef, ...]]:
        """The model's plan, on the original problem, and its action variables."""
        steps, variables = [], []
        for t in range(self.length):
            index = model.eval(self._chosen[t], model_completion=True).as_long()
            if index == 0:
                break
            steps.append(self.task.steps[index - 1])
            variables.append(self.actions_at(t)[index - 1])
        plan = [ActionInstance(step.action, step.actual_parameters) for step in steps]
        return SequentialPlan(plan, self.task.problem.environment), tuple(variables)
