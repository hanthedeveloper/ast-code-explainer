# Sample 1: variables, updates and printing.
# Run it with:  python main.py samples/example1_basic.py
# (Comments are ignored by the syntax tree, so they never appear in the
# explainer's output - they are only here to teach you.)

# A new integer variable: the explainer says "defined ... (integer)".
total = 0
# A new string variable.
name = "Ada"
# A new list variable.
numbers = [1, 2, 3]
# `total` already exists, so this is an *update*, not a definition.
total = total + 10
# Augmented assignment: adds 5 to `total`.
total += 5
# A print call with two arguments.
print("Hello", name)
# A print call with one argument.
print(total)
