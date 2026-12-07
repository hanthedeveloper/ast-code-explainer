# Sample 2: loops and conditions (for, while, if / elif / else).
# Run it with:  python main.py samples/example2_loops.py

# Start a running total at zero.
total = 0
# A for loop over range(5): the explainer can work out "5 times".
for i in range(5):
    # A condition nested inside the loop (it is indented one level).
    if i % 2 == 0:
        # Even numbers are added to the total.
        total += i
    # `elif` is a second condition checked only if the first was false.
    elif i == 3:
        # Special case for the number three.
        print("three")
    # `else` runs when none of the conditions above were true.
    else:
        # Skip the rest of this loop turn.
        continue

# A counter for the while loop below.
counter = 3
# A while loop repeats as long as its condition is true.
while counter > 0:
    # Show the current value.
    print(counter)
    # Count down so the loop eventually ends.
    counter -= 1

# A for loop over a list: the number of turns is not computed here.
for person in ["Ann", "Bob"]:
    # Print each name in turn.
    print(person)
