"""Compatibility launcher for the single StudyBuddy application."""
import runpy
import sys
from pathlib import Path

root = Path(__file__).resolve().parent / "studdy_comb"
if str(root) not in sys.path:
    sys.path.insert(0, str(root))
runpy.run_path(str(root / "app.py"), run_name="__main__")
