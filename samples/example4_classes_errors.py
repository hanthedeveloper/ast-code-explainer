# Sample 4: imports, a class, error handling and a `with` block.
# Run it with:  python main.py samples/example4_classes_errors.py

# Import a whole module.
import math
# Import one name from a module.
from os import path


# A class: a blueprint for objects.
class Circle:
    # The method that runs when a new Circle is created.
    def __init__(self, radius):
        # Store the radius on the object itself.
        self.radius = radius

    # A method that computes the area of the circle.
    def area(self):
        # `**` is the power operator, so this is pi * radius squared.
        return math.pi * self.radius ** 2


# `try` runs code that might fail.
try:
    # Create a Circle object.
    c = Circle(5)
    # Print its area.
    print(c.area())
# This block runs only if a ValueError happens above.
except ValueError as e:
    # Show the error message.
    print("error", e)
# `finally` runs whether or not an error happened.
finally:
    # A closing message.
    print("done")

# `with` opens a file and closes it automatically afterwards.
with open("file.txt") as f:
    # Read the whole file into a variable.
    data = f.read()
