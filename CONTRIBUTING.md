# Contributing to V-Business Intelligence

## Development Setup (macOS Apple Silicon)

```bash
git clone <YOUR_GITHUB_REPO_URL>
cd V-Business-Intelligence
./install.sh
```

## Running Tests

- **Deterministic & API suite** (fast, no slow LLM calls):
  ```bash
  .venv/bin/pytest -v -m "not slow_llm" tests/
  ```
- **Real-Qwen integration suite** (requires running local Ollama with `qwen3:4b`):
  ```bash
  .venv/bin/pytest -v -m slow_llm tests/
  ```

## Guidelines

- Keep all runtime features 100% offline-first (no cloud AI APIs or external telemetry).
- Never commit databases (`*.db`), generated outputs, model weights, `.env` secrets, or virtual environments.
- Preserve existing user data in `~/Library/Application Support/VBI/` across upgrades.
