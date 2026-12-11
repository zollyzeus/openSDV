# conftest.py — ensure the use_case model is importable from both
# "run from use_case root" and "run from openSDV project root"
import sys
import os

MODEL_DIR = os.path.join(os.path.dirname(__file__), '..', '05_model')
if MODEL_DIR not in sys.path:
    sys.path.insert(0, MODEL_DIR)
