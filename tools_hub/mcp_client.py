"""100% Offline Local MCP (Model Context Protocol) discovery & JSON-RPC client."""
import json
import os
import signal
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from core.config import settings
from core.resource_manager import is_local_url

MCP_CONFIG_PATHS = [
    Path.home() / ".gemini" / "config" / "mcp_config.json",
    Path.home() / ".gemini" / "settings.json",
]
MCP_SCHEMA_DIR = Path.home() / ".gemini" / "antigravity-cli" / "mcp"


def _load_raw_mcp_servers() -> Dict[str, Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {}
    for cfg_path in MCP_CONFIG_PATHS:
        if not cfg_path.exists():
            continue
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            servers = data.get("mcpServers") or {}
            if isinstance(servers, dict):
                for name, spec in servers.items():
                    if isinstance(spec, dict) and name not in merged:
                        merged[name] = spec
        except Exception:
            continue
    return merged


def _evaluate_offline_policy(spec: Dict[str, Any]) -> tuple[bool, str, str]:
    """Return (offline_allowed, transport, reason). Blocks all non-loopback HTTP/SSE servers."""
    if spec.get("disabled"):
        return False, "disabled", "Server is disabled in mcp_config.json."
    url = spec.get("url")
    if url:
        if is_local_url(str(url)):
            return True, "http_local", f"Loopback HTTP ({url})"
        return False, "http_remote", f"Blocked in 100% Offline Mode: remote URL ({url})"
    cmd = spec.get("command")
    if cmd:
        return True, "stdio", f"Local stdio ({Path(str(cmd)).name})"
    return False, "unknown", "Missing command or url."


def list_local_mcp_servers() -> List[Dict[str, Any]]:
    """List configured MCP servers with secrets redacted and 100% offline policy applied."""
    servers = _load_raw_mcp_servers()
    out: List[Dict[str, Any]] = []
    for name, spec in sorted(servers.items()):
        allowed, transport, reason = _evaluate_offline_policy(spec)
        schema_dir = MCP_SCHEMA_DIR / name
        cached_tools = []
        if schema_dir.exists():
            cached_tools = sorted(p.stem for p in schema_dir.glob("*.json"))
        out.append({
            "name": name,
            "transport": transport,
            "offline_allowed": allowed,
            "policy_reason": reason,
            "cached_schemas": cached_tools,
        })
    return out


def _sanitized_env(spec_env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Minimal sanitized env for local stdio MCP subprocesses (strips cloud API keys)."""
    env = {
        "PATH": os.environ.get("PATH", "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(Path.home()),
        "NO_PROXY": "*",
        "no_proxy": "*",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "ANONYMIZED_TELEMETRY": "False",
    }
    if isinstance(spec_env, dict):
        for k, v in spec_env.items():
            if isinstance(k, str) and isinstance(v, str):
                env[k] = v
    return env


def _stdio_rpc(spec: Dict[str, Any], method: str, params: Optional[Dict[str, Any]] = None, timeout: float = 15.0) -> Any:
    """Run an ephemeral stdio MCP session: initialize -> initialized -> method."""
    cmd = spec.get("command")
    args = spec.get("args") or []
    if not cmd or not isinstance(args, list):
        raise ValueError("Invalid stdio MCP configuration.")
    full_cmd = [str(cmd)] + [str(a) for a in args]
    # Prevent npx from hitting network if offline
    if Path(str(cmd)).name == "npx" and "--offline" not in full_cmd:
        full_cmd = [str(cmd), "--offline"] + [str(a) for a in args]

    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "V-Business-Intelligence", "version": settings.APP_VERSION},
        }},
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}},
    ]
    stdin_payload = "\n".join(json.dumps(r) for r in reqs) + "\n"

    proc = subprocess.Popen(
        full_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        shell=False,
        env=_sanitized_env(spec.get("env")),
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(input=stdin_payload, timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            proc.kill()
        raise TimeoutError(f"Local MCP server timed out after {timeout}s.")

    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            msg = json.loads(line)
            if msg.get("id") == 2:
                if "error" in msg:
                    raise RuntimeError(str(msg["error"]))
                return msg.get("result", {})
        except json.JSONDecodeError:
            continue
    raise RuntimeError(f"No JSON-RPC response from local MCP server. stderr={stderr[-300:]}")


def _http_local_rpc(spec: Dict[str, Any], method: str, params: Optional[Dict[str, Any]] = None, timeout: float = 15.0) -> Any:
    """Call a loopback-only HTTP MCP endpoint (127.0.0.1 / localhost)."""
    url = str(spec.get("url", ""))
    if not is_local_url(url):
        raise PermissionError(f"Blocked non-local MCP URL '{url}' in 100% Offline Mode.")
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        resp = client.post(url, json=payload, headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise RuntimeError(str(data["error"]))
        return data.get("result", {})


def list_mcp_tools(server_name: str) -> Dict[str, Any]:
    """List tools from an approved local MCP server (with cached schema fallback)."""
    servers = _load_raw_mcp_servers()
    if server_name not in servers:
        raise KeyError(f"MCP server '{server_name}' not found.")
    spec = servers[server_name]
    allowed, transport, reason = _evaluate_offline_policy(spec)
    if not allowed:
        raise PermissionError(reason)

    try:
        if transport == "stdio":
            res = _stdio_rpc(spec, "tools/list")
        else:
            res = _http_local_rpc(spec, "tools/list")
        return {"server": server_name, "transport": transport, "source": "live", "tools": res.get("tools", [])}
    except Exception as exc:
        # Fallback to local cached tool schemas in ~/.gemini/antigravity-cli/mcp/<server>/
        schema_dir = MCP_SCHEMA_DIR / server_name
        cached = []
        if schema_dir.exists():
            for p in sorted(schema_dir.glob("*.json")):
                try:
                    cached.append(json.loads(p.read_text(encoding="utf-8")))
                except Exception:
                    pass
        return {
            "server": server_name,
            "transport": transport,
            "source": "cached_schemas" if cached else "error",
            "warning": str(exc),
            "tools": cached,
        }


def call_mcp_tool(server_name: str, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Execute a tool on an approved local MCP server (100% offline-enforced)."""
    servers = _load_raw_mcp_servers()
    if server_name not in servers:
        raise KeyError(f"MCP server '{server_name}' not found.")
    spec = servers[server_name]
    allowed, transport, reason = _evaluate_offline_policy(spec)
    if not allowed:
        raise PermissionError(reason)

    params = {"name": tool_name, "arguments": arguments or {}}
    if transport == "stdio":
        res = _stdio_rpc(spec, "tools/call", params=params)
    else:
        res = _http_local_rpc(spec, "tools/call", params=params)
    return {"server": server_name, "tool": tool_name, "transport": transport, "result": res}
