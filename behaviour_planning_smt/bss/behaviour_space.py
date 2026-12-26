import z3
import re
import time 
import up_symk
import up_pypmt
import unified_planning.engines.results as UPResults

from unified_planning.plans import ActionInstance
from unified_planning.plans.sequential_plan import SequentialPlan
from unified_planning.model.metrics import Oversubscription
from unified_planning.engines.compilers.grounder import GrounderHelper
from unified_planning.shortcuts import OneshotPlanner, Compiler, CompilationKind

from pypmt.compilers.delete_then_set_remover import DeleteThenSetRemover
from pypmt.apis import initialize_fluents

from itertools import chain
from behaviour_planning_smt.bss.encodings.seq import EncoderSequential, EncoderForall
from behaviour_planning_smt.bss.encodings.r2e import EncoderRelaxed2Exists
from behaviour_planning_smt.bss.encodings.qfuf import EncoderSequentialQFUF

from behaviour_planning_smt.bss.features.goal_predicate_ordering import GoalPredicatesOrderingSMT
from behaviour_planning_smt.bss.features.cost_bound_makespan_optimal import MakespanOptimalCostSMT
from behaviour_planning_smt.bss.features.resources import ResourceCountSMT
from behaviour_planning_smt.bss.features.utility_value import UtilityValueSMT
from behaviour_planning_smt.bss.features.functions import FunctionsSMT

encoder_map = {
    'seq':    EncoderSequential,
    'forall': EncoderForall,
    'r2e':    EncoderRelaxed2Exists,
    'qfuf':   EncoderSequentialQFUF
}

features_map = {
    'go': GoalPredicatesOrderingSMT,
    'cb': MakespanOptimalCostSMT,
    'ru': ResourceCountSMT,
    'uv': UtilityValueSMT,
    'fn': FunctionsSMT
}

# Unified Planning 1.3.0 raises a ValueError on an action with two static
# preconditions that rule out the same object. One condition at a time does not.
_purge_items_list = GrounderHelper._purge_items_list

def _purge_by_one_condition_at_a_time(self, items_list, params, conds):
    for cond in conds:
        items_list = _purge_items_list(self, items_list, params, [cond])
    return items_list

GrounderHelper._purge_items_list = _purge_by_one_condition_at_a_time

def all_goals_plan_length(task):
    """!
    The length of a shortest plan that reaches every goal of an oversubscription
    task, or None if there is none. That plan has the most utility there is, so it
    is what oversubscription[symk] looks for first, after it has listed every
    subset of the goals.
    """
    metric = next(m for m in task.quality_metrics if isinstance(m, Oversubscription))
    if any(utility < 0 for utility in metric.goals.values()): return None
    hard = task.clone()
    hard.clear_quality_metrics()
    for goal in metric.goals: hard.add_goal(goal)
    with OneshotPlanner(name='symk-opt', params={"symk_search_time_limit": "900s"}) as planner:
        result = planner.solve(hard)
    return len(result.plan.actions) if result.status in UPResults.POSITIVE_OUTCOMES else None

def _without_delete_then_set(task):
    compiler = DeleteThenSetRemover()
    compiler.skip_checks = True
    return compiler.compile(task)

def plan_length(root_task, usepypmt=None):
    """!
    The length of a first plan for the task, or None if none is found.
    """
    task = _without_delete_then_set(root_task).problem
    # This is required by pypmt to deal with numeric planning.
    initialize_fluents(task)
    # This should solve the planning task using up.
    # if the planning task is oversubscription planning, then we need to remove the oversubscription metric.
    # to make sure that the planner solves get the formula len.
    is_numeric_checker  = [task.kind.has_fluents_in_numeric_assignments()]
    is_numeric_checker += [task.kind.has_numeric_fluents()]
    is_numeric_checker += [task.kind.has_numbers()]
    is_numeric_checker += [task.kind.has_simple_numeric_planning()]

    is_oversubscription = task.kind.has_oversubscription() or task.kind.has_oversubscription_kind()

    plannername   = None
    plannerparams = {}
    if any(is_numeric_checker) or is_oversubscription or usepypmt:
        plannername    = 'oversubscription[symk]' if is_oversubscription else 'SMTPlanner'
        if is_oversubscription:
            plannerparams |= {"symk_search_time_limit": "900s"}
        else:
            compilation_list  = []
            compilation_list += [["up_quantifiers_remover", CompilationKind.QUANTIFIERS_REMOVING]]
            compilation_list += [["up_disjunctive_conditions_remover", CompilationKind.DISJUNCTIVE_CONDITIONS_REMOVING]]
            compilation_list += [["up_grounder", CompilationKind.GROUNDING]]
            plannerparams |= {
                "encoder": "EncoderForall", 
                "ub": 1000,
                "search-strategy": "SMTSearch", 
                "configuration": "forall", 
                "run-validation": False,
                "compilationlist": list(map(lambda e: (e[0], str(e[1]).replace('CompilationKind.', '')), compilation_list))
            }
    else: 
        plannername    = 'symk'
        plannerparams |= {"symk_search_time_limit": "900s"}

    if is_oversubscription:
        length = all_goals_plan_length(task)
        if length is not None: return length

    seedplan = None
    with OneshotPlanner(name=plannername, params=plannerparams) as planner:
        result   = planner.solve(task)
        seedplan = result.plan if result.status in UPResults.POSITIVE_OUTCOMES else None
    return None if seedplan is None else len(seedplan.actions)

