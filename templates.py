"""Explanation sentence templates and small helper functions.

This module is the "vocabulary" of the project. The explainer (see
``explainer.py``) walks the syntax tree and, for every node it
understands, picks a sentence template from this file and fills in the
blanks with real names and values taken from the code being analysed.

Keeping the sentences here, separate from the tree-walking logic, has
two benefits:

* The wording can be changed (or translated) without touching the logic.
* ``explainer.py`` stays short and focuses on *what* to explain, while
  this file focuses on *how* it is phrased.

The module contains:

* ``T``              - a dictionary of sentence templates.
* ``AUG_TEMPLATES``  - sentence templates for augmented assignments
                       such as ``x += 1``.
* ``src()``          - turns a syntax tree node back into short source
                       code text.
* ``value_kind()``   - names the kind of value being assigned.
* ``range_count()``  - works out how many times a ``range()`` loop runs.
* ``params_text()``  - lists the parameter names of a function.
"""
# This import makes type annotations lazy strings, so newer annotation
# syntax such as ``list[str]`` also works on older Python versions.
from __future__ import annotations

# ``ast`` is Python's built-in module for parsing source code into a
# tree. Here we only need it for ``isinstance`` checks and ``unparse``.
import ast

# ``Optional[X]`` means "either an X or None".
from typing import Optional

# Longest piece of source code (in characters) that we show inside an
# explanation. Longer expressions are cut off and end with "...".
MAX_SRC_LEN = 60

# ---------------------------------------------------------------------
# Sentence templates
# ---------------------------------------------------------------------
# Each value is a format string. Names inside curly braces, such as
# ``{name}``, are filled in later with ``str.format(...)``.
# Backticks (`) are used to mark pieces of source code in the output.
T = {
    # --- assignments --------------------------------------------------
    # A variable is created for the first time in the current scope.
    "assign_new": "Variable `{name}` is defined with the value "
                  "`{value}`{kind}.",
    # A variable that already exists receives a new value.
    "assign_update": "Variable `{name}` is updated to the value "
                     "`{value}`.",
    # Tuple unpacking or chained assignment: ``a, b = 1, 2``.
    "assign_multi": "Values are assigned to {names} at the same time: "
                    "`{value}`.",
    # Assignment to something that is not a plain name, e.g. ``a[0] = 1``
    # or ``obj.attr = 1``.
    "assign_target": "`{value}` is assigned to the target `{target}`.",
    # Annotated assignment: ``x: int = 5``.
    "annassign": "Variable `{name}` is declared with the type "
                 "`{annotation}`{value}.",
    # Augmented assignment: the real wording comes from AUG_TEMPLATES.
    "augassign": "{operation}.",

    # --- expression statements ---------------------------------------
    "docstring": "Docstring (documentation text): `{text}`",
    "print_empty": "An empty line is printed to the screen.",
    "print": "Prints to the screen: `{args}`",
    "call": "Function `{name}` is called{args}.",
    "method_call": "Method `{method}` of `{obj}` is called{args}.",
    "expr": "Expression is evaluated: `{expr}`",

    # --- conditions ---------------------------------------------------
    "if": "Checks the condition `{cond}`; if it is true, the block "
          "below runs.",
    "elif": "If the previous conditions were false, checks a new "
            "condition (elif): `{cond}`",
    "else": "If none of the conditions were true (else), this block "
            "runs.",

    # --- loops --------------------------------------------------------
    "for_range": "Starts a for loop where `{target}` takes the values "
                 "of `{iter}`; the loop runs {times}.",
    "for_range_zero": "Starts a for loop where `{target}` takes the "
                      "values of `{iter}`, but the range is empty, so "
                      "the loop never runs.",
    "for": "Starts a for loop: each element of `{iter}` is assigned to "
           "`{target}` in turn.",
    "while": "Starts a while loop that repeats as long as `{cond}` is "
             "true.",
    "while_true": "Starts an infinite while loop (it never ends unless "
                  "a break is reached).",
    "loop_else": "If the loop finishes without hitting a break (else), "
                 "this block runs.",
    "break": "The loop is stopped immediately (break).",
    "continue": "Skips the rest of this iteration and moves on to the "
                "next one (continue).",
    "pass": "Does nothing (pass).",

    # --- functions and classes ---------------------------------------
    "func": "Defines the {kind} `{name}`{params}{decorators}{returns}.",
    "return": "The {kind} returns `{value}`.",
    "return_none": "The {kind} ends without returning a value.",
    "class": "Defines the class `{name}`{bases}.",

    # --- everything else ---------------------------------------------
    "import": "Imports the module `{module}`.",
    "from_import": "Imports `{names}` from the module `{module}`.",
    "try": "Starts an error-handling block (try): the code below is "
           "attempted, and if an error occurs, control moves to the "
           "matching except block.",
    "except": "If `{type}` is raised (except){name}, this block runs.",
    "except_all": "If any error is raised (except){name}, this block "
                  "runs.",
    "try_else": "If no error occurred (else), this block runs.",
    "finally": "Whether or not an error occurred (finally), this block "
               "runs.",
    "with": "Opens `{expr}` as a context manager (with); it is closed "
            "automatically when the block ends.",
    "raise": "Raises an error: `{error}`",
    "raise_bare": "Re-raises the error that was just caught (raise).",
    "assert": "Checks that `{cond}` is true; if not, an AssertionError "
              "is raised.",
    "delete": "Deletes `{target}` (del).",
    "global": "Declares `{names}` as global variable(s) (global).",
    "nonlocal": "Declares `{names}` as variable(s) of the enclosing "
                "function (nonlocal).",
    # Fallback used for statements the explainer does not know yet.
    "unsupported": "No explanation template exists for this construct "
                   "({type}): `{code}` (its inner structure is not "
                   "explained).",
}

