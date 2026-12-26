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
            # create the values boxes.
            boxes = [z3.And(z3var >= z3.RealVal(i, ctx=encoder.ctx), z3var < z3.RealVal(i + delta, ctx=encoder.ctx)) for i in range(minval, maxval-delta, delta)]
            
            boxes.append(z3.And(z3var >= z3.RealVal(maxval-delta, ctx=encoder.ctx), z3var <= z3.RealVal(maxval, ctx=encoder.ctx)))
            function_dimension_var = z3.Int(f'{self.name}-box-{varname}', ctx=encoder.ctx)

            self.formula.extend([box == (function_dimension_var == z3.IntVal(idx, ctx=encoder.ctx)) for idx, box in enumerate(boxes)])
            self.formula.append(function_dimension_var >= z3.IntVal(minval, ctx=encoder.ctx))
            self.formula.append(function_dimension_var <= z3.IntVal(maxval, ctx=encoder.ctx))
            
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

def parse_functions_file(inputfile):
    return parse_declarations_file(inputfile, 'function')
