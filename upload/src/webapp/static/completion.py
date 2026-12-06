"""Editor intelligence (completions, signature help, hover) via Jedi.

Runs IN THE BROWSER: static/assist-worker.js loads Pyodide + Jedi from the
jsDelivr CDN in a Web Worker and executes this file there. Nothing here runs
on the server.

User code runs in a RestrictedPython sandbox with a fixed set of globals
(runner/main.py + runner/exposed.py). Jedi only sees the code as text, so we
put a stub of that namespace in front of it: real Python it can infer
through, never executed. Keep it in sync with the runner.
"""
import json
import re

import jedi

PRELUDE = '''\
import math
import random

def getLEDCount() -> int:
    """Number of LEDs on the tree."""

def setLEDs(new_leds: list[tuple[int, int, int, int]]) -> bool:
    """Set every LED at once.

    new_leds: exactly getLEDCount() tuples of (R, G, B, L).
    R, G, B are 0-255, L (brightness) is 0-100. Out-of-range values are clamped.
    """

def clearLEDs() -> None:
    """Turn every LED off."""

def sleep(seconds: float) -> None:
    """Pause for `seconds` (at most 10)."""

RED = (255, 0, 0, 100)
GREEN = (0, 255, 0, 100)
BLUE = (0, 0, 255, 100)
YELLOW = (255, 255, 0, 100)
CYAN = (0, 255, 255, 100)
MAGENTA = (255, 0, 255, 100)
WHITE = (255, 255, 255, 100)
ORANGE = (255, 165, 0, 100)
PURPLE = (128, 0, 128, 100)
PINK = (255, 192, 203, 100)
OFF = (0, 0, 0, 0)
'''
PRELUDE_LINES = PRELUDE.count('\n')

# Builtins the sandbox actually provides (RestrictedPython safe_builtins plus
# the extras in runner/main.py). Anything else would fail at run time.
ALLOWED_BUILTINS = {
    'abs', 'all', 'any', 'bin', 'bool', 'callable', 'chr', 'complex', 'delattr', 'divmod',
    'enumerate', 'filter', 'float', 'hash', 'hex', 'id', 'int', 'isinstance', 'issubclass',
    'len', 'map', 'max', 'min', 'oct', 'ord', 'pow', 'print', 'range', 'repr', 'reversed',
    'round', 'setattr', 'slice', 'sorted', 'str', 'sum', 'zip', 'True', 'False', 'None',
    'list', 'dict', 'tuple', 'set', 'frozenset',
    'Exception', 'ValueError', 'TypeError', 'IndexError', 'KeyError', 'ZeroDivisionError',
    'ArithmeticError', 'AssertionError', 'AttributeError', 'LookupError', 'NameError',
    'NotImplementedError', 'OverflowError', 'RuntimeError', 'StopIteration',
}
BLOCKED_KEYWORDS = {'import', 'global', 'nonlocal'}

MAX_ITEMS = 150
DOC_ITEMS = 40  # docstrings are the slow part; only for the top of the list

_SELF = re.compile(r'\(self(, |\))')


def _sig(sig):
    # random.randint etc. are bound methods of a hidden Random(): drop `self`.
    return _SELF.sub(lambda m: '(' if m.group(1) == ', ' else '()', sig.to_string(), count=1)


def _script(code):
    return jedi.Script(PRELUDE + code)


def _pos(line, column):
    """Editor position (1-based line, 0-based column) -> position in PRELUDE+code."""
    return line + PRELUDE_LINES, column


def _resolve(name):
    """`random.randint` is `randint = _inst.randint` in the stubs: follow such
    aliases to the function so we can show its real signature and docs.
    Returns (kind, signature-or-description, docstring)."""
    target = name
    if name.type == 'statement':
        inferred = name.infer()
        if inferred and inferred[0].type in ('function', 'class'):
            target = inferred[0]
        elif inferred and inferred[0].type == 'instance':
            return 'statement', f'{name.name}: {inferred[0].name}', ''
    if target.type in ('function', 'class'):
        sigs = target.get_signatures()
        head = _sig(sigs[0]) if sigs else name.description
        return target.type, head, target.docstring(raw=True)
    return name.type, name.description, name.docstring(raw=True)


def _visible(c, typed, attribute):
    if c.name.startswith('_') and not typed.startswith('_'):
        return False
    if c.type == 'keyword':
        return c.name not in BLOCKED_KEYWORDS
    # A bare name from the builtins stub (not `x.<attr>`): only what the
    # sandbox really has. Catches typing re-exports like AbstractSet too.
    if not attribute and c.module_name == 'builtins':
        return c.name in ALLOWED_BUILTINS
    return True


def complete(code, line, column):
    s = _script(code)
    text = code.split('\n')[line - 1][:column]
    word = re.search(r'[A-Za-z0-9_]*$', text).group(0)
    attribute = text[:len(text) - len(word)].rstrip().endswith('.')
    out = []
    for c in s.complete(*_pos(line, column)):
        if not _visible(c, word, attribute):
            continue
        item = {'label': c.name, 'kind': c.type}
        if len(out) < DOC_ITEMS:
            item['kind'], item['detail'], doc = _resolve(c)
            if doc:
                item['doc'] = doc[:1500]
        out.append(item)
        if len(out) >= MAX_ITEMS:
            break
    return out


def signatures(code, line, column):
    out = []
    for sig in _script(code).get_signatures(*_pos(line, column)):
        params = [p.to_string() for p in sig.params]
        if params and params[0] == 'self':
            params = params[1:]
        out.append({'label': _sig(sig), 'doc': sig.docstring(raw=True)[:1500],
                    'params': params, 'index': sig.index})
    return out


def hover(code, line, column):
    for name in _script(code).help(*_pos(line, column)):
        if name.type == 'keyword':
            continue
        _, head, doc = _resolve(name)
        return {'signature': head, 'doc': doc[:3000]}
    return None


KINDS = {'complete': complete, 'signatures': signatures, 'hover': hover}


def handle(request_json):
    """Entry point for the worker: JSON in, JSON out, never raises (Jedi has
    the odd internal crash on unusual code; that just means no suggestions)."""
    try:
        req = json.loads(request_json)
        return json.dumps(KINDS[req['kind']](req['code'], req['line'], req['column']))
    except Exception:
        return 'null'