# Templates for augmented assignments such as ``x += 1``.
# The key is the class name of the operator node found in the tree
# (``ast.Add`` -> "Add"). ``{t}`` is the target, ``{v}`` the value.
AUG_TEMPLATES = {
    "Add": "`{v}` is added to `{t}`",
    "Sub": "`{v}` is subtracted from `{t}`",
    "Mult": "`{t}` is multiplied by `{v}`",
    "Div": "`{t}` is divided by `{v}`",
    "FloorDiv": "`{t}` is divided by `{v}` and rounded down",
    "Mod": "`{t}` is replaced by the remainder of dividing it by `{v}`",
    "Pow": "`{t}` is raised to the power of `{v}`",
    "BitAnd": "`{t}` is combined with `{v}` using bitwise AND",
    "BitOr": "`{t}` is combined with `{v}` using bitwise OR",
    "BitXor": "`{t}` is combined with `{v}` using bitwise XOR",
    "LShift": "`{t}` is shifted left by `{v}` bits",
    "RShift": "`{t}` is shifted right by `{v}` bits",
    "MatMult": "`{t}` is matrix-multiplied by `{v}`",
}


# ---------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------
def src(node: ast.AST) -> str:
    """Convert a syntax tree node back into short, one-line source code.

    Args:
        node: Any node from the syntax tree (an expression, a target,
            a statement, ...).

    Returns:
        The node written as Python source on a single line. Text longer
        than ``MAX_SRC_LEN`` characters is shortened and ends in "...".
    """
    try:
        # ``ast.unparse`` (Python 3.9+) rebuilds source text from a node.
        text = ast.unparse(node)
    except Exception:  # pragma: no cover - extremely rare
        # If a node cannot be unparsed, show a neutral placeholder
        # instead of crashing the whole explanation.
        text = "<expression>"
    # ``split()`` with no arguments breaks on any whitespace (including
    # newlines); joining with one space squeezes the text onto one line.
    text = " ".join(text.split())
    # Cut long text so a single explanation line stays readable.
    if len(text) > MAX_SRC_LEN:
        text = text[:MAX_SRC_LEN - 3] + "..."
    return text


