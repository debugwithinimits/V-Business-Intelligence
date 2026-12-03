"""Microsoft PowerPoint MCP (ykuwai/ppt-mcp) persistent manager for VBI."""
import atexit
import json
import os
import select
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from core.config import settings
from core.database import db
from presentations.generator import export_to_pdf
from presentations.slide_engine import render_themed_pptx


PPT_MCP_PYTHON = settings.BASE_DIR / ".venv_ppt_mcp" / "bin" / "python"
PPT_MCP_BIN = settings.BASE_DIR / ".venv_ppt_mcp" / "bin" / "ppt-mcp"
PPT_MCP_DAEMON = settings.BASE_DIR / "presentations" / "ppt_mcp_daemon.py"


class PowerPointMCPError(RuntimeError):
    """Raised when Microsoft PowerPoint or ppt-mcp cannot execute (never silently falls back)."""


def find_powerpoint_app() -> Optional[Path]:
    for candidate in (
        Path("/Applications/Microsoft PowerPoint.app"),
        Path.home() / "Applications" / "Microsoft PowerPoint.app",
    ):
        if candidate.exists():
            return candidate
    return None


def _identify_responsible_app() -> str:
    """Walk parent processes to identify the macOS app whose TCC permissions apply."""
    try:
        pid = os.getpid()
        apps: List[str] = []
        while pid > 1:
            out = subprocess.check_output(
                ["ps", "-o", "ppid=,comm=", "-p", str(pid)],
                text=True,
                timeout=2,
            ).strip()
            if not out:
                break
            parts = out.split(None, 1)
            ppid = int(parts[0])
            comm = parts[1] if len(parts) > 1 else ""
            if ".app/Contents/MacOS/" in comm:
                apps.append(comm.split(".app/")[0] + ".app")
            pid = ppid
        return apps[-1] if apps else "Terminal / Python"
    except Exception:
        return "Terminal / Python"


def check_powerpoint_permissions() -> Dict[str, Any]:
    """Check whether the current host process has macOS Full Disk Access to PowerPoint's container."""
    container_docs = Path.home() / "Library" / "Containers" / "com.microsoft.Powerpoint" / "Data" / "Documents"
    responsible_app = _identify_responsible_app()
    if not container_docs.exists():
        return {
            "full_disk_access": False,
            "container_path": str(container_docs),
            "responsible_app": responsible_app,
            "error": f"PowerPoint container folder does not exist yet ({container_docs}). Launch Microsoft PowerPoint once.",
        }
    probe = container_docs / f".vbi_fda_probe_{uuid.uuid4().hex[:6]}"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return {
            "full_disk_access": True,
            "container_path": str(container_docs),
            "responsible_app": responsible_app,
            "error": None,
        }
    except Exception as exc:
        return {
            "full_disk_access": False,
            "container_path": str(container_docs),
            "responsible_app": responsible_app,
            "error": (
                f"macOS denied access to {container_docs} ({exc}). "
                f"Grant Full Disk Access to '{responsible_app}' in System Settings -> Privacy & Security -> Full Disk Access, "
                "then quit and reopen that app."
            ),
        }


