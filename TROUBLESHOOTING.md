# Troubleshooting

## `vbi: command not found`
- Open a **new** Terminal.app or iTerm2 window so `~/.zshrc` reloads `export PATH="$HOME/.local/bin:$PATH"`.
- Or run `source ~/.zshrc`.

## Ollama Not Ready / Slow Startup
- Verify Ollama is installed: `which ollama`.
- Start Ollama manually if needed: `ollama serve`.
- Run `vbi doctor` to verify `Ollama Ready: True` and check installed `qwen3` models.
- If no `qwen3` model is installed, run `ollama pull qwen3:8b`.

## Microsoft PowerPoint MCP Permissions on macOS
- Live desktop PowerPoint control requires a separately licensed Microsoft PowerPoint for Mac installation and `.venv_ppt_mcp`.
- Grant macOS permissions when prompted:
  - **System Settings -> Privacy & Security -> Automation**: allow your terminal / VBI to control **Microsoft PowerPoint**.
  - **System Settings -> Privacy & Security -> Full Disk Access**: enable for Terminal.app / iTerm2 if PowerPoint cannot read/write files.
- If PowerPoint MCP is not configured, select **Python PPTX Engine (Offline)** in `2. AI Presentations` — it works completely offline without Microsoft Office.

## `vbi update` Refused Due to Uncommitted Changes
- `vbi update` never overwrites local tracked edits. Run `git status`, then commit or `git stash` your changes before retrying `vbi update`.
