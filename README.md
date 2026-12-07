# AST Code Explainer

A small command-line tool that **explains Python code line by line in
plain English**. Give it a Python file (or a snippet) and it tells you what
each statement does: which variables are defined or updated, how many times a
loop runs, what a function takes and returns, and so on.

It was written for the *Programming Languages* course (project topic 4:
*Code Explanation System*). The goal is to show how a program can be
analysed through its **syntax tree** instead of by running it.

* Requires **Python 3.9+** (`ast.unparse` was added in 3.9).
* Uses **only the standard library**: nothing to install.
* The code is **never executed**; it is only parsed and inspected.

## Quick start

```bash
# explain a file
python main.py samples/example1_basic.py

# explain a snippet passed on the command line
python main.py -c "for i in range(5): print(i)"

# machine-readable output
python main.py samples/example2_loops.py --json

# hide the summary line at the end
python main.py samples/example3_functions.py --no-summary

# read the code from standard input
cat some_file.py | python main.py
```

Run the tests:

```bash
python -m unittest discover -s tests -v
```

## Example

Input (`samples/example3_functions.py`, comments omitted here):

```python
def add(a, b):
    """Return the sum of two numbers."""
    result = a + b
    return result

x = add(3, 4)
print(add(1, 2))
```

Output:

```text
Line 6: Defines the function `add`, with parameters `a, b`.
  Line 7: Docstring (documentation text): `'Return the sum of two numbers.'`
  Line 10: Variable `result` is defined with the value `a + b` (computed value).
  Line 12: The function returns `result`.
```

(The line numbers refer to the real sample file, which contains extra
comment lines. Run the commands above to see the complete output.)

A loop with conditions (`samples/example2_loops.py`):

```text
Line 7: Starts a for loop where `i` takes the values of `range(5)`; the loop runs 5 times.
  Line 9: Checks the condition `i % 2 == 0`; if it is true, the block below runs.
    Line 11: `i` is added to `total`.
  Line 13: If the previous conditions were false, checks a new condition (elif): `i == 3`
    Line 15: Prints to the screen: `'three'`
  ↳ If none of the conditions were true (else), this block runs.
    Line 19: Skips the rest of this iteration and moves on to the next one (continue).
```

Indentation in the output mirrors the nesting of the original code.

## Project structure

| File | Purpose |
|---|---|
| `main.py` | Command-line interface: reads input, prints results, handles errors |
| `explainer.py` | `CodeExplainer` (an `ast.NodeVisitor`) walks the tree and builds the explanations |
| `templates.py` | Sentence templates and small helper functions |
| `samples/` | Example Python files to try (`invalid_syntax.py` is broken on purpose) |
| `tests/test_explainer.py` | Unit and end-to-end tests (`unittest`) |
| `requirements.txt` | Dependencies (none; standard library only) |
| `.gitignore` | Files Git should ignore |

## How it works

```
source code --ast.parse--> syntax tree --CodeExplainer--> sentences --> output
```

1. **Parsing.** `ast.parse()` converts the source text into a tree. For
   example `x = 5` becomes an `Assign` node containing a `Name` and a
   `Constant`. Invalid code raises `SyntaxError`, which `main.py` reports.
2. **Visiting.** `CodeExplainer` inherits from `ast.NodeVisitor`. For every
   node type `Foo` it calls the method `visit_Foo`, so there is one small
   method per kind of statement (`visit_For`, `visit_If`, `visit_Assign`...).
3. **Phrasing.** Each method picks a sentence template from `templates.py`
   and fills in names and values (`ast.unparse` turns tree nodes back into
   short code text).
4. **Nesting.** A `depth` counter goes up when a block is entered and down
   when it ends, so the output is indented like the original code.
5. **Summary.** Counters collected during the walk produce the last line,
   e.g. `Summary: 3 variables, 1 loop, 2 conditions, ...`.

### Smart details

* **Defined vs. updated.** A name seen for the first time in a scope is
  *defined*; later assignments are *updates*. Each function and class body
  is its own scope, and parameters count as already defined.
* **Loop counts.** `for i in range(1, 11)` is reported as running 10 times
  when all arguments are plain integers.
* **`elif` vs. `else: if`.** The tree stores both the same way. The code
  tells them apart by comparing the column (`col_offset`) of the nested `if`.
* **Graceful fallback.** A statement with no template (for example `match`)
  produces an "unsupported construct" line instead of being skipped silently.

## Supported constructs

Assignments (`=`, `+=`, `x: int = 1`, `a, b = ...`), `print` and other
calls, method calls, `if / elif / else`, `for` (with `range` counting),
`while`, `break` / `continue` / `pass`, `def` / `async def`, `return`,
`class`, `import` / `from ... import`, `try / except / else / finally`,
`with`, `raise`, `assert`, `del`, `global` / `nonlocal`, and docstrings.

## Limitations

* Template-based (rule-based): there is no machine learning in this version.
* Code *inside expressions* (lambdas, comprehensions, nested calls) is not
  explained separately; it is shown as short source text.
* Inner parts of newer statements such as `match` / `case` are not explained.
* The program never runs the code, so it cannot know run-time values.
* The `range` loop count only works with literal integer arguments.
* Scope tracking is simple: `global` and `nonlocal` are not taken into
  account when deciding "defined" vs. "updated".

## Possible improvements

* Rewrite the explanations with a language model for more natural wording
  (a hybrid of rules and AI).
* Add a web interface (for example with Streamlit or Flask).
* Explain lambdas and comprehensions.
* Support more languages for the explanations.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | The code is not valid Python (syntax error) |
| 2 | Problem with the input (missing file, empty code, bad encoding) |
