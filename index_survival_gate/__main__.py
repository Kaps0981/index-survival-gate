# PLAIN ENGLISH: This special filename, __main__.py, is what lets you run the whole
# package with `python -m index_survival_gate ...`. When you do that, Python looks for
# this file and runs it. All it does is hand control to main() over in cli.py.
from .cli import main

# Only call main() if this package is being run directly (not imported elsewhere).
if __name__ == "__main__":
    main()
