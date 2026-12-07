# Sample 5: code with a deliberate syntax error.
# Run it with:  python main.py samples/invalid_syntax.py
# Expected result: a friendly "Syntax error" message and exit code 1.
# The colon at the end of the `for` line is missing on purpose.
for i in range(5)
    print(i)
