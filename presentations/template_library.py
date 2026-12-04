"""Local Template Library: Microsoft Official PPTX/THMX + User Templates + OOXML Parser + Real Thumbnails."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image, ImageDraw
from pptx import Presentation

from core.config import settings
from presentations.color_intelligence import ensure_readable_palette


CACHE_DIR = settings.BASE_DIR / "presentations" / "templates_cache"
MS_OFFICIAL_DIR = CACHE_DIR / "microsoft_official"
THUMBS_DIR = CACHE_DIR / "thumbnails"
CATALOG_PATH = CACHE_DIR / "catalog.json"
USER_TEMPLATES_DIR = settings.BASE_DIR / "presentations" / "user_templates"
OFFICE_THEMES_DIR = Path("/Applications/Microsoft PowerPoint.app/Contents/Resources/Office Themes")

TEMPLATE_CATEGORIES: List[str] = [
    "All Templates",
    "Microsoft Official",
    "Investor Pitch",
    "Startup",
    "Business",
    "Finance",
    "Consulting",
    "Academic",
    "Scientific Research",
    "Technology & AI",
    "Marketing",
    "Education",
    "Corporate",
    "Project Proposals",
    "Annual Reports",
    "Minimal",
    "Creative",
    "User Templates",
]

_A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def extract_ooxml_theme(package_path: Path) -> Dict[str, Any]:
    """Parse real theme colors & fonts from ppt/theme/theme1.xml inside .pptx/.potx/.thmx."""
    colors: Dict[str, str] = {}
    major_font = "Helvetica Neue"
    minor_font = "Helvetica Neue"
    try:
        with zipfile.ZipFile(package_path, "r") as zf:
            theme_names = [n for n in zf.namelist() if n.endswith("theme1.xml")]
            if theme_names:
                root = ET.fromstring(zf.read(theme_names[0]))
                clr_scheme = root.find(f".//{_A_NS}clrScheme")
                if clr_scheme is not None:
                    for child in clr_scheme:
                        tag = child.tag.split("}")[-1]
                        srgb = child.find(f".//{_A_NS}srgbClr")
                        sysclr = child.find(f".//{_A_NS}sysClr")
                        val = None
                        if srgb is not None:
                            val = srgb.attrib.get("val")
                        elif sysclr is not None:
                            val = sysclr.attrib.get("lastClr")
                        if val and len(val) == 6:
                            colors[tag] = f"#{val.upper()}"
                maj = root.find(f".//{_A_NS}majorFont/{_A_NS}latin")
                minf = root.find(f".//{_A_NS}minorFont/{_A_NS}latin")
                if maj is not None and maj.attrib.get("typeface"):
                    major_font = maj.attrib["typeface"]
                if minf is not None and minf.attrib.get("typeface"):
                    minor_font = minf.attrib["typeface"]
    except Exception:
        pass

    palette = ensure_readable_palette({
        "bg_hex": colors.get("lt1", "#FFFFFF"),
        "surface_hex": colors.get("lt2", "#F1F5F9"),
        "primary_hex": colors.get("accent1", "#0F3D6E"),
        "accent_hex": colors.get("accent2", colors.get("accent1", "#0284C7")),
        "text_hex": colors.get("dk1", "#0F172A"),
        "muted_hex": colors.get("dk2", "#475569"),
    })
    return {
        **palette,
        "title_font": major_font,
        "body_font": minor_font,
        "raw_theme_colors": colors,
    }


def inspect_pptx_structure(pptx_path: Path) -> Dict[str, Any]:
    """Inspect Slide Masters, layouts, placeholders, and slide count of a real .pptx/.potx."""
    theme = extract_ooxml_theme(pptx_path)
    layouts: List[Dict[str, Any]] = []
    slide_count = 0
    master_count = 0
    try:
        prs = Presentation(str(pptx_path))
        slide_count = len(prs.slides)
        master_count = len(prs.slide_masters)
        for master in prs.slide_masters:
            for lay in master.slide_layouts:
                phs = [
                    {"idx": ph.placeholder_format.idx, "type": str(ph.placeholder_format.type), "name": ph.name}
                    for ph in lay.placeholders
                ]
                layouts.append({"name": lay.name, "placeholders": phs})
    except Exception:
        pass
    return {
        "slide_count": slide_count,
        "master_count": master_count,
        "layouts_count": len(layouts),
        "layouts": layouts[:25],
        "design": theme,
    }


def _render_thmx_swatch_thumbnail(out_png: Path, title: str, design: Dict[str, Any]) -> None:
    """Render a crisp 480x270 preview card using the extracted .thmx theme colors & title."""
    img = Image.new("RGB", (480, 270), design.get("bg_hex", "#FFFFFF"))
    draw = ImageDraw.Draw(img)
    prim = design.get("primary_hex", "#0F3D6E")
    acc = design.get("accent_hex", "#0284C7")
    surf = design.get("surface_hex", "#F1F5F9")
    fg = design.get("text_hex", "#0F172A")
    draw.rectangle([0, 0, 14, 270], fill=prim)
    draw.rectangle([34, 42, 444, 150], fill=surf, outline=prim, width=2)
    draw.text((52, 68), title[:34], fill=fg)
    draw.text((52, 102), f"Theme: {design.get('title_font', 'Sans')} | {prim}", fill=prim)
    for i, c in enumerate([prim, acc, design.get("muted_hex", "#64748B"), fg]):
        draw.rectangle([34 + i * 54, 178, 78 + i * 54, 222], fill=c)
    img.save(out_png)


def render_template_thumbnail(template_id: str, filepath: Path, design: Dict[str, Any], name: str) -> str:
    """Extract or render a real slide thumbnail PNG for the template."""
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    out_png = THUMBS_DIR / f"{template_id}.png"
    if out_png.exists() and out_png.stat().st_size > 1000:
        return str(out_png)

    suffix = filepath.suffix.lower()
    if suffix in (".pptx", ".potx"):
        # 1) Check embedded OOXML docProps/thumbnail.jpeg first
        try:
            with zipfile.ZipFile(filepath, "r") as zf:
                for cand in ("docProps/thumbnail.jpeg", "docProps/thumbnail.jpg", "docProps/thumbnail.png"):
                    if cand in zf.namelist():
                        raw = zf.read(cand)
                        tmp = THUMBS_DIR / f"{template_id}_raw{Path(cand).suffix}"
                        tmp.write_bytes(raw)
                        with Image.open(tmp) as im:
                            im.convert("RGB").resize((480, 270)).save(out_png)
                        tmp.unlink(missing_ok=True)
                        return str(out_png)
        except Exception:
            pass

        # 2) Render slide 1 via LibreOffice -> PDF -> PNG if soffice is installed
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if soffice and suffix == ".pptx":
            try:
                tmp_dir = THUMBS_DIR / f"_tmp_{template_id}"
                tmp_dir.mkdir(parents=True, exist_ok=True)
                subprocess.run(
                    [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp_dir), str(filepath)],
                    capture_output=True,
                    timeout=35,
                    check=True,
                )
                pdf_p = next(tmp_dir.glob("*.pdf"), None)
                if pdf_p:
                    import fitz  # PyMuPDF
                    doc = fitz.open(str(pdf_p))
                    if len(doc) > 0:
                        pix = doc[0].get_pixmap(matrix=fitz.Matrix(0.75, 0.75))
                        pix.save(str(out_png))
                    doc.close()
                shutil.rmtree(tmp_dir, ignore_errors=True)
                if out_png.exists() and out_png.stat().st_size > 1000:
                    return str(out_png)
            except Exception:
                pass

    _render_thmx_swatch_thumbnail(out_png, name, design)
    return str(out_png)


def build_template_catalog(force_refresh: bool = False) -> List[Dict[str, Any]]:
    """Scan Microsoft Official cached PPTX, local Office .thmx themes, and User Templates."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if CATALOG_PATH.exists() and not force_refresh:
        try:
            cached = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
            if isinstance(cached, list) and cached:
                return cached
        except Exception:
            pass

    entries: List[Dict[str, Any]] = []
    seen_hashes: set[str] = set()

    # 1. Acquired Microsoft Official .pptx templates
    ms_manifest = MS_OFFICIAL_DIR / "manifest.json"
    if ms_manifest.exists():
        for item in json.loads(ms_manifest.read_text(encoding="utf-8")):
            fp = Path(item["filepath"])
            if not fp.exists():
                continue
            fhash = _sha256(fp)
            if fhash in seen_hashes:
                continue
            seen_hashes.add(fhash)
            struct = inspect_pptx_structure(fp)
            thumb = render_template_thumbnail(item["id"], fp, struct["design"], item["name"])
            entries.append({
                "id": item["id"],
                "name": item["name"],
                "category": item.get("category", "Business"),
                "tags": ["Microsoft Official", item.get("category", "Business")],
                "design_style": f"{struct['design'].get('title_font', 'Office')} ({'Dark' if struct['design'].get('is_dark') else 'Light'})",
                "source": item.get("source", "Microsoft Official"),
                "source_url": item.get("source_url"),
                "license": item.get("license", "Microsoft Free Office Template"),
                "offline_available": True,
                "user_owned": False,
                "filepath": str(fp),
                "thumbnail_path": thumb,
                "thumbnail_url": f"/api/presentations/template-thumb/{item['id']}",
                "slide_count": struct["slide_count"],
                "layouts_count": struct["layouts_count"],
                "design": struct["design"],
                "imported_at": item.get("retrieved_at"),
            })

    # 2. Local Official Microsoft PowerPoint .thmx Office Themes
    thmx_cat_map = {
        "Dividend": "Finance",
        "Editorial": "Annual Reports",
        "Circuit": "Technology & AI",
        "Celestial": "Scientific Research",
        "Atlas": "Consulting",
        "Berlin": "Minimal",
        "Integral": "Corporate",
        "Madison": "Academic",
        "Organic": "Education",
        "Vapor Trail": "Creative",
        "Dark Gradient": "Investor Pitch",
        "Quotable": "Startup",
    }
    if OFFICE_THEMES_DIR.exists():
        for tname, cat in thmx_cat_map.items():
            fp = OFFICE_THEMES_DIR / f"{tname}.thmx"
            if not fp.exists():
                continue
            fhash = _sha256(fp)
            if fhash in seen_hashes:
                continue
            seen_hashes.add(fhash)
            tid = f"office_thmx_{tname.lower().replace(' ', '_')}"
            design = extract_ooxml_theme(fp)
            thumb = render_template_thumbnail(tid, fp, design, f"Office {tname}")
            entries.append({
                "id": tid,
                "name": f"Microsoft Office — {tname}",
                "category": cat,
                "tags": ["Microsoft Official", cat],
                "design_style": f"{design.get('title_font', 'Office')} ({'Dark' if design.get('is_dark') else 'Light'})",
                "source": "Microsoft PowerPoint Installed Theme (.thmx)",
                "source_url": "local:///Applications/Microsoft PowerPoint.app",
                "license": "Licensed with installed Microsoft PowerPoint",
                "offline_available": True,
                "user_owned": False,
                "filepath": str(fp),
                "thumbnail_path": thumb,
                "thumbnail_url": f"/api/presentations/template-thumb/{tid}",
                "slide_count": 1,
                "layouts_count": 11,
                "design": design,
                "imported_at": datetime.now().isoformat(),
            })

    # 3. User-Uploaded Templates (.pptx/.potx in user_templates/)
    if USER_TEMPLATES_DIR.exists():
        for fp in sorted(USER_TEMPLATES_DIR.glob("*")):
            if fp.suffix.lower() not in (".pptx", ".potx"):
                continue
            fhash = _sha256(fp)
            if fhash in seen_hashes:
                continue
            seen_hashes.add(fhash)
            tid = f"user_{fp.stem}"
            struct = inspect_pptx_structure(fp)
            thumb = render_template_thumbnail(tid, fp, struct["design"], fp.stem)
            entries.append({
                "id": tid,
                "name": fp.stem.replace("_", " ").title(),
                "category": "User Templates",
                "tags": ["User Templates"],
                "design_style": f"Custom ({struct['design'].get('title_font', 'Sans')})",
                "source": "User Uploaded",
                "source_url": None,
                "license": "User-Owned Template",
                "offline_available": True,
                "user_owned": True,
                "filepath": str(fp),
                "thumbnail_path": thumb,
                "thumbnail_url": f"/api/presentations/template-thumb/{tid}",
                "slide_count": struct["slide_count"],
                "layouts_count": struct["layouts_count"],
                "design": struct["design"],
                "imported_at": datetime.fromtimestamp(fp.stat().st_mtime).isoformat(),
            })

    CATALOG_PATH.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    return entries


