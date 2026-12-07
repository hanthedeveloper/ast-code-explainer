# Sample 3: function definitions, docstrings and return statements.
# Run it with:  python main.py samples/example3_functions.py


# A function with two parameters.
def add(a, b):
    """Return the sum of two numbers."""
    # A local variable. Variables inside a function belong to the
    # function's own scope, separate from the outside world.
    result = a + b
    # Send the value back to whoever called the function.
    return result


# A function with a default value for its second parameter.
def greet(name, shout=False):
    # A condition inside a function.
    if shout:
        # Return the name in capital letters (a method call).
        return name.upper()
    # Otherwise return the name unchanged.
    return name


# Call `add` and store the result in a new variable.
x = add(3, 4)
# Call `greet` inside a print call.
print(greet("ada"))