class PowerPointMCPManager:
    """Maintains ONE controlled persistent ppt-mcp subprocess & stdio session per VBI instance."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._tools_count: int = 0
        self._last_error: Optional[str] = None

    def _is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _read_line_timeout(self, timeout: float) -> Optional[str]:
        if not self._proc or not self._proc.stdout:
            return None
        fd = self._proc.stdout.fileno()
        ready, _, _ = select.select([fd], [], [], timeout)
        if not ready:
            raise TimeoutError(f"PowerPoint MCP timed out after {timeout:.0f}s waiting for response.")
        line = self._proc.stdout.readline()
        return line if line else None

    def _terminate_locked(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            finally:
                self._proc = None

    def ensure_started(self, timeout: float = 25.0) -> Dict[str, Any]:
        """Start the single persistent ppt-mcp daemon if not running, or reuse the existing one."""
        with self._lock:
            if self._is_alive() and self._tools_count > 0:
                return {"connected": True, "tools_count": self._tools_count, "pid": self._proc.pid}

            self._terminate_locked()
            if not (PPT_MCP_PYTHON.exists() and PPT_MCP_BIN.exists() and PPT_MCP_DAEMON.exists()):
                self._last_error = "Isolated .venv_ppt_mcp or ppt-mcp executable missing."
                return {"connected": False, "tools_count": 0, "error": self._last_error}

            env = dict(os.environ)
            env.update({
                "PYTHONUNBUFFERED": "1",
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
            })
            try:
                self._proc = subprocess.Popen(
                    [str(PPT_MCP_PYTHON), str(PPT_MCP_DAEMON)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    bufsize=1,
                    env=env,
                )
                line = self._read_line_timeout(timeout)
                if not line:
                    err = self._proc.stderr.read()[-400:] if self._proc.stderr else "MCP daemon exited immediately"
                    self._terminate_locked()
                    self._last_error = err
                    return {"connected": False, "tools_count": 0, "error": err}
                data = json.loads(line)
                if not data.get("ready"):
                    self._terminate_locked()
                    self._last_error = str(data)
                    return {"connected": False, "tools_count": 0, "error": self._last_error}
                self._tools_count = int(data.get("tools_count", 0))
                self._last_error = None
                return {"connected": self._tools_count > 0, "tools_count": self._tools_count, "pid": self._proc.pid}
            except Exception as exc:
                self._terminate_locked()
                self._last_error = str(exc)
                return {"connected": False, "tools_count": 0, "error": self._last_error}

    def send_command(self, cmd: Dict[str, Any], timeout: float = 240.0) -> Dict[str, Any]:
        """Send one JSON command to the persistent MCP session; restart once if it crashed."""
        with self._lock:
            for attempt in range(2):
                if not self._is_alive():
                    # Release & reacquire via internal restart
                    self._terminate_locked()
                    env = dict(os.environ)
                    env.update({"PYTHONUNBUFFERED": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
                    self._proc = subprocess.Popen(
                        [str(PPT_MCP_PYTHON), str(PPT_MCP_DAEMON)],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        bufsize=1,
                        env=env,
                    )
                    ready_line = self._read_line_timeout(25.0)
                    if not ready_line:
                        err = self._proc.stderr.read()[-400:] if self._proc.stderr else "Failed to start MCP daemon"
                        self._terminate_locked()
                        raise PowerPointMCPError(err)
                    ready_data = json.loads(ready_line)
                    self._tools_count = int(ready_data.get("tools_count", 0))

                assert self._proc and self._proc.stdin
                try:
                    self._proc.stdin.write(json.dumps(cmd) + "\n")
                    self._proc.stdin.flush()
                    resp_line = self._read_line_timeout(timeout)
                    if not resp_line:
                        raise RuntimeError("PowerPoint MCP daemon closed stdout unexpectedly.")
                    resp = json.loads(resp_line)
                    return resp
                except (BrokenPipeError, RuntimeError, json.JSONDecodeError, TimeoutError) as exc:
                    self._last_error = str(exc)
                    self._terminate_locked()
                    if attempt == 1:
                        raise PowerPointMCPError(f"PowerPoint MCP communication failed: {exc}") from exc
            raise PowerPointMCPError("PowerPoint MCP communication failed.")

    def ping(self) -> Dict[str, Any]:
        info = self.ensure_started()
        if not info.get("connected"):
            return info
        try:
            res = self.send_command({"action": "ping"}, timeout=10.0)
            if res.get("ok"):
                self._tools_count = int(res.get("tools_count", self._tools_count))
                return {"connected": True, "tools_count": self._tools_count, "pid": self._proc.pid if self._proc else None}
            return {"connected": False, "tools_count": 0, "error": res.get("error")}
        except Exception as exc:
            return {"connected": False, "tools_count": 0, "error": str(exc)}

    def stop(self) -> None:
        with self._lock:
            if self._is_alive() and self._proc and self._proc.stdin:
                try:
                    self._proc.stdin.write(json.dumps({"action": "shutdown"}) + "\n")
                    self._proc.stdin.flush()
                    self._proc.wait(timeout=3)
                except Exception:
                    pass
            self._terminate_locked()


ppt_mcp_manager = PowerPointMCPManager()
atexit.register(ppt_mcp_manager.stop)


def probe_ppt_mcp_status() -> Dict[str, Any]:
    """Check PowerPoint desktop app, persistent ppt-mcp connection, and macOS permissions."""
    pp_app = find_powerpoint_app()
    mcp_bin_ok = PPT_MCP_BIN.exists() and PPT_MCP_PYTHON.exists()
    ping_res = ppt_mcp_manager.ping() if mcp_bin_ok else {"connected": False, "tools_count": 0, "error": "ppt-mcp missing"}
    perms = check_powerpoint_permissions()

    return {
        "powerpoint_installed": pp_app is not None,
        "powerpoint_path": str(pp_app) if pp_app else None,
        "mcp_installed": mcp_bin_ok,
        "mcp_connected": bool(ping_res.get("connected")),
        "mcp_tools_count": int(ping_res.get("tools_count", 0)),
        "mcp_pid": ping_res.get("pid"),
        "mcp_error": ping_res.get("error"),
        "full_disk_access": perms["full_disk_access"],
        "responsible_app": perms["responsible_app"],
        "permission_error": perms["error"],
        "antigravity_mcp_config": str(Path.home() / ".gemini" / "antigravity" / "mcp_config.json"),
        "permission_note": perms["error"] or (
            "macOS Automation & Full Disk Access verified for PowerPoint container."
        ),
    }


def _resolve_output_pptx(filename: Optional[str]) -> Path:
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    if not filename:
        return (settings.OUTPUTS_DIR / f"ppt_mcp_deck_{uuid.uuid4().hex[:6]}.pptx").resolve()
    raw = Path(filename)
    if raw.is_absolute():
        target = raw
    elif str(raw).startswith("outputs/"):
        target = settings.BASE_DIR / raw
    else:
        target = settings.OUTPUTS_DIR / raw
    if target.suffix.lower() != ".pptx":
        target = target.with_suffix(".pptx")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target.resolve()


def _make_download_url(filepath: Path) -> str:
    return f"/api/outputs/download?path={quote(str(filepath.resolve()), safe='')}"


def open_in_powerpoint(filepath: str) -> Dict[str, Any]:
    """Open an existing PPTX inside the installed Microsoft PowerPoint desktop app."""
    target = Path(filepath).resolve()
    if not target.is_relative_to(settings.OUTPUTS_DIR.resolve()) or not target.is_file():
        raise FileNotFoundError(f"PPTX file not found: {filepath}")
    pp_app = find_powerpoint_app()
    if not pp_app:
        raise PowerPointMCPError("Microsoft PowerPoint.app is not installed.")
    proc = subprocess.run(
        ["open", "-a", str(pp_app), str(target)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise PowerPointMCPError(proc.stderr.strip() or "Failed to launch PowerPoint.")
    return {"opened": True, "filepath": str(target)}


def generate_via_powerpoint_mcp(
    deck_spec: Dict[str, Any],
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Create, populate, inspect, save, and export PDF via the persistent PowerPoint MCP session."""
    pp_app = find_powerpoint_app()
    if not pp_app:
        raise PowerPointMCPError(
            "Microsoft PowerPoint.app is not installed on this Mac (/Applications/Microsoft PowerPoint.app missing)."
        )

    out_pptx = _resolve_output_pptx(filename)
    out_pdf = out_pptx.with_suffix(".pdf")

    res = ppt_mcp_manager.send_command(
        {
            "action": "build_deck",
            "payload": {
                "deck_spec": deck_spec,
                "out_pptx": str(out_pptx),
                "out_pdf": str(out_pdf),
            },
        },
        timeout=300.0,
    )
    if not res.get("ok"):
        raise PowerPointMCPError(
            f"PowerPoint MCP execution failed: {res.get('error', 'unknown error')}"
        )

    if not out_pptx.exists() or out_pptx.stat().st_size == 0:
        raise PowerPointMCPError(f"PowerPoint reported save success, but PPTX file is missing or empty: {out_pptx}")

    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=deck_spec.get("title", out_pptx.stem),
        file_type="pptx",
        module="powerpoint_mcp",
        filepath=str(out_pptx),
        size_bytes=out_pptx.stat().st_size,
        validated=True,
    )
    pdf_ready = out_pdf.exists() and out_pdf.stat().st_size > 0
    if pdf_ready:
        db.register_generated_file(
            file_id=str(uuid.uuid4()),
            title=out_pdf.stem,
            file_type="pdf",
            module="powerpoint_mcp",
            filepath=str(out_pdf),
            size_bytes=out_pdf.stat().st_size,
            validated=True,
        )

    return {
        "engine": "powerpoint_mcp",
        "filepath": str(out_pptx),
        "download_url": _make_download_url(out_pptx),
        "size_bytes": out_pptx.stat().st_size,
        "pdf_filepath": str(out_pdf) if pdf_ready else None,
        "pdf_download_url": _make_download_url(out_pdf) if pdf_ready else None,
        "slide_count": len(deck_spec.get("slides", [])),
        "mcp_verification": res,
    }


