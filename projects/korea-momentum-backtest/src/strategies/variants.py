VARIANT_A = {"name": "Variant A", "top_n": 5, "momentum_window": 120, "trend_window": 60, "max_position": 0.25, "rebalance_frequency": "monthly"}
VARIANT_B = {"name": "Variant B", "top_n": 3, "momentum_window": 120, "trend_window": 60, "max_position": 0.25, "rebalance_frequency": "monthly"}
VARIANT_C = {"name": "Variant C", "top_n": 5, "momentum_window": 60, "trend_window": 120, "max_position": 0.25, "rebalance_frequency": "monthly"}

VARIANTS = [VARIANT_A, VARIANT_B, VARIANT_C]

MAX_POSITION_VARIANTS = [
    {"name": "B_20", "top_n": 3, "momentum_window": 120, "trend_window": 60, "max_position": 0.20, "rebalance_frequency": "monthly"},
    {"name": "B_25", "top_n": 3, "momentum_window": 120, "trend_window": 60, "max_position": 0.25, "rebalance_frequency": "monthly"},
    {"name": "B_33", "top_n": 3, "momentum_window": 120, "trend_window": 60, "max_position": 0.3333, "rebalance_frequency": "monthly"},
]

ALL_VARIANTS = VARIANTS + MAX_POSITION_VARIANTS


def get_variant(name: str) -> dict:
    for variant in ALL_VARIANTS:
        if variant["name"] == name:
            return dict(variant)
    raise KeyError(f"Unknown variant: {name}")

