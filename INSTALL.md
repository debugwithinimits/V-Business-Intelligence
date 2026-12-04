# Installing V-Business Intelligence on macOS

## Supported Platforms

- **Apple Silicon Macs (`arm64`)**: Tested and supported (Terminal.app, iTerm2, `zsh` / `bash`).
- **Intel Macs (`x86_64`)**: **Untested.** Not advertised as supported. (`mlx-lm` requires Apple Silicon.)
- **Windows / Linux**: Not supported in this macOS-only distribution.

## Prerequisites

- macOS on Apple Silicon (`arm64`), 16 GB unified memory recommended, at least 5 GB free disk space (more if downloading local Qwen models).
- `git` (Xcode Command Line Tools).
- **Ollama** (optional during install; `./install.sh` checks for it and asks before installing or pulling `qwen3:8b`).
- **Microsoft PowerPoint for Mac** (optional; requires a separately licensed installation for live desktop PowerPoint MCP control. Built-in `python-pptx` generation works without Microsoft Office).

## Installation

```bash
git clone <YOUR_GITHUB_REPO_URL>
cd V-Business-Intelligence
./install.sh
```

What `./install.sh` does:
1. Detects macOS version, CPU architecture, RAM, and free disk space.
2. Checks/provisions Python 3.11 and creates an isolated `.venv`.
3. Installs pinned Python dependencies.
4. Migrates any existing repo-local databases into `~/Library/Application Support/VBI/` (after creating a backup in `backups/`).
5. Checks Ollama and asks before installing Ollama or downloading `qwen3:8b`.
6. Detects Microsoft PowerPoint for Mac and optional PowerPoint MCP without modifying existing MCP configs.
7. Installs the global `vbi` launcher at `~/.local/bin/vbi` and safely adds `~/.local/bin` to `~/.zshrc`.
8. Runs `vbi doctor`.

## Global Commands

Open a new **Terminal.app** or **iTerm2** window:

- `vbi` — Launch VBI Terminal Edition
- `vbi web` — Launch the fallback browser interface (`http://127.0.0.1:8000`)
- `vbi doctor` — Run system, Ollama, PowerPoint, and database diagnostics
- `vbi version` — Show version, commit, and install paths
- `vbi setup` — Re-run `./install.sh`
- `vbi update` — Back up databases, safely pull updates (refuses if uncommitted tracked changes exist), update dependencies, and run diagnostics
- `vbi uninstall` — Remove `~/.local/bin/vbi` while preserving all user data in `~/Library/Application Support/VBI/`
