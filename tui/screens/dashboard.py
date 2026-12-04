"""Main Dashboard + Quick Offline Ask + Recent Outputs pane."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, Checkbox, DataTable, Input, Label, RichLog, Static

from services.vbi_service import vbi_service


class DashboardPane(Vertical):
    """Overview dashboard, quick offline Q&A, and recent generated files."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("V-Business Intelligence — Offline Executive Dashboard", classes="section-title")
            yield Static("Loading system summary...", id="dash-summary", classes="muted")
            with Horizontal(classes="btn-row"):
                yield Button("Refresh Dashboard", id="dash-refresh-btn", variant="primary")
                yield Button("Open AI Presentations", id="dash-go-pres", variant="default")
                yield Button("Open NEC Command Center", id="dash-go-nec", variant="default")

        with Vertical(classes="panel-card"):
            yield Label("Quick Offline Ask (Local Qwen + Knowledge Vault)", classes="section-title")
            yield Input(placeholder="Ask a strategy, finance, or NEC question...", id="dash-ask-input")
            with Horizontal(classes="btn-row"):
                yield Checkbox("Use Knowledge Vault (Local RAG)", value=True, id="dash-use-vault")
                yield Button("Ask Local Qwen", id="dash-ask-btn", variant="success")
            yield RichLog(id="dash-ask-log", wrap=True, markup=True)

        with Vertical(classes="panel-card"):
            yield Label("Recent Generated Outputs (PPTX / PDF / XLSX / DOCX / MD)", classes="section-title")
            yield DataTable(id="dash-outputs-table")

    def on_mount(self) -> None:
        table = self.query_one("#dash-outputs-table", DataTable)
        table.add_columns("Type", "Filename", "Path", "Created")
        self.refresh_dashboard()

    def refresh_dashboard(self) -> None:
        try:
            st = vbi_service.get_system_status()
            res = st["resources"]
            ppt = st["ppt_mcp"]
            summary = (
                f"Offline Mode: [bold #22c55e]ACTIVE[/]  |  "
                f"Ollama: [{'#22c55e' if st['ollama_ok'] else '#ef4444'}]{'READY' if st['ollama_ok'] else 'OFFLINE'}[/] "
                f"(Active: {st['active_model']})  |  "
                f"PowerPoint MCP: [{'#22c55e' if ppt.get('ready') else '#f59e0b'}]{'READY' if ppt.get('ready') else 'CHECK'}[/]\n"
                f"RAM Free: {res.get('ram_available_gb', '?')} GB / {res.get('ram_total_gb', '?')} GB  |  "
                f"Vault Docs: {st['vault_docs_count']}  |  Generated Files: {st['outputs_count']}"
            )
            self.query_one("#dash-summary", Static).update(summary)

            table = self.query_one("#dash-outputs-table", DataTable)
            table.clear()
            for item in vbi_service.list_outputs(limit=25):
                table.add_row(
                    str(item.get("file_type", "")),
                    str(item.get("filename", "")),
                    str(item.get("filepath", "")),
                    str(item.get("created_at", ""))[:19],
                )
        except Exception as exc:
            self.app.notify(f"Dashboard refresh error: {exc}", severity="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "dash-refresh-btn":
            self.refresh_dashboard()
        elif bid == "dash-go-pres":
            self.app.switch_pane("pane-presentations")
        elif bid == "dash-go-nec":
            self.app.switch_pane("pane-nec-cc")
        elif bid == "dash-ask-btn":
            q = self.query_one("#dash-ask-input", Input).value.strip()
            if not q:
                self.app.notify("Enter a question first.", severity="warning")
                return
            use_vault = self.query_one("#dash-use-vault", Checkbox).value
            log = self.query_one("#dash-ask-log", RichLog)
            log.clear()
            log.write(f"[bold #38bdf8]Running local Qwen inference...[/]")

            def _work():
                return vbi_service.ask_quick(q, use_vault=use_vault)

            def _done(res):
                log.clear()
                log.write(f"[bold #22c55e]Model:[/] {res['model']}\n")
                log.write(res["response"])
                if res.get("citations"):
                    log.write("\n[bold #f59e0b]Local Citations:[/]")
                    for c in res["citations"]:
                        log.write(f"  - [{c['filename']}, p.{c['page_number']}] (score {c['score']:.3f})")

            self.app.run_bg_task("Quick Ask (Ollama)", _work, _done, log_widget=log)
