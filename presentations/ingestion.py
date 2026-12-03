"""External & user template ingestion pipeline with strict license & attribution enforcement."""
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pptx import Presentation

from core.config import settings
from presentations.template_universe import THEMES, THEME_BY_ID, ThemeSpec


SUPPORTED_TEMPLATE_FORMATS = {".pptx", ".potx", ".svg", ".png", ".json"}

PERMISSIVE_LICENSES = {
    "MIT",
    "APACHE-2.0",
    "BSD-2-CLAUSE",
    "BSD-3-CLAUSE",
    "CC0",
    "CC-BY-4.0",
    "CC-BY-SA-4.0",
    "PUBLIC DOMAIN",
    "USER-OWNED",
}

RESTRICTED_LICENSES = {
    "PROPRIETARY",
    "ALL RIGHTS RESERVED",
    "UNKNOWN",
    "RESTRICTED",
    "COMMERCIAL-ONLY",
    "CC-BY-NC",
    "CC-BY-ND",
}

USER_TEMPLATES_DIR = settings.BASE_DIR / "presentations" / "user_templates"
MANIFEST_PATH = USER_TEMPLATES_DIR / "manifest.json"


class LicenseRejectionError(ValueError):
    """Raised when an external asset has a restricted, unclear, or non-redistributable license."""


def _load_manifest() -> List[Dict[str, Any]]:
    if not MANIFEST_PATH.exists():
        return []
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_manifest(records: List[Dict[str, Any]]) -> None:
    USER_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(records, indent=2), encoding="utf-8")


def validate_asset_license(
    license_name: str,
    allows_modification: bool,
    allows_redistribution: bool,
    allows_commercial: bool,
    is_bundled: bool = True,
    user_owned: bool = False,
) -> tuple[bool, str]:
    norm = (license_name or "").strip().upper()
    if not norm or norm in RESTRICTED_LICENSES:
        return False, f"Rejected: license '{license_name or 'empty'}' is restricted or unclear."

    if is_bundled:
        if not allows_redistribution:
            return False, "Rejected from bundled library: redistribution is not permitted."
        if not allows_modification:
            return False, "Rejected from bundled library: modification is not permitted."
        if not allows_commercial:
            return False, "Rejected from bundled library: commercial use is not permitted."
        if norm not in PERMISSIVE_LICENSES:
            return False, f"Rejected from bundled library: '{license_name}' is not an approved open license."
    else:
        # User-imported template must have explicit ownership or permissive license
        if not user_owned and norm not in PERMISSIVE_LICENSES:
            return False, f"Rejected: user import requires explicit user ownership or an approved license (got '{license_name}')."

    return True, "Approved"


def ingest_template_asset(
    filepath: Path,
    title: str,
    source: str,
    url: str,
    author: str,
    license_name: str,
    attribution: str = "",
    allows_modification: bool = True,
    allows_redistribution: bool = True,
    allows_commercial: bool = True,
    is_bundled: bool = False,
    user_owned: bool = False,
) -> Dict[str, Any]:
    """Validate license, inspect asset, and ingest PPTX/POTX/SVG/PNG/JSON into user_templates."""
    if not filepath.exists():
        raise FileNotFoundError(f"Asset file not found: {filepath}")

    ext = filepath.suffix.lower()
    if ext not in SUPPORTED_TEMPLATE_FORMATS:
        raise ValueError(f"Unsupported template format '{ext}'. Supported: {sorted(SUPPORTED_TEMPLATE_FORMATS)}")

    ok, msg = validate_asset_license(
        license_name=license_name,
        allows_modification=allows_modification,
        allows_redistribution=allows_redistribution,
        allows_commercial=allows_commercial,
        is_bundled=is_bundled,
        user_owned=user_owned,
    )
    if not ok:
        raise LicenseRejectionError(msg)

    USER_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    asset_id = f"ext_{uuid.uuid4().hex[:8]}"
    dest = USER_TEMPLATES_DIR / f"{asset_id}{ext}"
    shutil.copy2(filepath, dest)

    metadata_extra: Dict[str, Any] = {}
    if ext in (".pptx", ".potx"):
        prs = Presentation(str(dest))
        metadata_extra["slide_count"] = len(prs.slides)
        metadata_extra["layout_names"] = [l.name for l in prs.slide_layouts]
    elif ext == ".json":
        design = json.loads(dest.read_text(encoding="utf-8"))
        metadata_extra["keys"] = list(design.keys())
        # Register as a live theme if it provides palette keys
        if {"id", "name", "bg_hex", "primary_hex"}.issubset(design.keys()):
            theme = ThemeSpec(
                id=design["id"],
                name=design["name"],
                category=design.get("category", "Corporate and executive presentations"),
                visual_system=design.get("visual_system", "Imported JSON Theme"),
                bg_hex=design["bg_hex"],
                surface_hex=design.get("surface_hex", design["bg_hex"]),
                primary_hex=design["primary_hex"],
                accent_hex=design.get("accent_hex", design["primary_hex"]),
                text_hex=design.get("text_hex", "#F8FAFC"),
                muted_hex=design.get("muted_hex", "#94A3B8"),
                title_font=design.get("title_font", "Arial"),
                body_font=design.get("body_font", "Arial"),
                cover_style=design.get("cover_style", "left_bar"),
                header_style=design.get("header_style", "underline"),
                is_dark=bool(design.get("is_dark", True)),
                formality=design.get("formality", "modern"),
                chart_palette=tuple(design.get("chart_palette", [design["primary_hex"], design.get("accent_hex", "#F59E0B")])),
            )
            if theme.id not in THEME_BY_ID:
                THEMES.append(theme)
                THEME_BY_ID[theme.id] = theme

    record = {
        "id": asset_id,
        "title": title,
        "format": ext.lstrip("."),
        "filepath": str(dest),
        "source": source,
        "url": url,
        "author": author,
        "license": license_name,
        "attribution": attribution or f"{title} by {author} ({license_name})",
        "date_imported": datetime.now(timezone.utc).isoformat(),
        "allows_modification": allows_modification,
        "allows_redistribution": allows_redistribution,
        "allows_commercial": allows_commercial,
        "is_bundled": is_bundled,
        "user_owned": user_owned,
        "extra": metadata_extra,
    }

    manifest = _load_manifest()
    manifest.append(record)
    _save_manifest(manifest)
    return record


def list_ingested_assets() -> List[Dict[str, Any]]:
    return _load_manifest()


def get_required_attributions() -> List[str]:
    return [
        r["attribution"]
        for r in _load_manifest()
        if r.get("attribution") and "CC-BY" in str(r.get("license", "")).upper()
    ]