def _adapt_spec_for_python_pptx(deck_spec: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize AI Creator slide schemas (dict table / multi-series chart) for slide_engine.render_themed_pptx."""
    adapted = dict(deck_spec)
    out_slides: List[Dict[str, Any]] = []
    for s in deck_spec.get("slides", []):
        sl = dict(s)
        tbl = sl.get("table")
        if isinstance(tbl, dict) and tbl.get("headers") and tbl.get("rows"):
            sl["table"] = [tbl["headers"]] + tbl["rows"]
        ch = sl.get("chart")
        if isinstance(ch, dict) and ch.get("categories") and ch.get("series"):
            first_series = ch["series"][0] if ch["series"] else {}
            sl["chart"] = {
                "title": ch.get("title", "Chart"),
                "labels": ch["categories"],
                "values": first_series.get("values", []),
                "unit": first_series.get("name", ""),
            }
        out_slides.append(sl)
    adapted["slides"] = out_slides
    return adapted


def generate_pitch_desk(
    deck_spec: Dict[str, Any],
    mode: str = "powerpoint_mcp",
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Explicit router: never silently falls back to python-pptx when powerpoint_mcp is requested."""
    if mode == "powerpoint_mcp":
        return generate_via_powerpoint_mcp(deck_spec, filename=filename)
    if mode == "python_pptx":
        res = render_themed_pptx(_adapt_spec_for_python_pptx(deck_spec), filename=filename)
        pptx_p = Path(res["filepath"]).resolve()
        if not pptx_p.exists() or pptx_p.stat().st_size == 0:
            raise RuntimeError(f"python-pptx failed to produce output file: {pptx_p}")
        pdf = export_to_pdf(pptx_p)
        pdf_p = Path(pdf["filepath"]).resolve()
        res["engine"] = "python_pptx"
        res["filepath"] = str(pptx_p)
        res["download_url"] = _make_download_url(pptx_p)
        res["pdf_filepath"] = str(pdf_p) if pdf_p.exists() and pdf_p.stat().st_size > 0 else None
        res["pdf_download_url"] = _make_download_url(pdf_p) if res["pdf_filepath"] else None
        return res
    raise ValueError(f"Unsupported Pitch Desk mode '{mode}'. Use 'powerpoint_mcp' or 'python_pptx'.")
