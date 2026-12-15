"""Silently validate migrated state without exposing private data in CI logs."""

import json
import os
import sys
from pathlib import Path

DATA_ROOT = os.environ.get("DTU_DATA_ROOT", Path(__file__).resolve().parents[1])


def validate(root):
    root = Path(root)
    config = json.loads((root / "config/courses.json").read_text(encoding="utf-8"))
    state = json.loads((root / "state/state.json").read_text(encoding="utf-8"))
    offset = json.loads((root / "state/telegram_offset.json").read_text(encoding="utf-8"))
    if (
        not isinstance(config, dict)
        or not isinstance(config.get("courses"), list)
        or not isinstance(state, dict)
        or not isinstance(offset, dict)
        or type(offset.get("offset")) is not int
        or offset["offset"] < 0
    ):
        raise ValueError("Invalid data structure")


if __name__ == "__main__":
    try:
        validate(sys.argv[1] if len(sys.argv) > 1 else DATA_ROOT)
    except (OSError, ValueError):
        sys.exit("Dữ liệu riêng chưa sẵn sàng hoặc không hợp lệ. Bot đã dừng an toàn.")
