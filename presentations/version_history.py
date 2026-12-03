"""Local Presentation Version History, Undo, Redo & Snapshot Restoration."""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


def _manifest_path(run_dir: Path) -> Path:
    return run_dir / "versions" / "manifest.json"


def _load_manifest(run_dir: Path) -> Dict[str, Any]:
    mp = _manifest_path(run_dir)
    if mp.exists():
        return json.loads(mp.read_text(encoding="utf-8"))
    return {"current_index": -1, "versions": []}


def _save_manifest(run_dir: Path, data: Dict[str, Any]) -> None:
    mp = _manifest_path(run_dir)
    mp.parent.mkdir(parents=True, exist_ok=True)
    mp.write_text(json.dumps(data, indent=2), encoding="utf-8")


def snapshot_version(
    run_dir: Path,
    spec: Dict[str, Any],
    pptx_path: Path,
    pdf_path: Optional[Path] = None,
    note: str = "Snapshot",
) -> Dict[str, Any]:
    """Save a full local snapshot (spec + PPTX + PDF) before or after an edit."""
    manifest = _load_manifest(run_dir)
    cur = manifest["current_index"]
    # Truncate redo branch if we branched from an undone state (never delete version 1 / index 0)
    if cur >= 0 and cur < len(manifest["versions"]) - 1:
        manifest["versions"] = manifest["versions"][: cur + 1]

    vnum = (manifest["versions"][-1]["version"] + 1) if manifest["versions"] else 1
    vdir = run_dir / "versions" / f"v{vnum:03d}"
    vdir.mkdir(parents=True, exist_ok=True)

    spec_snap = vdir / "spec.json"
    spec_snap.write_text(json.dumps(spec, indent=2), encoding="utf-8")

    pptx_snap = vdir / pptx_path.name
    if pptx_path.exists():
        shutil.copy2(pptx_path, pptx_snap)

    pdf_snap = None
    if pdf_path and pdf_path.exists():
        pdf_snap = vdir / pdf_path.name
        shutil.copy2(pdf_path, pdf_snap)

    entry = {
        "version": vnum,
        "note": note,
        "created_at": datetime.now().isoformat(),
        "spec_path": str(spec_snap),
        "pptx_path": str(pptx_snap) if pptx_snap.exists() else None,
        "pdf_path": str(pdf_snap) if pdf_snap and pdf_snap.exists() else None,
        "slide_count": len(spec.get("slides", [])),
    }
    manifest["versions"].append(entry)
    manifest["current_index"] = len(manifest["versions"]) - 1
    _save_manifest(run_dir, manifest)
    return entry


def list_versions(run_dir: Path) -> Dict[str, Any]:
    return _load_manifest(run_dir)


def _apply_snapshot(run_dir: Path, entry: Dict[str, Any], active_pptx: Path, active_pdf: Optional[Path]) -> Dict[str, Any]:
    spec_snap = Path(entry["spec_path"])
    if spec_snap.exists():
        shutil.copy2(spec_snap, run_dir / "plan_and_report.json")
    if entry.get("pptx_path") and Path(entry["pptx_path"]).exists():
        shutil.copy2(entry["pptx_path"], active_pptx)
    if active_pdf and entry.get("pdf_path") and Path(entry["pdf_path"]).exists():
        shutil.copy2(entry["pdf_path"], active_pdf)
    return json.loads((run_dir / "plan_and_report.json").read_text(encoding="utf-8"))


def undo_version(run_dir: Path, active_pptx: Path, active_pdf: Optional[Path] = None) -> Dict[str, Any]:
    manifest = _load_manifest(run_dir)
    cur = manifest["current_index"]
    if cur <= 0:
        raise ValueError("Already at the earliest presentation version (cannot undo further).")
    new_idx = cur - 1
    entry = manifest["versions"][new_idx]
    spec = _apply_snapshot(run_dir, entry, active_pptx, active_pdf)
    manifest["current_index"] = new_idx
    _save_manifest(run_dir, manifest)
    return {"version": entry["version"], "note": entry["note"], "spec": spec, "manifest": manifest}


def redo_version(run_dir: Path, active_pptx: Path, active_pdf: Optional[Path] = None) -> Dict[str, Any]:
    manifest = _load_manifest(run_dir)
    cur = manifest["current_index"]
    if cur < 0 or cur >= len(manifest["versions"]) - 1:
        raise ValueError("Already at the latest presentation version (nothing to redo).")
    new_idx = cur + 1
    entry = manifest["versions"][new_idx]
    spec = _apply_snapshot(run_dir, entry, active_pptx, active_pdf)
    manifest["current_index"] = new_idx
    _save_manifest(run_dir, manifest)
    return {"version": entry["version"], "note": entry["note"], "spec": spec, "manifest": manifest}


def restore_version(run_dir: Path, version_num: int, active_pptx: Path, active_pdf: Optional[Path] = None) -> Dict[str, Any]:
    manifest = _load_manifest(run_dir)
    for idx, entry in enumerate(manifest["versions"]):
        if entry["version"] == version_num:
            spec = _apply_snapshot(run_dir, entry, active_pptx, active_pdf)
            manifest["current_index"] = idx
            _save_manifest(run_dir, manifest)
            return {"version": entry["version"], "note": entry["note"], "spec": spec, "manifest": manifest}
    raise FileNotFoundError(f"Version v{version_num:03d} not found.")
