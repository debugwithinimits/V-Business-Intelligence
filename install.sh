#!/usr/bin/env bash
set -euo pipefail

# V-Business Intelligence — macOS-Only Installer
# Supports Apple Silicon (arm64) primary & checks Intel (x86_64) compatibility.

ASSUME_YES=0
for arg in "$@"; do
  case "$arg" in
    --yes|-y|--non-interactive) ASSUME_YES=1 ;;
  esac
done

ask_confirm() {
  local prompt="$1"
  if [[ "$ASSUME_YES" -eq 1 ]]; then
    return 1
  fi
  read -r -p "$prompt [y/N]: " ans
  [[ "$ans" =~ ^[Yy]([Ee][Ss])?$ ]]
}

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "ERROR: V-Business Intelligence Terminal Edition is a macOS-only distribution."
  exit 1
fi

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
ARCH="$(uname -m)"
MACOS_VER="$(sw_vers -productVersion)"
RAM_GB=$(( $(sysctl -n hw.memsize) / 1024 / 1024 / 1024 ))
FREE_DISK_GB="$(df -g "$HOME" | awk 'NR==2 {print $4}')"
DATA_DIR="${VBI_DATA_DIR:-$HOME/Library/Application Support/VBI}"
LAUNCHER_DIR="$HOME/.local/bin"
LAUNCHER_PATH="$LAUNCHER_DIR/vbi"

echo "=== V-Business Intelligence — macOS Installer ==="
echo "Architecture : $ARCH"
echo "macOS Version: $MACOS_VER"
echo "Memory       : ${RAM_GB} GB"
echo "Free Disk    : ${FREE_DISK_GB} GB"
echo "Repo Dir     : $REPO_DIR"
echo "User Data Dir: $DATA_DIR"

if [[ "$ARCH" != "arm64" ]]; then
  echo "WARNING: Intel ($ARCH) detected. MLX fine-tuning (mlx-lm) requires Apple Silicon (arm64) and will be skipped."
fi

if [[ "${FREE_DISK_GB:-0}" -lt 5 ]]; then
  echo "WARNING: Less than 5 GB free disk space detected (${FREE_DISK_GB} GB)."
fi

# 1. Python 3.11 check
PYTHON_BIN=""
for candidate in python3.11 /opt/homebrew/bin/python3.11 /usr/local/bin/python3.11; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v "$candidate")"
    break
  fi
done

if [[ -z "$PYTHON_BIN" ]] && [[ -x "$REPO_DIR/.venv/bin/python" ]]; then
  PYTHON_BIN="$REPO_DIR/.venv/bin/python"
fi

if [[ -z "$PYTHON_BIN" ]]; then
  echo "Python 3.11 not found."
  if command -v uv >/dev/null 2>&1; then
    echo "Using uv to provision Python 3.11..."
    uv python install 3.11
  elif command -v brew >/dev/null 2>&1; then
    if ask_confirm "Install Python 3.11 via Homebrew?"; then
      brew install python@3.11
      PYTHON_BIN="$(command -v python3.11 || echo /opt/homebrew/bin/python3.11)"
    else
      echo "ERROR: Python 3.11 is required. Install via 'brew install python@3.11' or 'uv python install 3.11'."
      exit 1
    fi
  else
    echo "ERROR: Python 3.11 is required."
    exit 1
  fi
fi

# 2. Isolated Virtual Environment
if [[ ! -x "$REPO_DIR/.venv/bin/python" ]]; then
  echo "Creating isolated virtual environment at $REPO_DIR/.venv..."
  if command -v uv >/dev/null 2>&1; then
    uv venv "$REPO_DIR/.venv" --python 3.11
  else
    "$PYTHON_BIN" -m venv "$REPO_DIR/.venv"
  fi
fi

VENV_PY="$REPO_DIR/.venv/bin/python"
echo "Using Python: $($VENV_PY --version)"

# 3. Install Dependencies
echo "Installing Python dependencies..."
if [[ "$ARCH" == "arm64" ]]; then
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$VENV_PY" -r "$REPO_DIR/requirements.txt"
  else
    "$VENV_PY" -m pip install -r "$REPO_DIR/requirements.txt"
  fi
else
  TMP_REQ="$(mktemp)"
  grep -v "^mlx-lm" "$REPO_DIR/requirements.txt" > "$TMP_REQ"
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$VENV_PY" -r "$TMP_REQ"
  else
    "$VENV_PY" -m pip install -r "$TMP_REQ"
  fi
  rm -f "$TMP_REQ"
fi

