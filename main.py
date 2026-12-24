"""
Học Vẹt - Điểm khởi chạy chính của ứng dụng
"""
from pathlib import Path
import sys

SRC_DIR = str(Path(__file__).resolve().parent / "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

if __name__ == "__main__":
    from single_instance import SingleInstance
    instance = SingleInstance()
    if not instance.primary:
        instance.close()
        sys.exit(0)
    try:
        from ui import _run_primary_app
        _run_primary_app(instance)
    finally:
        instance.close()
