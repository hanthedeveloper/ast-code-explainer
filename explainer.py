"""Core of the project: explains Python code line by line in English.

How it works, in short
----------------------
1. ``ast.parse`` turns the source code text into a *syntax tree* (AST).
   Every statement becomes a node, for example ``x = 5`` becomes an
   ``Assign`` node and ``for ...`` becomes a ``For`` node.
2. ``CodeExplainer`` is a *visitor*: it walks over that tree. For every
   node type ``Foo`` it looks for a method called ``visit_Foo``.
3. Each ``visit_Foo`` method builds a sentence (using the templates in
   ``templates.py``) and stores it as an ``Explanation``.
4. After the walk, the explanations are printed with indentation that
   mirrors the nesting of the original code, followed by a summary.

Typical use::

    from explainer import explain

    result = explain("x = 5")
    print(result.format())
"""
# Lazy annotations: lets us write modern type hints on older Pythons.
from __future__ import annotations

# The standard library module that parses Python code into a tree.
import ast

# ``Counter`` is a dictionary that counts things and returns 0 for keys
# it has never seen (so ``stats["loops"]`` is safe even before any loop).
from collections import Counter

# ``dataclass`` writes the boring ``__init__`` for simple data holders.
from dataclasses import dataclass

# Type hints only; they do not change how the program runs.
from typing import Any, Dict, List, Optional, Sequence, Set

# Sentence templates and helper functions from the sibling module.
from templates import (AUG_TEMPLATES, T, params_text, range_count, src,
                       value_kind)

# The statistics shown in the summary line, in display order.
# These are also the keys of the ``stats`` counter.
SUMMARY_KEYS = ["variables", "loops", "conditions", "functions",
                "classes", "imports", "function calls", "try blocks"]

# Singular wording for each statistic, so the summary can say
# "1 loop" but "3 loops".
SINGULAR = {
    "variables": "variable",
    "loops": "loop",
    "conditions": "condition",
    "functions": "function",
    "classes": "class",
    "imports": "import",
    "function calls": "function call",
    "try blocks": "try block",
}


@dataclass
class Explanation:
    """One line of explanation produced for one piece of code.

    Attributes:
        lineno: Line number in the original code. It is ``None`` for
            parts that have no line of their own in the syntax tree,
            such as the ``else`` or ``finally`` keyword.
        depth: Nesting level (0 = top level). Used for indentation.
        text: The English sentence describing the code.
    """

    lineno: Optional[int]
    depth: int
    text: str


