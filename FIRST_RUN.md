# First Run Guide

1. **Launch VBI** in Terminal.app or iTerm2:
   ```bash
   vbi
   ```
2. **Navigate Modules** using number keys (`1`–`9`, `0`, `s`) or clicking the sidebar:
   - `1`: Executive Dashboard & Quick Offline Ask
   - `2`: AI Presentations
   - `3`: Template Library
   - `4`: Deep Research
   - `5`: Financial Studio
   - `6`: Startup Lab
   - `7`: Knowledge Vault
   - `8`: NEC Battle Mode
   - `9`: NEC Command Center
   - `0`: MLX Training Lab
   - `s`: Settings & Diagnostics
   - `?`: Keyboard Shortcuts Help
   - `q`: Quit gracefully
3. **Ask Your First Question** (`1. Dashboard`):
   - Type a business question in **Quick Offline Ask** and click **Ask Local Qwen**.
4. **Create Your First Presentation** (`2. AI Presentations`):
   - Enter a natural-language prompt (e.g., *"Create a 6-slide investor pitch deck for a campus EV startup"*).
   - Select **Python PPTX Engine (Offline)** (or **Microsoft PowerPoint MCP** if PowerPoint + `.venv_ppt_mcp` are configured).
   - Click **Generate Presentation** — VBI writes PPTX, PDF, and a saved `spec_path`.
5. **Edit Conversationally**:
   - Enter an instruction (e.g., *"Make the palette dark navy with gold accents"*) and click **Apply Conversational Edit**.
6. **Find Your Work Later**:
   - All generated files and databases persist in `~/Library/Application Support/VBI/` across restarts.