def value_kind(node: ast.AST) -> Optional[str]:
    """Name the kind of value an expression produces.

    Args:
        node: The expression on the right-hand side of an assignment.

    Returns:
        A short English phrase such as "integer" or "list", or ``None``
        when the kind cannot be told from the syntax alone.
    """
    # A negative number such as ``-5`` is a unary minus applied to the
    # constant ``5``. Look through the sign and describe the number.
    if isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.USub, ast.UAdd)):
        return value_kind(node.operand)

    # Literal values written directly in the code.
    if isinstance(node, ast.Constant):
        value = node.value
        # ``bool`` must be tested before ``int`` because in Python
        # True and False are also integers.
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, int):
            return "integer"
        if isinstance(value, float):
            return "float"
        if isinstance(value, str):
            return "string"
        if value is None:
            return "None value"
        return "constant"

    # Other expression kinds, mapped from node class to a description.
    kinds = {
        ast.List: "list",
        ast.Tuple: "tuple",
        ast.Dict: "dictionary",
        ast.Set: "set",
        ast.ListComp: "list comprehension",
        ast.DictComp: "dictionary comprehension",
        ast.SetComp: "set comprehension",
        ast.GeneratorExp: "generator expression",
        ast.Call: "result of a function call",
        ast.BinOp: "computed value",
        ast.Compare: "comparison result",
        ast.BoolOp: "boolean expression result",
        ast.Lambda: "lambda (anonymous function)",
        ast.JoinedStr: "f-string",
        ast.Name: "value of another variable",
    }
    for node_type, label in kinds.items():
        if isinstance(node, node_type):
            return label
    return None


def range_count(iterable: ast.AST) -> Optional[int]:
    """Work out how many times ``for ... in range(...)`` repeats.

    This only works when every argument of ``range`` is a plain integer
    written in the code, for example ``range(5)`` or ``range(1, 10, 2)``.

    Args:
        iterable: The expression after ``in`` in a for loop.

    Returns:
        The number of repetitions, or ``None`` if it cannot be known
        without actually running the program.
    """
    # Must be a call of a plain name ``range`` with 1 to 3 positional
    # arguments and no keyword arguments.
    if not (isinstance(iterable, ast.Call)
            and isinstance(iterable.func, ast.Name)
            and iterable.func.id == "range"
            and not iterable.keywords
            and 1 <= len(iterable.args) <= 3):
        return None
    try:
        # ``literal_eval`` safely evaluates literals only (numbers,
        # strings, ...). It refuses names and function calls.
        values = [ast.literal_eval(arg) for arg in iterable.args]
        # Reject non-integers (and booleans, which are ints in Python).
        if not all(isinstance(v, int) and not isinstance(v, bool)
                   for v in values):
            return None
        # Build a real range object and ask it for its length.
        return len(range(*values))
    except (ValueError, TypeError, SyntaxError):
        # Raised, for example, by ``range(1, 5, 0)`` (step of zero) or
        # when an argument is not a literal.
        return None


def params_text(args: ast.arguments) -> list[str]:
    """List the parameter names of a function in order.

    Args:
        args: The ``arguments`` node of a function definition.

    Returns:
        Parameter names. ``*args`` and ``**kwargs`` keep their stars so
        the reader can tell them apart from ordinary parameters.
    """
    # Positional-only parameters (before "/") and ordinary parameters.
    names = [a.arg for a in args.posonlyargs + args.args]
    # ``*args`` collects extra positional arguments.
    if args.vararg:
        names.append("*" + args.vararg.arg)
    # Keyword-only parameters (after ``*`` or ``*args``).
    names += [a.arg for a in args.kwonlyargs]
    # ``**kwargs`` collects extra keyword arguments.
    if args.kwarg:
        names.append("**" + args.kwarg.arg)
    return names
