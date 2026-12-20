"""Build a Bambu Studio process preset (.json) from catalog settings.

The result is a *user* preset that inherits from a Bambu system preset
(for example "0.20mm Standard @BBL H2D") and overrides only the keys the
chosen settings define. Import it in Bambu Studio with
File > Import > Import Configs...

Bambu Studio stores every value as text. On the H2D many speed and
acceleration keys hold one value per extruder variant (left/right nozzle,
standard/high-flow), so those keys are written as a list with the same
value repeated for every variant.
"""

from __future__ import annotations

import json
from typing import Any, Iterable

DEFAULT_BASE_PRESET = "0.20mm Standard @BBL H2D"
PRESET_VERSION = "2.0.0.0"

# Number of extruder variants in the H2D system process presets
# (see "print_extruder_variant" in BambuStudio/resources/profiles/BBL/process).
H2D_VARIANT_COUNT = 7

# Process keys that are per-extruder-variant lists in the H2D presets
# (taken from "0.20mm Standard @BBL H2D" and its parents, Bambu Studio 2.x).
PER_EXTRUDER_KEYS = frozenset(
    {
        "bridge_speed", "default_acceleration", "enable_height_slowdown", "enable_overhang_speed",
        "gap_infill_speed", "initial_layer_acceleration", "initial_layer_infill_speed",
        "initial_layer_speed", "initial_layer_travel_acceleration", "inner_wall_acceleration",
        "inner_wall_speed", "internal_solid_infill_speed", "outer_wall_acceleration",
        "outer_wall_speed", "overhang_1_4_speed", "overhang_2_4_speed", "overhang_3_4_speed",
        "overhang_4_4_speed", "overhang_totally_speed", "slowdown_end_acc", "slowdown_end_height",
        "slowdown_end_speed", "slowdown_start_acc", "slowdown_start_height", "slowdown_start_speed",
        "small_perimeter_speed", "small_perimeter_threshold", "sparse_infill_acceleration",
        "sparse_infill_speed", "support_interface_speed", "support_speed",
        "top_solid_infill_flow_ratio", "top_surface_acceleration", "top_surface_speed",
        "travel_acceleration", "travel_short_distance_acceleration", "travel_speed",
        "travel_speed_z", "vertical_shell_speed",
    }
)


class ExportConflict(ValueError):
    pass


def to_bambu_value(value: Any) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def collect_overrides(settings: Iterable[dict[str, Any]], preset_type: str = "process"):
    """Return (overrides, skipped). ``skipped`` lists settings that cannot be
    exported to this preset type (manual steps, other preset types)."""
    overrides: dict[str, str] = {}
    owner: dict[str, str] = {}
    skipped: list[dict[str, Any]] = []
    for s in settings:
        preset = s.get("preset") or {}
        if preset.get("type") != preset_type or not preset.get("values"):
            skipped.append(s)
            continue
        for key, raw in preset["values"].items():
            val = to_bambu_value(raw)
            if key in overrides and overrides[key] != val:
                raise ExportConflict(
                    f"'{s['id']}' sets {key}={val} but '{owner[key]}' already sets {key}={overrides[key]}"
                )
            overrides[key] = val
            owner[key] = s["id"]
    return overrides, skipped


def build_process_preset(
    settings: Iterable[dict[str, Any]],
    name: str,
    base_preset: str = DEFAULT_BASE_PRESET,
    variant_count: int = H2D_VARIANT_COUNT,
):
    """Return (preset_dict, skipped_settings)."""
    overrides, skipped = collect_overrides(settings, "process")
    preset: dict[str, Any] = {
        "from": "User",
        "inherits": base_preset,
        "is_custom_defined": "0",
        "name": name,
        "print_settings_id": name,
        "version": PRESET_VERSION,
    }
    for key in sorted(overrides):
        val = overrides[key]
        preset[key] = [val] * variant_count if key in PER_EXTRUDER_KEYS else val
    return preset, skipped


def dumps(preset: dict[str, Any]) -> str:
    return json.dumps(preset, indent=4, ensure_ascii=False) + "\n"
