# Changelog

## 1.0.0 — 2026-12-04

### Added
- **VBI Terminal Edition**: Full interactive Textual TUI (`tui/`) with dark theme, keyboard shortcuts, async task execution, confirmation modals, and parity across all 10 VBI modules + Executive Dashboard.
- **Shared Service Layer**: `services/vbi_service.py` unifying TUI and existing engines without duplicating logic.
- **NEC Command Center**: 8-module competition suite inside NEC Battle Mode (Case Battle & Surprise Twists, E-Cell Ops Simulator, Historical-Practice Competition Arena, 15–20 Member Team Intelligence with persistent role rotation, Judge Simulator, multi-round Finals Simulator with restriction transparency, Provenance-tagged NEC Vault, Performance Dashboard).
- **macOS Distribution**: `./install.sh`, global `~/.local/bin/vbi` CLI (`vbi`, `vbi web`, `vbi doctor`, `vbi setup`, `vbi version`, `vbi update`, `vbi uninstall`), `~/Library/Application Support/VBI/` user-data separation, idempotent pre-backed migration, and bounded Ollama cold-start readiness checks.
- **Fallback Web UI**: Preserved FastAPI + browser interface (`vbi web`).
