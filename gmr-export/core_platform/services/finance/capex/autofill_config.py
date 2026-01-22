from __future__ import annotations

import functools
from pathlib import Path
from typing import Any, Dict, List

import yaml

CONFIG_PATH = Path(__file__).parent / "autofill_fields.yaml"


@functools.lru_cache(maxsize=1)
def load_autofill_field_config() -> List[Dict[str, Any]]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Autofill field config not found at {CONFIG_PATH}")
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data.get("fields", [])