def list_templates(
    category: str = "All Templates",
    q: str = "",
    sort_by: str = "name",
    offline_only: bool = False,
) -> List[Dict[str, Any]]:
    items = build_template_catalog(force_refresh=False)
    out: List[Dict[str, Any]] = []
    ql = (q or "").strip().lower()
    for it in items:
        if offline_only and not it.get("offline_available"):
            continue
        if category and category != "All Templates":
            if it.get("category") != category and category not in (it.get("tags") or []):
                continue
        if ql:
            hay = f"{it['name']} {it['category']} {it['design_style']} {it['source']}".lower()
            if ql not in hay:
                continue
        out.append(it)
    if sort_by == "layouts":
        out.sort(key=lambda x: x.get("layouts_count", 0), reverse=True)
    elif sort_by == "recent":
        out.sort(key=lambda x: x.get("imported_at") or "", reverse=True)
    else:
        out.sort(key=lambda x: x.get("name", ""))
    return out


def get_template(template_id: str) -> Optional[Dict[str, Any]]:
    for it in build_template_catalog(force_refresh=False):
        if it["id"] == template_id:
            return it
    return None


def import_user_template(filename: str, raw_bytes: bytes) -> Dict[str, Any]:
    """Safely import a user-uploaded .pptx or .potx template without overwriting existing ones."""
    ext = Path(filename).suffix.lower()
    if ext not in (".pptx", ".potx"):
        raise ValueError("Only .pptx or .potx PowerPoint templates are supported.")
    USER_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in Path(filename).stem)[:40] or "template"
    dest = USER_TEMPLATES_DIR / f"{stem}{ext}"
    if dest.exists():
        dest = USER_TEMPLATES_DIR / f"{stem}_{uuid.uuid4().hex[:4]}{ext}"
    dest.write_bytes(raw_bytes)
    catalog = build_template_catalog(force_refresh=True)
    for it in catalog:
        if Path(it["filepath"]).resolve() == dest.resolve():
            return it
    return {"id": f"user_{dest.stem}", "name": dest.stem, "filepath": str(dest)}
