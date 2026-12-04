"""Modules 9 & 10: MLX Training Lab, Model & System Settings, and Diagnostics."""
from __future__ import annotations

import json
from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, DataTable, Input, Label, RichLog, Select, Static

from services.vbi_service import vbi_service
from tui.widgets import ConfirmModal


class TrainingPane(Vertical):
    """Module 9: MLX Training Lab."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("MLX LoRA Training Lab (Local Apple Silicon Fine-Tuning)", classes="section-title")
            with Horizontal(classes="row"):
                yield Input(value="vbi_business_starter", placeholder="Dataset Name", id="tr-dataset")
                yield Input(value="60", placeholder="Iterations", id="tr-iters")
                yield Input(value="8", placeholder="LoRA Layers", id="tr-layers")
            with Horizontal(classes="btn-row"):
                yield Button("Prepare Starter Business Dataset", id="tr-prep-btn", variant="primary")
                yield Button("Run MLX LoRA Training", id="tr-run-btn", variant="warning")
                yield Button("Refresh Adapters & Runs", id="tr-refresh-btn", variant="default")
            yield DataTable(id="tr-table")
            yield RichLog(id="tr-log", wrap=True, markup=True)

    def on_mount(self) -> None:
        table = self.query_one("#tr-table", DataTable)
        table.add_columns("Run / Adapter", "Dataset", "Status", "Created / Path")
        self.refresh_training()

    def refresh_training(self) -> None:
        st = vbi_service.list_training_status()
        table = self.query_one("#tr-table", DataTable)
        table.clear()
        for a in st.get("adapters", []):
            table.add_row(str(a.get("name", a)), "-", "Adapter", str(a.get("path", "")))
        for r in st.get("runs", [])[:15]:
            table.add_row(str(r.get("id", ""))[:10], str(r.get("dataset_name", "")), str(r.get("status", "")), str(r.get("created_at", ""))[:19])

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        log = self.query_one("#tr-log", RichLog)
        if bid == "tr-refresh-btn":
            self.refresh_training()
        elif bid == "tr-prep-btn":
            self.app.run_bg_task(
                "Prepare Training Dataset",
                vbi_service.prepare_starter_dataset,
                lambda res: (log.clear(), log.write(json.dumps(res, indent=2)), self.refresh_training()),
                log_widget=log,
            )
        elif bid == "tr-run-btn":
            ds = self.query_one("#tr-dataset", Input).value.strip() or "vbi_business_starter"
            try:
                iters = int(self.query_one("#tr-iters", Input).value or 60)
                layers = int(self.query_one("#tr-layers", Input).value or 8)
            except ValueError as exc:
                self.app.notify(f"Invalid integer: {exc}", severity="error")
                return

            def _confirm(ok: bool | None) -> None:
                if not ok:
                    return
                self.app.run_bg_task(
                    "MLX LoRA Training",
                    lambda: vbi_service.run_training(ds, iters=iters, lora_layers=layers),
                    lambda res: (log.clear(), log.write(json.dumps(res, indent=2)), self.refresh_training()),
                    log_widget=log,
                )

            self.app.push_screen(
                ConfirmModal("Start MLX LoRA Training", f"Run {iters} iterations on '{ds}' ({layers} layers)?"),
                _confirm,
            )


class SettingsPane(Vertical):
    """Module 10: Model & System Settings and Diagnostics."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("Model & System Settings (100% Offline)", classes="section-title")
            yield Select([("qwen3:8b", "qwen3:8b")], value="qwen3:8b", id="set-model-select")
            with Horizontal(classes="btn-row"):
                yield Button("Set Active Model", id="set-save-model", variant="success")
                yield Button("Unload Running Models (Free RAM)", id="set-unload-btn", variant="warning")
                yield Button("Run Full Diagnostics", id="set-diag-btn", variant="primary")
            yield Static("", id="set-diag-summary", classes="muted")
            yield RichLog(id="set-log", wrap=True, markup=True)

    def on_mount(self) -> None:
        self.refresh_diagnostics()

    def refresh_diagnostics(self) -> None:
        st = vbi_service.get_system_status()
        models = st.get("available_models") or ["qwen3:8b"]
        opts = [(m, m) for m in models]
        sel = self.query_one("#set-model-select", Select)
        sel.set_options(opts)
        if st.get("active_model") in models:
            sel.value = st["active_model"]
        self.query_one("#set-diag-summary", Static).update(
            f"Active Model: [bold #22c55e]{st['active_model']}[/] | Running: {st['running_models']}\n"
            f"Ollama Ready: {st['ollama_ok']} | PowerPoint MCP Ready: {st['ppt_mcp'].get('ready', False)}"
        )
        log = self.query_one("#set-log", RichLog)
        log.clear()
        log.write(json.dumps(st, indent=2, default=str))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "set-diag-btn":
            self.refresh_diagnostics()
        elif bid == "set-save-model":
            m = str(self.query_one("#set-model-select", Select).value or "qwen3:8b")
            vbi_service.set_active_model(m)
            self.app.notify(f"Active model set to {m}", severity="information")
            self.app.refresh_status_bar()
            self.refresh_diagnostics()
        elif bid == "set-unload-btn":
            def _confirm(ok: bool | None) -> None:
                if not ok:
                    return
                vbi_service.unload_all_models()
                self.app.notify("Unloaded all running Ollama models.", severity="information")
                self.app.refresh_status_bar()
                self.refresh_diagnostics()

            self.app.push_screen(
                ConfirmModal("Unload Models", "Unload all currently loaded Ollama models from unified memory?"),
                _confirm,
            )
