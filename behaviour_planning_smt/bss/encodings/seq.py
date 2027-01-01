
from copy import copy
from collections import defaultdict

import z3

from unified_planning.model.metrics import Oversubscription
from unified_planning.plans import SequentialPlan
from unified_planning.plans import ActionInstance

from pypmt.encoders.basic import EncoderSequential, EncoderForall

from behaviour_planning_smt.bss.encodings.utilities import flattern_expression
from behaviour_planning_smt.bss.encodings.common    import validate, actions_that_uses_resource, disable_actions_at_t, get_actions_vars, get_all_action_vars

# append some extra functions to the EncoderSequential.
def encode_n(self, **kwargs):
    """!
    This method encodes a formula into a list of assertions.

    It iterates over the formula length, encoding each step into a formula and appending the 'goal' state to the goal_states list.
    If it's the first step, it also appends the 'initial' state to the assertions list.
    It then removes 'goal', 'initial', 'sem', and 'objective' (if present) from the formula.
    Any remaining items in the formula are appended to the assertions list if they are not None.

    After encoding the formula, it adds the execution semantics to the assertions list.
    It does this by mapping each action in up_actions_to_z3 to its corresponding value at time t.
    If it's the last step of the formula, the number of actions is set to 0, otherwise it's set to 1.
    It then creates a PbEq (pseudo-boolean equality) constraint with the actions and the number of actions, and appends it to the assertions list.

    Finally, it encodes the possible goal states into a PbGe (pseudo-boolean greater or equal) constraint and appends it to the assertions list.

    Parameters:
    formula_length (int): The length of the formula to encode.

    Returns:
    list: The list of assertions resulting from the encoding.
    """
    formula_length = kwargs.get('formula_length', None)
    assert formula_length is not None, 'formula_length is required to encode the formula.'
    horizon_planning = kwargs.get('horizon_planning', False)

    self.task_is_oversubscription_planning = self.task.kind.has_oversubscription()

    self.goal_states = []
    self.assertions = []
    self.goal_predicates_vars = defaultdict(dict)

    for t in range(0, formula_length):
        formula = self.encode(t)
        # strip the extra And if available in formula['goal']
        _gstate = flattern_expression(formula['goal'])
        if len(_gstate.children()) > 0: self.goal_states.append(_gstate)
        if t == 0: self.assertions.append(formula['initial'])
        del formula['goal']
        del formula['initial']
        del formula['sem']
        if 'objective' in formula: del formula['objective']
        for k, v in formula.items():
            if v is not None: self.assertions.append(v)
    
    # If the task is oversubscription then we need to extract the goal predicates ourselves.
    if self.task_is_oversubscription_planning:
        oversubscription_metrics = next(filter(lambda metric: isinstance(metric, Oversubscription), self.task.quality_metrics), None)
        assert oversubscription_metrics is not None, 'The task is oversubscription planning but no oversubscription metric is found.'
        self.goal_states.clear()
        for t in range(1, formula_length+1):
            self.goal_states.append(z3.And([self._expr_to_z3(goal_predicate, t) for goal_predicate in oversubscription_metrics.goals.keys()]))

    # define the horizon variable.
    self.horizon_var = z3.Int('horizon', ctx=self.ctx)
    self.assertions.append(self.horizon_var >  z3.IntVal(0, ctx=self.ctx))
    self.assertions.append(self.horizon_var <= z3.IntVal(formula_length, ctx=self.ctx))
    
    # extract goal predicates.
    for goal_predicate in self.goal_states:
        for idx, predicate in enumerate(goal_predicate.children()):
            if not idx in self.goal_predicates_vars: self.goal_predicates_vars[idx] = []
            self.goal_predicates_vars[idx].append(predicate)
    
    # deny any empty steps.
    t_minus_1_actions_vars = self.get_actions_vars(0)
    for t in range(1, len(self)-1):
        t_actions_vars = self.get_actions_vars(t)
        self.assertions.append(z3.Implies(z3.Or(t_actions_vars), z3.PbEq([(a, 1) for a in t_minus_1_actions_vars], 1)))
        t_minus_1_actions_vars = copy(t_actions_vars)

    # add the extection sematics.
    for t in range(0, len(self)-1):
        actions = list(map(lambda x: x[t], self.up_actions_to_z3.values()))
        self.assertions.append(z3.PbLe([(var, 1) for var in actions], 1))

    # disable the actions in the last step of the formula.
    last_step_actions = list(map(lambda x: x[len(self)-1], self.up_actions_to_z3.values()))
    if len(last_step_actions) > 0:
        self.assertions.append(z3.Not(z3.Or(last_step_actions), ctx=self.ctx))

    # encode possible goal states.
    if horizon_planning:
        self.horizon_var = z3.IntVal(len(self)-1, ctx=self.ctx)
    else:
        if self.task_is_oversubscription_planning:
            # No state has to be reached and a plan may go on after a goal, so it
            # ends with its last action. It has at least one.
            steps_with_an_action = [(z3.Or(self.get_actions_vars(t)), 1) for t in range(0, len(self)-1)]
            self.assertions.extend(z3.PbEq(steps_with_an_action, idx) == (self.horizon_var == z3.IntVal(idx, ctx=self.ctx))
                                   for idx in range(1, len(self)))
            return self.assertions

        self.goal_states = list(map(lambda x: z3.And(x.children()), self.goal_states))
        if len(self.goal_states) > 0:
            # encode possible goal states.
            self.assertions.append(z3.Or(self.goal_states))

        # locate the first goal state step.
        for idx, goal_state in enumerate(self.goal_states):
            pre_goal_states = [goal_state] if idx == 0 else [goal_state, z3.Not(z3.Or(self.goal_states[:idx]), ctx=self.ctx)]
            self.assertions.append(z3.And(pre_goal_states) == (self.horizon_var == z3.IntVal(idx+1, ctx=self.ctx)))

    # we need to check this, since in the case of appending plans, 
    # we could get plans that undo goal states to add more actions.
    # force no actions to be taken after the first goal state.
    for t, goal_state in enumerate(self.goal_states):
        after_goal_state_actions = []
        for t2 in range(t+1, len(self)):
            after_goal_state_actions.extend(self.get_actions_vars(t2))
        self.assertions.append(goal_state == z3.Not(z3.Or(after_goal_state_actions), ctx=self.ctx))

    return self.assertions