class BehaviourSpaceSMT:
    def __init__(self, t, f, **args):

        # apply a set-del compiler to the task.
        self.root_task = t
        self.root_task_compiled = _without_delete_then_set(self.root_task)
        task = self.root_task_compiled.problem

        # This is required by pypmt to deal with numeric planning.
        initialize_fluents(task)

        self.encoder        = None
        self.compiled_task  = None
        self.task           = task
        self.optimal_plan_length = (plan_length(self.root_task, args.get('use_pypmt')) or 0) if args.get('horizon_length') is None else args.get('horizon_length')
        self.quality_bound  = next(filter(lambda e: e[0] == 'cb', f), ['cb', {'quality-bound': 1.0}])[1]['quality-bound']
        self.formula        = self.__encode_formula__(int(self.optimal_plan_length * self.quality_bound), args.get('horizon_planning_mode', False)) 
        self.features       = {feat_name: features_map[feat_name](self.compiled_task.problem, addinfo) for feat_name, addinfo in self.__update_addinfo__(f[:])}
        self.solver         = self.__create_smt_solver__(self.formula)

        self.log      = []
        self.sat_time = []

    def __encode_formula__(self, n, horizon_planning_mode):
        is_numeric_checker  = [self.task.kind.has_fluents_in_numeric_assignments()]
        is_numeric_checker += [self.task.kind.has_numeric_fluents()]
        is_numeric_checker += [self.task.kind.has_numbers()]
        is_numeric_checker += [self.task.kind.has_simple_numeric_planning()]

        is_oversubscription = self.task.kind.has_oversubscription() or self.task.kind.has_oversubscription_kind()

        compilation_list  = []
        compilation_list += [["up_quantifiers_remover", CompilationKind.QUANTIFIERS_REMOVING]]
        compilation_list += [["up_disjunctive_conditions_remover", CompilationKind.DISJUNCTIVE_CONDITIONS_REMOVING]]
        compilation_list += [["up_grounder", CompilationKind.GROUNDING]] if any(is_numeric_checker) or is_oversubscription  else [["fast-downward-reachability-grounder", CompilationKind.GROUNDING]]

        with Compiler(names=list(map(lambda e: e[0], compilation_list)), compilation_kinds=list(map(lambda e: e[1], compilation_list))) as compiler:
            self.compiled_task = compiler.compile(self.task)

        self.encoder = encoder_map['seq'](self.compiled_task.problem)
        # The names of the objects each grounded action was instantiated with.
        self.encoder.action_objects = {
            action.name: {str(arg) for arg in self.compiled_task.map_back_action_instance(ActionInstance(action)).actual_parameters}
            for action in self.compiled_task.problem.actions
        }

        args = {
            'formula_length': n, 
            'disable_after_goal_state_actions': False,
            'horizon_planning': horizon_planning_mode,
            'skip_actions' : False
        }

        formula = self.encoder.encode_n(**args)
        setattr(self.compiled_task.problem, 'encoder', self.encoder)
        return formula
    
    def __update_addinfo__(self, features):
        ret_features = []
        for idx, (feat_name, addinfo) in enumerate(features):
            match feat_name:
                case 'cb':
                    is_oversubscription = self.compiled_task.problem.kind.has_oversubscription() or self.compiled_task.problem.kind.has_oversubscription_kind()
                    ret_features.append((feat_name, addinfo | {'optimal-plan-length': self.optimal_plan_length, 'is-oversubscription': is_oversubscription}))
                case _:
                    ret_features.append((feat_name, addinfo))
        return ret_features
    
    def __create_smt_solver__(self, formula):
        solver = z3.Solver(ctx=self.encoder.ctx)
        # Append the encodings for the planning task.
        solver.add(formula)
        # Append the behaviour space dimensions.
        solver.add(list(chain.from_iterable(f.formula for f in self.features.values())))
        return solver
    
    def check(self, assumption=[], timeout=None, memorylimit=None):
        if timeout is not None: self.solver.set('timeout', timeout)
        if memorylimit is not None and not isinstance(self.solver, z3.Optimize): self.solver.set('max_memory', memorylimit)
        start_time = time.time()
        is_formula_satisfiable = None
        try:
            self.last_answer = self.solver.check(assumption)
            is_formula_satisfiable = self.last_answer == z3.sat
        except Exception as e:
            is_formula_satisfiable = False
            self.last_answer = z3.unknown
            self.log.append(f'An error occured while checking the satisfiability of the formula: {e}')
        finally:
            end_time = time.time()
            time_taken = round(end_time - start_time, 2)
            # self.sat_time.append(f'{is_formula_satisfiable}, {time_taken}, {self.compute_behaviour_count()}')
            # assert is_formula_satisfiable is not None, 'The satisfiability of the formula is not determined.'
            if not is_formula_satisfiable: return None
            model = self.solver.model()
            # extract the plan
            plan = self.encoder.extract_plan(model, model.evaluate(self.encoder.horizon_var, model_completion = True).as_long())
            # infer behaviour 
            behaviour_vars = {name : dim.expr(model) for name, dim in self.features.items()}
            _intermediate_plan_lift = plan.replace_action_instances(self.compiled_task.map_back_action_instance)
            lifted_plan = _intermediate_plan_lift.replace_action_instances(self.root_task_compiled.map_back_action_instance)
            setattr(lifted_plan, 'behaviour_expr', z3.And(list(filter(lambda e: e is not  None, behaviour_vars.values()))) if len(behaviour_vars) > 0 else None)
            setattr(lifted_plan, 'behaviour_attr', behaviour_vars if len(behaviour_vars) > 0 else None)
            setattr(lifted_plan, 'behaviour_str', re.sub(r' {2,}', '  ', str(lifted_plan.behaviour_expr)).replace('\n', ''))
            setattr(lifted_plan, 'z3_actions_vars', plan.z3_actions_vars)
            return lifted_plan if len(lifted_plan.actions) > 0 else None

    def reset(self):
        self.solver = self.__create_smt_solver__()
        self.log.append('The solver has been reset.')
        
