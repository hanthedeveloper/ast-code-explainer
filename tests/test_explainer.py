"""Unit tests for the code explainer.

Run all tests from the project folder with::

    python -m unittest discover -s tests -v

``unittest`` is part of Python's standard library, so nothing has to be
installed. Every method whose name starts with ``test`` is one test; a
test passes when none of its ``assert...`` checks fail.
"""
# ``os`` and ``sys`` help us find the project folder and import from it.
import os
import subprocess
import sys
import unittest

# Absolute path of the project folder (the parent of this ``tests``
# folder). ``__file__`` is the path of this test file.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Make the project importable no matter where the tests are started from.
sys.path.insert(0, ROOT)

# ``noqa: E402`` tells flake8 that importing after code is intentional.
from explainer import explain  # noqa: E402


def texts(code):
    """Return only the explanation sentences produced for ``code``.

    Args:
        code: Python source code as text.

    Returns:
        A list of strings, one per explanation line.
    """
    return [entry.text for entry in explain(code).entries]


class TestAssign(unittest.TestCase):
    """Tests for assignments (=, +=, unpacking, ...)."""

    def test_new_variable(self):
        # A first assignment should say "defined" and name the kind.
        result = texts("x = 5")
        self.assertEqual(len(result), 1)
        self.assertIn("Variable `x` is defined", result[0])
        self.assertIn("integer", result[0])

    def test_update_variable(self):
        # Assigning the same name twice: the second one is an update.
        result = texts("x = 5\nx = 6")
        self.assertIn("updated", result[1])

    def test_augassign(self):
        # ``x += 2`` should mention adding 2 to x.
        result = texts("x = 1\nx += 2")
        self.assertIn("`2` is added to `x`", result[1])

    def test_tuple_unpack(self):
        # ``a, b = 1, 2`` assigns to two names at once.
        result = texts("a, b = 1, 2")
        self.assertIn("`a`", result[0])
        self.assertIn("`b`", result[0])

    def test_subscript_target(self):
        # A list item is not a plain name, so the "target" wording is used.
        result = texts("items = [1]\nitems[0] = 5")
        self.assertIn("target `items[0]`", result[1])


class TestControlFlow(unittest.TestCase):
    """Tests for for / while / if / elif / else."""

    def test_for_range_count(self):
        # range(5) runs exactly 5 times.
        self.assertIn("5 times", texts("for i in range(5):\n    pass")[0])

    def test_for_range_single_time(self):
        # Singular wording: "1 time", not "1 times".
        result = texts("for i in range(1):\n    pass")[0]
        self.assertIn("1 time", result)
        self.assertNotIn("1 times", result)

    def test_for_range_start_stop(self):
        # range(1, 11) produces 1..10, which is 10 values.
        result = texts("for i in range(1, 11):\n    pass")
        self.assertIn("10 times", result[0])

    def test_for_range_step(self):
        # range(0, 10, 3) produces 0, 3, 6, 9: four values.
        result = texts("for i in range(0, 10, 3):\n    pass")
        self.assertIn("4 times", result[0])

    def test_for_range_empty(self):
        # range(0) is empty, so the loop never runs.
        result = texts("for i in range(0):\n    pass")
        self.assertIn("never runs", result[0])

    def test_for_list(self):
        # Looping over a list: the count is not computed.
        result = texts("for x in [1, 2]:\n    pass")
        self.assertIn("each element", result[0])

    def test_if_elif_else(self):
        # A full if / elif / else chain.
        code = "if a:\n    pass\nelif b:\n    pass\nelse:\n    pass"
        result = explain(code)
        lines = [e.text for e in result.entries]
        self.assertIn("Checks the condition", lines[0])
        self.assertIn("(elif)", lines[2])
        self.assertIn("(else)", lines[4])
        # Two conditions were checked: the ``if`` and the ``elif``.
        self.assertEqual(result.stats["conditions"], 2)
        # An elif is shown at the same depth as the if above it.
        self.assertEqual(result.entries[2].depth, 0)

    def test_else_nested_if_is_not_elif(self):
        # ``else:`` followed by an indented ``if`` is NOT an elif.
        code = "if a:\n    pass\nelse:\n    if b:\n        pass"
        result = texts(code)
        self.assertTrue(any("(else)" in line for line in result))
        self.assertFalse(any("(elif)" in line for line in result))

    def test_while_and_infinite(self):
        # A normal while loop and the special ``while True`` case.
        self.assertIn("while", texts("while x > 0:\n    x -= 1")[0])
        self.assertIn("infinite", texts("while True:\n    break")[0])

    def test_nested_depth(self):
        # Each nesting level adds one to the depth.
        result = explain("for i in range(2):\n    if i:\n        print(i)")
        self.assertEqual([e.depth for e in result.entries], [0, 1, 2])


