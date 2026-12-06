import sys
from .color import Color
from RestrictedPython import compile_restricted
from RestrictedPython.Guards import safe_builtins, safer_getattr, guarded_iter_unpack_sequence, guarded_unpack_sequence
from RestrictedPython.Eval import default_guarded_getiter
import math
import random
from .exposed import get_exposed_functions

def _inplacevar_(op, var, expr):
    ops = {"+=": lambda: var + expr, "-=": lambda: var - expr, "*=": lambda: var * expr,
           "/=": lambda: var / expr, "%=": lambda: var % expr, "**=": lambda: var ** expr,
           "<<": lambda: var << expr, ">>=": lambda: var >> expr, "|=": lambda: var | expr,
           "^=": lambda: var ^ expr, "&=": lambda: var & expr, "//=": lambda: var // expr}
    return ops.get(op, lambda: var)()

def _write_(obj):
    return obj

class DisabledPrint:
    """print() is not available to user code: the tree is the output."""
    def __init__(self, _getattr_=None):
        pass

    def _call_print(self, *args, **kwargs):
        raise RuntimeError("print() is disabled on the tree - show it with the LEDs instead")

    def __call__(self):
        return ""


def execute_code(code):
    """Run user code; returns (output, ok)."""
    byte_code = compile_restricted(code, "<user_code>", "exec")
    allowed_builtins = {**safe_builtins, "enumerate": enumerate, "zip": zip, "map": map,
                        "filter": filter, "sorted": sorted, "reversed": reversed, "sum": sum,
                        "min": min, "max": max, "abs": abs, "round": round, "pow": pow,
                        "divmod": divmod, "all": all, "any": any, "isinstance": isinstance,
                        "chr": chr, "ord": ord, "hex": hex, "oct": oct, "bin": bin,
                        "range": range,
                        # Plain container types. Safe to hand out: the sandbox
                        # still blocks every _attr (no __class__/__subclasses__
                        # escapes), imports, open/eval/exec and getattr.
                        "list": list, "dict": dict, "tuple": tuple, "set": set,
                        "frozenset": frozenset}
    restricted_globals = {
        "__builtins__": allowed_builtins,
        "_getitem_": lambda obj, index: obj[index],
        "_inplacevar_": _inplacevar_,
        "_print_": DisabledPrint,
        "_write_": _write_,
        "_getattr_": safer_getattr,
        "_getiter_": default_guarded_getiter,
        "_iter_unpack_sequence_": guarded_iter_unpack_sequence,
        "_unpack_sequence_": guarded_unpack_sequence,
        "__name__": "restricted_module",
        "__metaclass__": type,
        "RED": Color.RED, "GREEN": Color.GREEN, "BLUE": Color.BLUE,
        "YELLOW": Color.YELLOW, "CYAN": Color.CYAN, "MAGENTA": Color.MAGENTA,
        "WHITE": Color.WHITE, "ORANGE": Color.ORANGE, "PURPLE": Color.PURPLE,
        "PINK": Color.PINK, "OFF": Color.OFF,
        "math": math, "random": random
    }
    restricted_globals.update(get_exposed_functions())
    
    try:
        exec(byte_code, restricted_globals)
        return "Your program ran without errors.", True
    except Exception as e:
        import traceback
        return f"Error: {e}\n\nFull traceback:\n{traceback.format_exc()}", False
    
def __debug_cli():
    with open(sys.argv[1], "r") as f:
        print(execute_code(f.read())[0])

if __name__ == "__main__":
    __debug_cli()