def extract_plan(self, model, horizon):
    plan = SequentialPlan([])
    selected_actions_vars = []
    if not model: return plan
    ## linearize partial-order plan
    for t in range(0, horizon+1):
        for action in self:
            if z3.is_true(model[self.up_actions_to_z3[action.name][t]]):
                plan.actions.append(ActionInstance(action))
                selected_actions_vars.append(self.up_actions_to_z3[action.name][t])
                break
    if self.task_is_oversubscription_planning:
        # a plan may be the start of a longer one: forbidding it leaves that one
        selected_actions_vars.append(self.horizon_var == z3.IntVal(horizon, ctx=self.ctx))
    setattr(plan, 'task', self.task)
    setattr(plan, 'z3_actions_vars', selected_actions_vars)
    setattr(plan, 'isvalid', None)
    setattr(plan, 'validation_fail_reason', None)
    setattr(plan, 'plan', plan)
    return plan

def encode_execution_semantics(self):
    return [z3.PbLe([(var, 1) for var in list(map(lambda x: x[0], self.up_actions_to_z3.values()))], 1)]


# What extract_plan returns also goes to pyPMT, which validates and measures it.
SequentialPlan.validate = validate
SequentialPlan.__len__  = lambda self: len(self.plan.actions)

EncoderSequential.encode_n                   = encode_n
EncoderSequential.extract_plan               = extract_plan
EncoderSequential.encode_execution_semantics = encode_execution_semantics
EncoderSequential.get_actions_vars           = get_actions_vars
EncoderSequential.get_all_action_vars        = get_all_action_vars
EncoderSequential.disable_actions_at_t       = disable_actions_at_t
EncoderSequential.actions_that_uses_resource = actions_that_uses_resource

# plan_length has pyPMT's planner find the first plan of a numeric task with
# EncoderForall. These make it take one action per step, so that the plan is a
# shortest one and its length can be the reference of the quality bound.
EncoderForall.extract_plan                      = extract_plan
EncoderForall.encode_execution_semantics        = encode_execution_semantics
EncoderForall.task_is_oversubscription_planning = False
