"""Command-line interface for the code explainer.

This file only deals with the "outside world": reading arguments,
reading the code to explain from a file / option / standard input, and
turning problems into friendly error messages. The real work is done by
``explainer.explain``.

Examples::

    python main.py samples/example1_basic.py
    python main.py -c "for i in range(5): print(i)"
    python main.py samples/example2_loops.py --json
    cat some_file.py | python main.py
"""
# Lazy annotations (modern type hints on older Pythons).
from __future__ import annotations

# ``argparse`` parses command-line arguments and builds --help for us.
import argparse

# ``json`` converts Python dictionaries into JSON text.
import json

# ``sys`` gives access to stdin/stdout/stderr and the exit code.
import sys

from typing import List, Optional

# The function that does the real work.
from explainer import explain


def build_parser() -> argparse.ArgumentParser:
    """Define the command-line arguments the program understands.

    Returns:
        A configured ``ArgumentParser``.
    """
    parser = argparse.ArgumentParser(
        description="Explain Python code line by line in English.")
    # ``nargs="?"`` makes the file optional: the code may come from
    # --code or from standard input instead.
    parser.add_argument("file", nargs="?",
                        help="path of the .py file to explain")
    parser.add_argument("-c", "--code",
                        help="pass the code directly as text")
    # ``store_true`` flags are False by default and True when given.
    parser.add_argument("--json", action="store_true",
                        help="print the result as JSON")
    parser.add_argument("--no-summary", action="store_true",
                        help="do not print the summary line at the end")
    return parser


def read_source(args: argparse.Namespace) -> Optional[str]:
    """Get the code to explain from --code, a file, or standard input.

    Args:
        args: The parsed command-line arguments.

    Returns:
        The source code as text, or ``None`` when no input was given.

    Raises:
        FileNotFoundError, IsADirectoryError, PermissionError,
        UnicodeDecodeError: Passed on to the caller, which prints a
            friendly message for each of them.
    """
    # 1) Code given directly on the command line.
    if args.code is not None:
        return args.code
    # 2) A file path. ``with`` closes the file automatically, even if
    #    reading fails halfway.
    if args.file:
        with open(args.file, encoding="utf-8") as handle:
            return handle.read()
    # 3) Piped input, e.g. ``cat file.py | python main.py``.
    #    ``isatty()`` is True when the user is typing in a terminal,
    #    meaning nothing was piped in.
    if not sys.stdin.isatty():
        return sys.stdin.read()
    return None


def main(argv: Optional[List[str]] = None) -> int:
    """Run the program.

    Args:
        argv: Command-line arguments (without the program name). ``None``
            means "use the real command line". Tests pass a list here.

    Returns:
        The exit code: 0 for success, 1 for invalid code, 2 for
        problems with the input.
    """
    # Make sure non-ASCII characters (such as the arrow used in the
    # output) print correctly even on terminals that default to another
    # encoding. Not every stream supports ``reconfigure``, so ignore
    # failures.
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

    parser = build_parser()
    args = parser.parse_args(argv)

    # --- read the input, turning common problems into clear messages ---
    try:
        source = read_source(args)
    except FileNotFoundError:
        print(f"Error: file '{args.file}' was not found.", file=sys.stderr)
        return 2
    except (IsADirectoryError, PermissionError) as exc:
        print(f"Error: the file could not be read ({exc.strerror}).",
              file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print("Error: the file is not valid UTF-8 text.", file=sys.stderr)
        return 2

    if source is None:
        # Nothing to explain: show the usage help and stop.
        parser.print_help()
        return 2
    if not source.strip():
        # The input exists but contains only whitespace.
        print("Error: there is no code to explain.", file=sys.stderr)
        return 2

    # --- analyse the code ---
    try:
        result = explain(source)
    except SyntaxError as exc:
        # The code is not valid Python. Tell the user where.
        print(f"Syntax error (line {exc.lineno}): {exc.msg}",
              file=sys.stderr)
        return 1
    except (ValueError, RecursionError, MemoryError) as exc:
        # ValueError: e.g. null bytes in the source on older Pythons.
        # RecursionError/MemoryError: absurdly deep or huge code.
        print(f"Error: the code could not be analysed "
              f"({exc.__class__.__name__}).", file=sys.stderr)
        return 1

    # --- print the result ---
    try:
        if args.json:
            # ``ensure_ascii=False`` keeps non-ASCII characters readable.
            print(json.dumps(result.to_dict(), ensure_ascii=False,
                             indent=2))
        else:
            print(result.format(with_summary=not args.no_summary))
    except BrokenPipeError:
        # Happens when the reader closes early, e.g. ``... | head -3``.
        # That is not an error in our program, so exit quietly.
        return 0
    return 0


# This block runs only when the file is executed directly
# (``python main.py``), not when it is imported by the tests.
if __name__ == "__main__":
    sys.exit(main())