class CodeExplainer(ast.NodeVisitor):
    """Walks a syntax tree and collects an explanation for each statement.

    ``ast.NodeVisitor`` is a ready-made helper class. Calling
    ``visitor.visit(node)`` runs the method named ``visit_<NodeType>``.
    We define those methods below, one per kind of statement.

    Attributes:
        entries: The explanations collected so far, in source order.
        stats: Counters used for the summary line.
        depth: Current nesting level while walking the tree.
    """

    def __init__(self) -> None:
        """Create an explainer with empty results."""
        # Explanations are appended here as the tree is walked.
        self.entries: List[Explanation] = []
        # Counts of variables, loops, conditions, ...
        self.stats: Counter[str] = Counter()
        # How deeply nested the statement being visited currently is.
        self.depth = 0
        # A *scope* is a region with its own variables: the whole file,
        # each function body and each class body. ``_scopes`` is a stack
        # with one set of known variable names per open scope. It lets us
        # say "defined" the first time a name appears in a scope and
        # "updated" afterwards.
        self._scopes: List[Set[str]] = [set()]
        # Parallel stack naming the kind of each open scope:
        # "module", "class", "function" or "method".
        self._kinds: List[str] = ["module"]

    # -----------------------------------------------------------------
    # Small internal helpers
    # -----------------------------------------------------------------
    def _add(self, lineno: Optional[int], text: str) -> None:
        """Store one explanation at the current nesting depth.

        Args:
            lineno: Source line number, or ``None`` if there is none.
            text: The sentence to store.
        """
        self.entries.append(Explanation(lineno, self.depth, text))

    def _block(self, stmts: Sequence[ast.stmt], indent: bool = True) -> None:
        """Visit every statement of a block (the body of an if, for, ...).

        Args:
            stmts: The statements that make up the block.
            indent: When true, nesting depth is increased while the block
                is visited, so its explanations are shown indented.
        """
        if indent:
            self.depth += 1
        for stmt in stmts:
            # ``visit`` dispatches to the matching ``visit_<Type>``.
            self.visit(stmt)
        if indent:
            self.depth -= 1

    def _define(self, name: str) -> bool:
        """Remember that ``name`` exists in the current scope.

        Args:
            name: The variable name.

        Returns:
            ``True`` if the name was new (first definition in this scope),
            ``False`` if it already existed (so this is an update).
        """
        scope = self._scopes[-1]  # the innermost (current) scope
        if name in scope:
            return False
        scope.add(name)
        self.stats["variables"] += 1
        return True

    def _define_targets(self, target: ast.AST) -> None:
        """Register every variable name found inside an assignment target.

        Needed for targets like ``for a, b in pairs`` where one target
        contains several names.

        Args:
            target: The target node (a name, tuple of names, ...).
        """
        for node in ast.walk(target):
            if isinstance(node, ast.Name):
                self._define(node.id)

    def visit(self, node: ast.AST) -> Any:
        """Dispatch to ``visit_<NodeType>`` or fall back gracefully.

        This overrides the version in ``ast.NodeVisitor`` so we can add
        a fallback: statements without a ``visit_`` method are reported
        as "unsupported" instead of being silently skipped.

        Args:
            node: The node to visit.

        Returns:
            Whatever the specific visit method returns (usually None).
        """
        # Build the method name, e.g. "visit_For", and look it up.
        method = getattr(self, "visit_" + type(node).__name__, None)
        if method is not None:
            return method(node)
        # No specific method. For a *statement* we report the gap so the
        # user knows something was skipped.
        if isinstance(node, ast.stmt):
            self.stats["unsupported"] += 1
            self._add(node.lineno, T["unsupported"].format(
                type=type(node).__name__, code=src(node)))
            return None
        # For anything else (expressions, ...) use the default behaviour:
        # just visit the child nodes without reporting.
        return self.generic_visit(node)

    # -----------------------------------------------------------------
    # The module (the whole file)
    # -----------------------------------------------------------------
    def visit_Module(self, node: ast.Module) -> None:
        """Visit the top-level statements of the file (no extra indent)."""
        self._block(node.body, indent=False)

    # -----------------------------------------------------------------
    # Assignments
    # -----------------------------------------------------------------
    def visit_Assign(self, node: ast.Assign) -> None:
        """Explain ``x = value`` (also ``a, b = ...`` and ``a = b = 1``)."""
        value = src(node.value)
        kind = value_kind(node.value)
        # Text such as " (integer)" appended to "defined" sentences.
        kind_text = f" ({kind})" if kind else ""
        targets = node.targets  # a list, because of ``a = b = 1``

        if len(targets) == 1 and isinstance(targets[0], ast.Name):
            # The common case: a single plain variable name.
            name = targets[0].id
            if self._define(name):
                text = T["assign_new"].format(
                    name=name, value=value, kind=kind_text)
            else:
                text = T["assign_update"].format(name=name, value=value)
        else:
            # Collect every plain name that appears in the targets.
            names = [n.id for t in targets for n in ast.walk(t)
                     if isinstance(n, ast.Name)]
            # "simple" means all targets are names or tuples/lists of
            # names (as opposed to things like ``a[0]`` or ``obj.x``).
            simple = all(isinstance(t, (ast.Name, ast.Tuple, ast.List))
                         for t in targets)
            if names and simple:
                for n in names:
                    self._define(n)
                joined = ", ".join(f"`{n}`" for n in names)
                text = T["assign_multi"].format(names=joined, value=value)
            else:
                target = ", ".join(src(t) for t in targets)
                text = T["assign_target"].format(
                    target=target, value=value)
        self._add(node.lineno, text)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        """Explain an annotated assignment such as ``x: int = 5``."""
        if isinstance(node.target, ast.Name):
            self._define(node.target.id)
        # The value is optional: ``x: int`` alone declares without value.
        value = f", with the value `{src(node.value)}`" if node.value else ""
        self._add(node.lineno, T["annassign"].format(
            name=src(node.target), annotation=src(node.annotation),
            value=value))

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        """Explain augmented assignments such as ``x += 1``."""
        # ``type(node.op).__name__`` is e.g. "Add" for ``+=``.
        template = AUG_TEMPLATES.get(type(node.op).__name__,
                                     "`{t}` is updated using `{v}`")
        operation = template.format(t=src(node.target), v=src(node.value))
        self._add(node.lineno, T["augassign"].format(operation=operation))

    # -----------------------------------------------------------------
    # Expression statements (a bare expression on its own line)
    # -----------------------------------------------------------------
    def visit_Expr(self, node: ast.Expr) -> None:
        """Explain a line that is just an expression, e.g. ``print(x)``."""
        value = node.value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            # A bare string on its own line is a docstring (or a comment-
            # like string). Show only the first 50 characters.
            self._add(node.lineno, T["docstring"].format(
                text=src(value)[:50]))
        elif isinstance(value, ast.Call):
            self._describe_call(node.lineno, value)
        else:
            self._add(node.lineno, T["expr"].format(expr=src(value)))

    def _describe_call(self, lineno: int, call: ast.Call) -> None:
        """Explain a function or method call used as a statement.

        Args:
            lineno: Line number of the call.
            call: The ``Call`` node to describe.
        """
        # Positional arguments first ...
        parts = [src(a) for a in call.args]
        # ... then keyword arguments. ``k.arg`` is None for ``**kwargs``.
        parts += [src(k.value) if k.arg is None
                  else f"{k.arg}={src(k.value)}" for k in call.keywords]
        arg_text = ", ".join(parts)
        func = call.func

        if isinstance(func, ast.Name) and func.id == "print":
            # ``print`` gets its own friendlier sentence.
            if arg_text:
                self._add(lineno, T["print"].format(args=arg_text))
            else:
                self._add(lineno, T["print_empty"])
        elif isinstance(func, ast.Attribute):
            # A method call such as ``items.append(3)``:
            # ``func.value`` is the object, ``func.attr`` the method.
            args = f" with arguments `{arg_text}`" if arg_text else ""
            self._add(lineno, T["method_call"].format(
                obj=src(func.value), method=func.attr, args=args))
        else:
            # A plain function call such as ``greet("Ada")``.
            args = f" with arguments `{arg_text}`" if arg_text else ""
            self._add(lineno, T["call"].format(name=src(func), args=args))

    # -----------------------------------------------------------------
    # Conditions
    # -----------------------------------------------------------------
    def visit_If(self, node: ast.If) -> None:
        """Explain an ``if`` statement together with its elif/else parts."""
        self._if(node, is_elif=False)

    def _if(self, node: ast.If, is_elif: bool) -> None:
        """Explain one ``if`` or ``elif`` branch and everything after it.

        Args:
            node: The ``If`` node.
            is_elif: True when this node actually came from an ``elif``.
        """
        self.stats["conditions"] += 1
        key = "elif" if is_elif else "if"
        self._add(node.lineno, T[key].format(cond=src(node.test)))
        self._block(node.body)  # the indented code under the condition

        orelse = node.orelse  # statements of the else part (maybe empty)
        if not orelse:
            return
        # Python's tree has no special "elif" node. An ``elif`` is stored
        # as an ``If`` that is the only thing inside ``orelse``. To tell
        # it apart from ``else:`` followed by an indented ``if``, compare
        # horizontal positions: a real ``elif`` starts at the same
        # column as the ``if`` above it, an ``if`` inside ``else`` is
        # indented further to the right.
        if (len(orelse) == 1 and isinstance(orelse[0], ast.If)
                and orelse[0].col_offset == node.col_offset):
            self._if(orelse[0], is_elif=True)
        else:
            # ``else`` has no line number of its own in the tree.
            self._add(None, T["else"])
            self._block(orelse)

    # -----------------------------------------------------------------
    # Loops
    # -----------------------------------------------------------------
    def visit_For(self, node: ast.For) -> None:
        """Explain a ``for`` loop (and its optional ``else`` part)."""
        self.stats["loops"] += 1
        # The loop variable(s) count as defined variables.
        self._define_targets(node.target)
        target, iterable = src(node.target), src(node.iter)
        count = range_count(node.iter)
        if count is None:
            # The number of repetitions cannot be known statically.
            text = T["for"].format(target=target, iter=iterable)
        elif count == 0:
            text = T["for_range_zero"].format(target=target, iter=iterable)
        else:
            # "1 time" but "5 times".
            times = f"{count} time" + ("" if count == 1 else "s")
            text = T["for_range"].format(
                target=target, iter=iterable, times=times)
        self._add(node.lineno, text)
        self._block(node.body)
        if node.orelse:
            self._add(None, T["loop_else"])
            self._block(node.orelse)

    # ``async for`` has the same structure, so reuse the same method.
    visit_AsyncFor = visit_For  # type: ignore[assignment]

    def visit_While(self, node: ast.While) -> None:
        """Explain a ``while`` loop (and its optional ``else`` part)."""
        self.stats["loops"] += 1
        # ``while True`` is a special case: an intentional infinite loop.
        if isinstance(node.test, ast.Constant) and node.test.value is True:
            text = T["while_true"]
        else:
            text = T["while"].format(cond=src(node.test))
        self._add(node.lineno, text)
        self._block(node.body)
        if node.orelse:
            self._add(None, T["loop_else"])
            self._block(node.orelse)

    def visit_Break(self, node: ast.Break) -> None:
        """Explain ``break``."""
        self._add(node.lineno, T["break"])

    def visit_Continue(self, node: ast.Continue) -> None:
        """Explain ``continue``."""
        self._add(node.lineno, T["continue"])

    def visit_Pass(self, node: ast.Pass) -> None:
        """Explain ``pass``."""
        self._add(node.lineno, T["pass"])

    # -----------------------------------------------------------------
    # Functions and classes
    # -----------------------------------------------------------------
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Explain a function or method definition and its body."""
        self.stats["functions"] += 1
        # A function defined directly inside a class is called a method.
        in_class = self._kinds[-1] == "class"
        kind = "method" if in_class else "function"
        if isinstance(node, ast.AsyncFunctionDef):
            kind = "async " + kind

        names = params_text(node.args)
        params = (f", with parameters `{', '.join(names)}`" if names
                  else ", with no parameters")
        decorators = ""
        if node.decorator_list:
            decorators = ", decorated with " + ", ".join(
                f"`@{src(d)}`" for d in node.decorator_list)
        returns = (f", with return type `{src(node.returns)}`"
                   if node.returns else "")
        self._add(node.lineno, T["func"].format(
            kind=kind, name=node.name, params=params,
            decorators=decorators, returns=returns))

        # The body is a new scope. Parameters already exist inside it, so
        # assigning to a parameter counts as an update, not a definition.
        # ``lstrip("*")`` removes the stars of *args and **kwargs.
        self._scopes.append({n.lstrip("*") for n in names})
        self._kinds.append("method" if in_class else "function")
        self._block(node.body)
        # Leave the scope again.
        self._kinds.pop()
        self._scopes.pop()

    # ``async def`` has the same structure as ``def``.
    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_Return(self, node: ast.Return) -> None:
        """Explain a ``return`` statement."""
        # Say "method" when directly inside a method, else "function".
        kind = "method" if self._kinds[-1] == "method" else "function"
        if node.value is None:
            self._add(node.lineno, T["return_none"].format(kind=kind))
        else:
            self._add(node.lineno, T["return"].format(
                kind=kind, value=src(node.value)))

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Explain a class definition and its body."""
        self.stats["classes"] += 1
        bases = ""
        if node.bases:
            bases = ", which inherits from " + ", ".join(
                f"`{src(b)}`" for b in node.bases)
        self._add(node.lineno, T["class"].format(name=node.name,
                                                 bases=bases))
        # A class body is its own scope too.
        self._scopes.append(set())
        self._kinds.append("class")
        self._block(node.body)
        self._kinds.pop()
        self._scopes.pop()

    # -----------------------------------------------------------------
    # Imports, error handling and other statements
    # -----------------------------------------------------------------
    def visit_Import(self, node: ast.Import) -> None:
        """Explain ``import a, b as c``."""
        self.stats["imports"] += 1
        # One statement can import several modules; explain each.
        for alias in node.names:
            module = alias.name + (f" as {alias.asname}" if alias.asname
                                   else "")
            self._add(node.lineno, T["import"].format(module=module))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Explain ``from module import a, b``."""
        self.stats["imports"] += 1
        # ``level`` counts leading dots of relative imports (``from . x``).
        module = "." * node.level + (node.module or "")
        names = ", ".join(a.name + (f" as {a.asname}" if a.asname else "")
                          for a in node.names)
        self._add(node.lineno, T["from_import"].format(
            module=module, names=names))

    def visit_Try(self, node: ast.Try) -> None:
        """Explain ``try`` with its except, else and finally parts."""
        self.stats["try blocks"] += 1
        self._add(node.lineno, T["try"])
        self._block(node.body)
        for handler in node.handlers:
            # ``except X as e``: ``handler.name`` holds "e" when present.
            name = f" and is saved as `{handler.name}`" if handler.name \
                else ""
            if handler.type is None:
                # A bare ``except:`` catches every error.
                text = T["except_all"].format(name=name)
            else:
                text = T["except"].format(type=src(handler.type),
                                          name=name)
            self._add(handler.lineno, text)
            self._block(handler.body)
        if node.orelse:
            self._add(None, T["try_else"])
            self._block(node.orelse)
        if node.finalbody:
            self._add(None, T["finally"])
            self._block(node.finalbody)

    # Python 3.11+ ``try ... except*`` has the same layout.
    visit_TryStar = visit_Try  # type: ignore[assignment]

    def visit_With(self, node: ast.With) -> None:
        """Explain a ``with`` block (context manager)."""
        # Names bound with ``as`` (e.g. ``as f``) become variables.
        for item in node.items:
            if item.optional_vars is not None:
                self._define_targets(item.optional_vars)
        expr = ", ".join(
            src(i.context_expr) + (f" as {src(i.optional_vars)}"
                                   if i.optional_vars else "")
            for i in node.items)
        self._add(node.lineno, T["with"].format(expr=expr))
        self._block(node.body)

    # ``async with`` has the same structure.
    visit_AsyncWith = visit_With  # type: ignore[assignment]

    def visit_Raise(self, node: ast.Raise) -> None:
        """Explain ``raise``."""
        if node.exc is None:
            # A bare ``raise`` re-raises the error being handled.
            self._add(node.lineno, T["raise_bare"])
        else:
            self._add(node.lineno, T["raise"].format(error=src(node.exc)))

    def visit_Assert(self, node: ast.Assert) -> None:
        """Explain ``assert``."""
        self._add(node.lineno, T["assert"].format(cond=src(node.test)))

    def visit_Delete(self, node: ast.Delete) -> None:
        """Explain ``del``."""
        target = ", ".join(src(t) for t in node.targets)
        self._add(node.lineno, T["delete"].format(target=target))

    def visit_Global(self, node: ast.Global) -> None:
        """Explain ``global``."""
        self._add(node.lineno,
                  T["global"].format(names=", ".join(node.names)))

    def visit_Nonlocal(self, node: ast.Nonlocal) -> None:
        """Explain ``nonlocal``."""
        self._add(node.lineno,
                  T["nonlocal"].format(names=", ".join(node.names)))

    # -----------------------------------------------------------------
    # Output
    # -----------------------------------------------------------------
    def summary(self) -> str:
        """Build a one-line overview of the analysed code.

        Returns:
            Text such as "Summary: 3 variables, 1 loop, ...".
        """
        # Use the singular label when the count is exactly 1.
        parts = [f"{self.stats[key]} "
                 f"{SINGULAR[key] if self.stats[key] == 1 else key}"
                 for key in SUMMARY_KEYS]
        text = "Summary: " + ", ".join(parts)
        # Mention constructs we could not explain, if there were any.
        if self.stats["unsupported"]:
            text += f" ({self.stats['unsupported']} unsupported construct(s))"
        return text

    def format(self, with_summary: bool = True) -> str:
        """Render all explanations as indented, numbered text.

        Args:
            with_summary: Append the summary line at the end.

        Returns:
            One string with one explanation per line.
        """
        lines = []
        for entry in self.entries:
            # Two spaces per nesting level mirror the original layout.
            pad = "  " * entry.depth
            if entry.lineno is None:
                # No line number (else / finally): use an arrow instead.
                lines.append(f"{pad}↳ {entry.text}")
            else:
                lines.append(f"{pad}Line {entry.lineno}: {entry.text}")
        if with_summary:
            lines += ["", self.summary()]
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        """Return the result as plain data that can be saved as JSON.

        Returns:
            A dictionary with the explanations, the summary counters and
            the number of unsupported constructs.
        """
        return {
            "explanations": [
                {"line": e.lineno, "depth": e.depth, "text": e.text}
                for e in self.entries],
            "summary": {key: self.stats[key] for key in SUMMARY_KEYS},
            "unsupported": self.stats["unsupported"],
        }


def explain(source: str) -> CodeExplainer:
    """Analyse source code and return a ready-to-print explainer.

    Args:
        source: Python source code as text.

    Returns:
        A ``CodeExplainer`` that already walked the whole tree. Call
        ``.format()`` on it to get readable text.

    Raises:
        SyntaxError: If ``source`` is not valid Python.
    """
    # Step 1: text -> syntax tree. Invalid code raises SyntaxError here.
    tree = ast.parse(source)
    # Step 2: walk the tree and collect explanations.
    explainer = CodeExplainer()
    explainer.visit(tree)
    # Step 3: function calls can hide inside any expression, so count
    # them across the *whole* tree (``ast.walk`` yields every node).
    explainer.stats["function calls"] = sum(
        isinstance(n, ast.Call) for n in ast.walk(tree))
    return explainer
