from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def load_yaml(path: str):
    import yaml

    with (ROOT / path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_date(value: str) -> str:
    import pandas as pd

    if str(value).lower() == "latest":
        return (pd.Timestamp.today().normalize() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    return str(value)

