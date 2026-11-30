import sys
from pathlib import Path

# finance_mcp lives in src/; pytest adds it via pyproject, plain `python -m evals.pit.run` does not.
_SRC = str(Path(__file__).resolve().parents[2] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
