import os
import sys

SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "src")
if SRC_DIR not in sys.path:
    # editable_template.py and sanitize.py don't depend on Anki, so they're
    # imported directly instead of through the add-on package
    sys.path.insert(0, SRC_DIR)
