"""Profile library: named, reusable process presets ("Vase", "Figure", ...).

A profile lives in ``profiles/<id>.yaml`` and combines

* ``settings``:  ids of catalog settings whose preset values it uses, and
* ``overrides``: raw Bambu Studio keys and values, for example everything
  imported from a preset you tuned in Bambu Studio.

``overrides`` win over values that come from catalog settings. Exporting a
profile gives a Bambu Studio user process preset (.json) that you import with
File > Import > Import Configs...
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

import yaml

from . import export as exp
from .catalog import ID_RE, REPO_ROOT, Catalog, Problem

PROFILES_DIR = REPO_ROOT / "profiles"

# Keys in a Bambu Studio preset file that describe the file, not print settings.
META_KEYS = frozenset(
    {
        "from", "inherits", "name", "print_settings_id", "version", "is_custom_defined",
        "setting_id", "instantiation", "type", "base_id", "user_id", "updated_time",
        "filament_settings_id", "printer_settings_id", "compatible_printers",
        "compatible_printers_condition", "description",
    }
)

REQUIRED = {"id": str, "name": str, "description": str}
OPTIONAL = {
    "base_preset": str, "tags": list, "materials": list, "settings": list,
    "overrides": dict, "notes": str, "updated": str,
}


def load_profiles(catalog: Catalog, profiles_dir: Path = PROFILES_DIR):
    """Return (profiles, problems). Profiles are sorted by name."""
    profiles: list[dict[str, Any]] = []
    problems: list[Problem] = []
    if not profiles_dir.exists():
        return profiles, problems
    seen: set[str] = set()
    for path in sorted(profiles_dir.glob("*.yaml")):
        rel = path.relative_to(profiles_dir.parent).as_posix()
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            problems.append(Problem(rel, f"invalid YAML: {exc}"))
            continue
        if not isinstance(data, dict):
            problems.append(Problem(rel, "file must contain a mapping"))
            continue
        problems.extend(validate_profile(data, rel, catalog))
        pid = data.get("id")
        if pid in seen:
            problems.append(Problem(rel, f"duplicate profile id '{pid}'"))
        seen.add(pid)
        if isinstance(pid, str) and path.stem != pid:
            problems.append(Problem(rel, f"file name should be '{pid}.yaml'"))
        data["_path"] = rel
        profiles.append(data)
    profiles.sort(key=lambda p: str(p.get("name", "")).lower())
    return profiles, problems


def validate_profile(data: dict[str, Any], rel: str, catalog: Catalog) -> list[Problem]:
    problems: list[Problem] = []
    for key, typ in REQUIRED.items():
        if not data.get(key):
            problems.append(Problem(rel, f"missing required field '{key}'"))
        elif not isinstance(data[key], typ):
            problems.append(Problem(rel, f"field '{key}' must be a {typ.__name__}"))
    for key, typ in OPTIONAL.items():
        if data.get(key) is not None and not isinstance(data[key], typ):
            problems.append(Problem(rel, f"field '{key}' must be a {typ.__name__}"))
    for key in data:
        if key not in REQUIRED and key not in OPTIONAL and not key.startswith("_"):
            problems.append(Problem(rel, f"unknown field '{key}'", "warning"))
    if isinstance(data.get("id"), str) and not ID_RE.match(data["id"]):
        problems.append(Problem(rel, "id must be lower-case words joined by '-', e.g. 'vase'"))
    for sid in data.get("settings") or []:
        s = catalog.by_id(sid)
        if not s:
            problems.append(Problem(rel, f"setting '{sid}' is not in the catalog (settings/)"))
        elif (s.get("preset") or {}).get("type") != "process":
            problems.append(
                Problem(rel, f"setting '{sid}' has no exportable process values; it is listed but not exported", "warning")
            )
    for key, val in (data.get("overrides") or {}).items():
        if key in META_KEYS:
            problems.append(Problem(rel, f"override '{key}' is preset metadata, not a setting"))
        elif isinstance(val, list):
            if not all(isinstance(v, (str, int, float, bool)) for v in val):
                problems.append(Problem(rel, f"override '{key}' must be a value or a list of values"))
        elif not isinstance(val, (str, int, float, bool)):
            problems.append(Problem(rel, f"override '{key}' must be a value or a list of values"))
    if not data.get("settings") and not data.get("overrides"):
        problems.append(Problem(rel, "profile has neither 'settings' nor 'overrides'", "warning"))
    if not problems or all(p.level == "warning" for p in problems):
        try:
            build_profile_preset(data, catalog)
        except exp.ExportConflict as exc:
            problems.append(Problem(rel, f"conflict between settings: {exc}"))
    return problems


def resolved_values(profile: dict[str, Any], catalog: Catalog):
    """Return (values, origin): key -> Bambu value (str or list of str), and
    key -> where it came from (setting id or 'override')."""
    chosen = [catalog.by_id(sid) for sid in profile.get("settings") or []]
    overrides, _ = exp.collect_overrides([s for s in chosen if s], "process")
    origin: dict[str, str] = {}
    for s in chosen:
        if s:
            for k in ((s.get("preset") or {}).get("values") or {}):
                origin[k] = s["id"]
    values: dict[str, Any] = dict(overrides)
    for key, raw in (profile.get("overrides") or {}).items():
        values[key] = [exp.to_bambu_value(v) for v in raw] if isinstance(raw, list) else exp.to_bambu_value(raw)
        origin[key] = "override"
    return values, origin


def build_profile_preset(profile: dict[str, Any], catalog: Catalog) -> dict[str, Any]:
    values, _ = resolved_values(profile, catalog)
    name = profile.get("name") or profile.get("id") or "Profile"
    preset: dict[str, Any] = {
        "from": "User",
        "inherits": profile.get("base_preset") or exp.DEFAULT_BASE_PRESET,
        "is_custom_defined": "0",
        "name": name,
        "print_settings_id": name,
        "version": exp.PRESET_VERSION,
    }
    for key in sorted(values):
        val = values[key]
        if key in exp.PER_EXTRUDER_KEYS and not isinstance(val, list):
            val = [val] * exp.H2D_VARIANT_COUNT
        preset[key] = val
    return preset


# --------------------------------------------------------------------------- import


def _is_process_preset(name: str, data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("type") in ("filament", "machine", "printer") or "filament_type" in data:
        return False
    if data.get("type") == "process" or "print_settings_id" in data:
        return True
    if "/process/" in name.replace("\\", "/"):
        return True
    # Exported user presets may lack both markers; process keys give it away.
    return any(k in data for k in ("layer_height", "wall_loops", "sparse_infill_density", "spiral_mode"))


def read_bambu_presets(path: Path) -> list[tuple[str, dict[str, Any]]]:
    """Read process presets from a Bambu Studio .json file or from a preset
    bundle / zip (.zip, .bbscfg, ...). Returns (source name, data) pairs."""
    found: list[tuple[str, dict[str, Any]]] = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                if info.is_dir() or not info.filename.lower().endswith(".json"):
                    continue
                try:
                    data = json.loads(zf.read(info).decode("utf-8-sig"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if _is_process_preset(info.filename, data):
                    found.append((info.filename, data))
    else:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("the file is not a Bambu Studio preset")
        found.append((path.name, data))
    return found


def profile_from_bambu_preset(data: dict[str, Any], pid: str, name: str | None = None,
                              description: str = "") -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    for key, val in data.items():
        if key in META_KEYS:
            continue
        if isinstance(val, list):
            vals = [str(v) for v in val]
            overrides[key] = vals[0] if vals and all(v == vals[0] for v in vals) else vals
        else:
            overrides[key] = str(val)
    return {
        "id": pid,
        "name": name or str(data.get("name") or pid),
        "description": description or "Importiert aus Bambu Studio.",
        "base_preset": str(data.get("inherits") or exp.DEFAULT_BASE_PRESET),
        "tags": [],
        "settings": [],
        "overrides": overrides,
    }


# --------------------------------------------------------------------------- write


def _q(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def format_profile(p: dict[str, Any], header: str = "") -> str:
    from .catalog import _block  # shared text wrapping

    out = header
    out += f"id: {p['id']}\n"
    out += f"name: {_q(p['name'])}\n"
    out += "description: " + _block(p.get("description") or "")
    out += f"base_preset: {_q(p.get('base_preset') or exp.DEFAULT_BASE_PRESET)}\n"
    for key in ("tags", "materials"):
        if p.get(key) is not None:
            out += f"{key}: [" + ", ".join(str(v) for v in p[key]) + "]\n"
    out += "# Settings aus dem Katalog (IDs aus settings/):\n"
    sets = p.get("settings") or []
    out += "settings:\n" + "".join(f"  - {s}\n" for s in sets) if sets else "settings: []\n"
    out += "# Eigene Bambu-Studio-Werte (Key: Wert). Diese gewinnen gegen Katalog-Werte.\n"
    ov = p.get("overrides") or {}
    if ov:
        out += "overrides:\n"
        for k in sorted(ov):
            v = ov[k]
            if isinstance(v, list):
                out += f"  {k}: [" + ", ".join(_q(x) for x in v) + "]\n"
            else:
                out += f"  {k}: {_q(v)}\n"
    else:
        out += "overrides: {}\n"
    if p.get("notes"):
        out += "notes: " + _block(p["notes"])
    if p.get("updated"):
        out += f"updated: {_q(p['updated'])}\n"
    return out
