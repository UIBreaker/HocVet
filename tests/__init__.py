from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parent.parent
for _folder in (_ROOT / "src", _ROOT / "scripts"):
    _path = str(_folder)
    if _path not in sys.path:
        sys.path.insert(0, _path)
