"""Generate the static web app (docs/index.html) from the catalog.

The catalog is embedded directly in the HTML, so the page works both on
GitHub Pages and when opened from disk (double-click docs/index.html).
"""

from __future__ import annotations

import json
from pathlib import Path

from .catalog import REPO_ROOT, Catalog, public_setting
from .export import DEFAULT_BASE_PRESET, H2D_VARIANT_COUNT, PER_EXTRUDER_KEYS, PRESET_VERSION

TEMPLATE = Path(__file__).resolve().parent / "templates" / "index.html"
DOCS_DIR = REPO_ROOT / "docs"
PLACEHOLDER = "/*__CATALOG_DATA__*/null"


def catalog_payload(catalog: Catalog) -> dict:
    return {
        "categories": catalog.categories,
        "tags": catalog.tags,
        "settings": [public_setting(s) for s in catalog.settings],
        "export": {
            "basePreset": DEFAULT_BASE_PRESET,
            "version": PRESET_VERSION,
            "variantCount": H2D_VARIANT_COUNT,
            "perExtruderKeys": sorted(PER_EXTRUDER_KEYS),
        },
    }


def render(catalog: Catalog) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    if PLACEHOLDER not in template:
        raise RuntimeError(f"placeholder {PLACEHOLDER} missing from {TEMPLATE}")
    data = json.dumps(catalog_payload(catalog), ensure_ascii=False, sort_keys=True)
    # Never let catalog text close the <script> element.
    data = data.replace("</", "<\\/")
    return template.replace(PLACEHOLDER, data)


def build(catalog: Catalog, out_dir: Path = DOCS_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    files = {
        out_dir / "index.html": render(catalog),
        out_dir / "catalog.json": json.dumps(catalog_payload(catalog), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        out_dir / ".nojekyll": "",
    }
    for path, content in files.items():
        # newline="\n" keeps output identical on Windows, so CI can compare it.
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        written.append(path)
    return written


def is_up_to_date(catalog: Catalog, out_dir: Path = DOCS_DIR) -> bool:
    index = out_dir / "index.html"
    return index.exists() and index.read_text(encoding="utf-8") == render(catalog)