class TestDefinitions(unittest.TestCase):
    """Tests for functions, methods, classes and scopes."""

    def test_function(self):
        # A function definition lists its name and parameters.
        result = texts("def f(a, b):\n    return a + b")
        self.assertIn("function `f`", result[0])
        self.assertIn("`a, b`", result[0])
        self.assertIn("The function returns `a + b`", result[1])

    def test_method_and_class(self):
        # Inside a class, a def is called a method.
        code = "class A(B):\n    def m(self):\n        return 1"
        result = texts(code)
        self.assertIn("class `A`", result[0])
        self.assertIn("inherits from `B`", result[0])
        self.assertIn("method `m`", result[1])
        self.assertIn("The method returns", result[2])

    def test_param_is_not_new_variable(self):
        # Parameters already exist, so assigning to one is an update.
        result = explain("def f(a):\n    a = 1")
        self.assertIn("updated", result.entries[1].text)

    def test_function_scope_separate(self):
        # ``x`` outside and ``x`` inside a function are different
        # variables, so the inner one is "defined" again.
        result = explain("x = 1\ndef f():\n    x = 2")
        self.assertIn("defined", result.entries[2].text)


class TestOthers(unittest.TestCase):
    """Tests for imports, try/except, calls, summary and errors."""

    def test_imports(self):
        result = texts("import os\nfrom math import pi")
        self.assertIn("module `os`", result[0])
        self.assertIn("`pi` from the module `math`", result[1])

    def test_try(self):
        code = ("try:\n    x = 1\nexcept ValueError as e:\n    pass\n"
                "finally:\n    pass")
        result = explain(code)
        self.assertEqual(result.stats["try blocks"], 1)
        self.assertTrue(any("ValueError" in e.text for e in result.entries))
        self.assertTrue(any("finally" in e.text for e in result.entries))

    def test_print_and_method_call(self):
        result = texts("print('a', 1)\nitems.append(2)")
        self.assertIn("Prints to the screen", result[0])
        self.assertIn("Method `append`", result[1])

    def test_unsupported_statement(self):
        # ``match`` needs Python 3.10+; skip the test on older versions.
        if sys.version_info < (3, 10):
            self.skipTest("match needs Python 3.10+")
        result = explain("match x:\n    case 1:\n        pass")
        self.assertEqual(result.stats["unsupported"], 1)

    def test_summary_counts(self):
        # Two variables (x, i), one loop and two calls (range, print).
        result = explain("x = 1\nfor i in range(3):\n    print(i)")
        self.assertEqual(result.stats["variables"], 2)
        self.assertEqual(result.stats["loops"], 1)
        self.assertEqual(result.stats["function calls"], 2)
        self.assertIn("Summary:", result.summary())

    def test_syntax_error_raises(self):
        # Invalid code must raise SyntaxError (main.py catches it).
        with self.assertRaises(SyntaxError):
            explain("for i in range(5)\n    pass")


class TestCLI(unittest.TestCase):
    """End-to-end tests that run ``main.py`` as a separate program."""

    def run_cli(self, *args):
        """Run main.py with the given arguments and capture its output."""
        return subprocess.run(
            [sys.executable, os.path.join(ROOT, "main.py"), *args],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT,
            # No piped input, so the program never waits for stdin.
            stdin=subprocess.DEVNULL)

    def test_file_ok(self):
        # A valid file: exit code 0 and numbered output.
        result = self.run_cli("samples/example1_basic.py")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Line ", result.stdout)

    def test_missing_file(self):
        # A missing file: exit code 2 and a friendly message.
        result = self.run_cli("does_not_exist.py")
        self.assertEqual(result.returncode, 2)
        self.assertIn("was not found", result.stderr)

    def test_syntax_error(self):
        # Invalid code: exit code 1 and a syntax error message.
        result = self.run_cli("samples/invalid_syntax.py")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Syntax error", result.stderr)

    def test_code_option_and_json(self):
        # --code with --json prints a JSON document.
        result = self.run_cli("-c", "x = 1", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertIn('"explanations"', result.stdout)

    def test_empty_code(self):
        # Whitespace-only code counts as "nothing to explain".
        result = self.run_cli("-c", "   ")
        self.assertEqual(result.returncode, 2)


# Allows running this single file directly: ``python tests/test_explainer.py``.
if __name__ == "__main__":
    unittest.main()
