"""Module 3: Deep Research pane."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, Checkbox, DataTable, Label, RichLog, TextArea

from services.vbi_service import vbi_service


class ResearchPane(Vertical):
    """Deep Research Engine with local RAG citations and DOCX export."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("Deep Research (100% Offline Local RAG + Qwen)", classes="section-title")
            yield TextArea(
                "How should a college E-Cell structure corporate sponsorships and measure sponsor ROI?",
                id="res-question",
            )
            with Horizontal(classes="btn-row"):
                yield Checkbox("Export DOCX Report", value=True, id="res-export-docx")
                yield Button("Run Deep Research", id="res-run-btn", variant="success")
                yield Button("Refresh History", id="res-hist-btn", variant="default")
            yield RichLog(id="res-log", wrap=True, markup=True)

        with Vertical(classes="panel-card"):
            yield Label("Research History", classes="section-title")
            yield DataTable(id="res-history-table")

    def on_mount(self) -> None:
        table = self.query_one("#res-history-table", DataTable)
        table.add_columns("ID", "Question", "Output Path", "Created")
        self.refresh_history()

    def refresh_history(self) -> None:
        table = self.query_one("#res-history-table", DataTable)
        table.clear()
        for r in vbi_service.list_research_history()[:25]:
            table.add_row(
                str(r.get("id", ""))[:10],
                str(r.get("question", ""))[:44],
                str(r.get("output_path", "")),
                str(r.get("created_at", ""))[:19],
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "res-hist-btn":
            self.refresh_history()
            return
        if event.button.id == "res-run-btn":
            q = self.query_one("#res-question", TextArea).text.strip()
            if not q:
                self.app.notify("Enter a research question.", severity="warning")
                return
            export_docx = self.query_one("#res-export-docx", Checkbox).value
            log = self.query_one("#res-log", RichLog)
            log.clear()
            log.write("[bold #38bdf8]Decomposing question and querying local Knowledge Vault...[/]")

            def _done(res):
                log.clear()
                log.write(f"[bold #22c55e]Research Complete[/] | DOCX: {res.get('output_path', 'None')}\n")
                log.write(res.get("report_markdown", ""))
                self.refresh_history()

            self.app.run_bg_task(
                "Deep Research",
                lambda: vbi_service.run_research(q, export_docx=export_docx),
                _done,
                log_widget=log,
            )