# 4. Safe, Idempotent User-Data Migration & Backup
VBI_REPO_DIR="$REPO_DIR" VBI_DATA_DIR="$DATA_DIR" PYTHONPATH="$REPO_DIR${PYTHONPATH:+:$PYTHONPATH}" \
  "$VENV_PY" -m tui.cli migrate

# 5. Ollama Detection, Bounded Cold-Start Readiness & Optional Model Pull
if command -v ollama >/dev/null 2>&1; then
  echo "Ollama detected: $(command -v ollama)"
  if ! curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Starting local Ollama daemon..."
    nohup ollama serve >/tmp/vbi_ollama.log 2>&1 &
  fi
  OLLAMA_CHECK_JSON="$(PYTHONPATH="$REPO_DIR${PYTHONPATH:+:$PYTHONPATH}" "$VENV_PY" -m tui.cli check-ollama)"
  OLLAMA_STATUS="$("$VENV_PY" -c "import json,sys; print(json.loads(sys.argv[1])['status'])" "$OLLAMA_CHECK_JSON")"
  if [[ "$OLLAMA_STATUS" == "ready_with_qwen" ]]; then
    echo "Local Qwen3 model detected."
  elif [[ "$OLLAMA_STATUS" == "startup_timeout" ]]; then
    echo "WARNING: Ollama daemon did not respond within timeout; skipping model download to avoid duplicate pulls."
  else
    echo "Ollama is responsive, but no local qwen3 model was found."
    if ask_confirm "Download local qwen3:8b (~5 GB) via Ollama now?"; then
      ollama pull qwen3:8b
    else
      echo "Skipping model download. Run 'ollama pull qwen3:8b' later."
    fi
  fi
else
  echo "Ollama not found."
  if command -v brew >/dev/null 2>&1 && ask_confirm "Install Ollama via Homebrew?"; then
    brew install ollama
  else
    echo "Install Ollama from https://ollama.com/download/mac when ready."
  fi
fi

# 6. PowerPoint & PowerPoint MCP Detection (Read-only, never modifies existing MCP config)
if [[ -d "/Applications/Microsoft PowerPoint.app" ]]; then
  echo "Microsoft PowerPoint for Mac: Detected (/Applications/Microsoft PowerPoint.app)"
else
  echo "Microsoft PowerPoint for Mac: Not found (python_pptx offline fallback remains available)."
fi

if [[ -x "$REPO_DIR/.venv_ppt_mcp/bin/python" ]]; then
  echo "PowerPoint MCP (.venv_ppt_mcp): Detected."
else
  echo "PowerPoint MCP (.venv_ppt_mcp): Not present (optional; python_pptx fallback works out of the box)."
fi

echo "macOS Permissions Note: For live PowerPoint desktop control, grant Automation (System Settings -> Privacy & Security -> Automation -> Microsoft PowerPoint) and Full Disk Access if prompted."

# 7. Global `vbi` Launcher Installation
mkdir -p "$LAUNCHER_DIR"
cat > "$LAUNCHER_PATH" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export VBI_REPO_DIR="$REPO_DIR"
export VBI_DATA_DIR="\${VBI_DATA_DIR:-$DATA_DIR}"
export PYTHONPATH="$REPO_DIR\${PYTHONPATH:+:\$PYTHONPATH}"
export VBI_OFFLINE_ONLY=1
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
exec "$VENV_PY" -m tui.cli "\$@"
EOF
chmod +x "$LAUNCHER_PATH"

# Safe PATH update for zsh and bash
PATH_LINE='export PATH="$HOME/.local/bin:$PATH"'
for rc in "$HOME/.zshrc" "$HOME/.bash_profile"; do
  if [[ -f "$rc" ]] || [[ "$rc" == "$HOME/.zshrc" ]]; then
    touch "$rc"
    if ! grep -Fq '.local/bin' "$rc"; then
      printf '\n# Added by V-Business Intelligence installer\n%s\n' "$PATH_LINE" >> "$rc"
      echo "Added ~/.local/bin to PATH in $rc"
    fi
  fi
done

# 8. Write Installation Manifest
cat > "$DATA_DIR/manifest.json" <<EOF
{
  "app": "V-Business Intelligence Terminal Edition",
  "version": "1.0.0",
  "arch": "$ARCH",
  "macos_version": "$MACOS_VER",
  "repo_dir": "$REPO_DIR",
  "data_dir": "$DATA_DIR",
  "python": "$VENV_PY",
  "launcher": "$LAUNCHER_PATH",
  "installed_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
}
EOF

echo ""
echo "Running final diagnostics..."
"$LAUNCHER_PATH" doctor

echo ""
echo "Installation complete! Open a new Terminal.app or iTerm2 window and run: vbi"
