import z3

from collections import defaultdict
from behaviour_planning_smt.bss.features.base import DimensionConstructorSMT, parse_declarations_file

class FunctionsSMT(DimensionConstructorSMT):
    def __init__(self, task, additional_information):
        super().__init__('functions', task, parse_functions_file(additional_information))
            
    def __encode__(self, encoder):
        self.var_domain = defaultdict(dict)
        self.functions_vars = []
        for _, fn in self.addinfo.items():
            varname, minval, maxval, delta = fn['name'], fn['min'], fn['max'], fn['delta']
            if not varname in encoder.up_fluent_to_z3: continue
            # assert varname in encoder.up_fluent_to_z3, f'Function {varname} is not in the encoder.'
            # get the last element of the list
            z3var = encoder.up_fluent_to_z3[varname][-1]
            # one box per step of the range; what lies outside it is in the first or
            # the last box, as in Behaviour Spaces.
            starts = [z3.RealVal(i, ctx=encoder.ctx) for i in range(minval, maxval, delta)]
            function_dimension_var = z3.Int(f'{self.name}-box-{varname}', ctx=encoder.ctx)
            box = z3.IntVal(0, ctx=encoder.ctx)
            for idx, start in enumerate(starts[1:], start=1):
                box = z3.If(z3var >= start, z3.IntVal(idx, ctx=encoder.ctx), box)
            self.formula.append(function_dimension_var == box)

            self.functions_vars.append((varname, function_dimension_var))
            self.var_domain[varname] = set()
        
        # assert len(self.functions_vars) > 0, 'Functions dimension has no functions vars found in the encoder.'

    def expr(self, model):
        ret_value = []
        for name, predicate in self.functions_vars:
            predicate_value = model.evaluate(predicate, model_completion = True)
            ret_value.append(predicate == predicate_value)
            self.var_domain[name].add(predicate_value.as_long())
        return z3.And(ret_value)

def parse_functions_file(declarations):
    return parse_declarations_file(declarations, 'function')
