"""Load and validate the settings catalog stored as YAML files.

Layout::

    settings/
      categories.yaml          ordered list of categories
      tags.yaml                known tags with a short description
      <category>/<id>.yaml     one file per setting

All paths are handled with pathlib and every file is read and written as
UTF-8, so the tooling behaves the same on macOS, Windows and Linux.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SETTINGS_DIR = REPO_ROOT / "settings"
SUGGESTIONS_DIR = REPO_ROOT / "suggestions"

ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PRESET_TYPES = ("process", "filament", "printer", "manual")

REQUIRED_FIELDS = {
    "id": str,
    "title": str,
    "category": str,
    "summary": str,
    "recommended": str,
    "location": str,
    "printer": str,
    "tags": list,
    "explanation": str,
}
OPTIONAL_FIELDS = {
    "bambu_default": str,
    "materials": list,
    "tradeoffs": str,
    "preset": dict,
    "sources": list,
    "updated": str,
}


@dataclass
class Problem:
    path: str
    message: str
    level: str = "error"  # "error" or "warning"

    def __str__(self) -> str:
        return f"[{self.level.upper()}] {self.path}: {self.message}"


@dataclass
class Catalog:
    categories: list[dict[str, Any]]
    tags: dict[str, str]
    settings: list[dict[str, Any]]
    problems: list[Problem] = field(default_factory=list)

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "error"]

    @property
    def warnings(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "warning"]

    def by_id(self, setting_id: str) -> dict[str, Any] | None:
        for s in self.settings:
            if s.get("id") == setting_id:
                return s
        return None

    def all_tags(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for s in self.settings:
            for t in s.get("tags", []):
                counts[t] = counts.get(t, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower())))


def _read_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def load_catalog(settings_dir: Path = SETTINGS_DIR, meta_dir: Path = SETTINGS_DIR) -> Catalog:
    """Read every YAML file and validate it. Never raises on bad content:
    problems are collected in ``Catalog.problems``.

    ``meta_dir`` holds categories.yaml and tags.yaml; it differs from
    ``settings_dir`` when loading the optional suggestions/ folder."""
    root = settings_dir.parent
    problems: list[Problem] = []

    categories = _read_yaml(meta_dir / "categories.yaml") or []
    tags = _read_yaml(meta_dir / "tags.yaml") or {}
    category_ids = [c["id"] for c in categories]

    settings: list[dict[str, Any]] = []
    seen: dict[str, str] = {}
    for path in sorted(settings_dir.glob("*/*.yaml")):
        rel = _rel(path, root)
        try:
            data = _read_yaml(path)
        except yaml.YAMLError as exc:
            problems.append(Problem(rel, f"invalid YAML: {exc}"))
            continue
        if not isinstance(data, dict):
            problems.append(Problem(rel, "file must contain a mapping"))
            continue

        problems.extend(validate_setting(data, rel, category_ids, tags))

        sid = data.get("id")
        if sid in seen:
            problems.append(Problem(rel, f"duplicate id '{sid}' (also in {seen[sid]})"))
        elif isinstance(sid, str):
            seen[sid] = rel
        if isinstance(sid, str) and path.stem != sid:
            problems.append(Problem(rel, f"file name should be '{sid}.yaml'"))
        if data.get("category") and path.parent.name != data.get("category"):
            problems.append(
                Problem(rel, f"file is in folder '{path.parent.name}' but category is '{data.get('category')}'")
            )
        data["_path"] = rel
        settings.append(data)

    order = {cid: i for i, cid in enumerate(category_ids)}
    settings.sort(key=lambda s: (order.get(s.get("category"), 999), str(s.get("title", "")).lower()))
    return Catalog(categories=categories, tags=tags, settings=settings, problems=problems)


def validate_setting(
    data: dict[str, Any], rel: str, category_ids: list[str], known_tags: dict[str, str]
) -> list[Problem]:
    problems: list[Problem] = []

    for key, typ in REQUIRED_FIELDS.items():
        if key not in data or data[key] in (None, "", []):
            problems.append(Problem(rel, f"missing required field '{key}'"))
        elif not isinstance(data[key], typ):
            problems.append(Problem(rel, f"field '{key}' must be a {typ.__name__}"))
    for key, typ in OPTIONAL_FIELDS.items():
        if key in data and data[key] is not None and not isinstance(data[key], typ):
            problems.append(Problem(rel, f"field '{key}' must be a {typ.__name__}"))
    for key in data:
        if key not in REQUIRED_FIELDS and key not in OPTIONAL_FIELDS and not key.startswith("_"):
            problems.append(Problem(rel, f"unknown field '{key}'", "warning"))

    sid = data.get("id")
    if isinstance(sid, str) and not ID_RE.match(sid):
        problems.append(Problem(rel, "id must be lower-case words joined by '-', e.g. 'scarf-joint-seam'"))

    if data.get("category") and data["category"] not in category_ids:
        problems.append(Problem(rel, f"unknown category '{data['category']}' (see settings/categories.yaml)"))

    for tag in data.get("tags") or []:
        if not isinstance(tag, str):
            problems.append(Problem(rel, f"tag {tag!r} must be text"))
        elif tag not in known_tags:
            problems.append(Problem(rel, f"tag '{tag}' is not in settings/tags.yaml", "warning"))

    # Names, values and menu paths match the (English) Bambu Studio UI.
    for key in ("title", "location"):
        val = data.get(key)
        if isinstance(val, str) and re.search(r"[äöüÄÖÜß]", val):
            problems.append(
                Problem(rel, f"'{key}' should use the English Bambu Studio wording (umlaut found)", "warning")
            )

    preset = data.get("preset")
    if isinstance(preset, dict):
        ptype = preset.get("type")
        if ptype not in PRESET_TYPES:
            problems.append(Problem(rel, f"preset.type must be one of {', '.join(PRESET_TYPES)}"))
        values = preset.get("values")
        if ptype != "manual":
            if not isinstance(values, dict) or not values:
                problems.append(Problem(rel, "preset.values must map Bambu Studio keys to values"))
            else:
                for k, v in values.items():
                    if not isinstance(v, (str, int, float, bool)):
                        problems.append(Problem(rel, f"preset value for '{k}' must be a single value"))

    for src in data.get("sources") or []:
        if not (isinstance(src, dict) and isinstance(src.get("url"), str) and src["url"].startswith("http")):
            problems.append(Problem(rel, "each source needs a 'url' starting with http (and a 'title')"))

    return problems


def search(catalog: Catalog, query: str = "", tags: list[str] | None = None,
           category: str | None = None, material: str | None = None) -> list[dict[str, Any]]:
    """Case-insensitive search across title, summary, explanation, tags and keys.
    All given tags must match (AND)."""
    words = [w for w in query.lower().split() if w]
    want_tags = {t.lower() for t in (tags or [])}
    out = []
    for s in catalog.settings:
        if category and s.get("category") != category:
            continue
        stags = {t.lower() for t in s.get("tags", [])}
        if want_tags and not want_tags <= stags:
            continue
        if material and material.lower() not in {m.lower() for m in s.get("materials", [])}:
            continue
        hay = " ".join(
            [
                str(s.get("id", "")),
                str(s.get("title", "")),
                str(s.get("summary", "")),
                str(s.get("explanation", "")),
                str(s.get("location", "")),
                " ".join(s.get("tags", [])),
                " ".join((s.get("preset") or {}).get("values", {}) or {}),
            ]
        ).lower()
        if all(w in hay for w in words):
            out.append(s)
    return out


def public_setting(s: dict[str, Any]) -> dict[str, Any]:
    """Setting without internal fields, for JSON output."""
    return {k: v for k, v in s.items() if not k.startswith("_")}


FIELD_ORDER = [
    "id", "title", "category", "summary", "recommended", "bambu_default", "location",
    "printer", "materials", "tags", "explanation", "tradeoffs", "preset", "sources", "updated",
]


def _scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _block(text: str, indent: str = "  ") -> str:
    import textwrap

    paras = [" ".join(p.split()) for p in str(text).strip().split("\n\n") if p.strip()]
    lines: list[str] = []
    for i, para in enumerate(paras):
        if i:
            lines.append("")
        lines.extend(indent + ln for ln in textwrap.wrap(para, 80, break_on_hyphens=False, break_long_words=False))
    return "|\n" + "\n".join(lines) + "\n"


def format_setting(data: dict[str, Any], header: str = "") -> str:
    """Write a setting as tidy, human-friendly YAML (stable field order,
    long texts as wrapped blocks)."""
    out = header
    keys = [k for k in FIELD_ORDER if k in data] + [
        k for k in data if k not in FIELD_ORDER and not k.startswith("_")
    ]
    for key in keys:
        val = data[key]
        if val is None:
            continue
        if key in ("explanation", "tradeoffs"):
            out += f"{key}: " + _block(val)
        elif key in ("id", "category"):
            out += f"{key}: {val}\n"
        elif key in ("materials", "tags"):
            out += f"{key}: [" + ", ".join(str(v) for v in val) + "]\n"
        elif key == "preset":
            out += "preset:\n" + f"  type: {val.get('type')}\n"
            if val.get("values"):
                out += "  values:\n" + "".join(
                    f"    {k}: {_scalar(v)}\n" for k, v in val["values"].items()
                )
        elif key == "sources":
            if not val:
                out += "sources: []\n"
            else:
                out += "sources:\n" + "".join(
                    f"  - title: {_scalar(s.get('title', ''))}\n    url: {_scalar(s['url'])}\n" for s in val
                )
        else:
            out += f"{key}: {_scalar(val)}\n"
    return out
