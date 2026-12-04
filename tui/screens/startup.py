"""Module 5: Startup Lab pane."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, DataTable, Label, RichLog, Select, TextArea

from services.vbi_service import vbi_service


class StartupPane(Vertical):
    """Startup Lab with all modules and saved project history."""

    def compose(self) -> ComposeResult:
        modules = vbi_service.list_startup_modules()
        opts = [(f"{v} ({k})" if isinstance(v, str) else f"{v.get('title', k)} ({k})", k) for k, v in modules.items()]
        first_val = opts[0][1] if opts else "ideation"

        with Vertical(classes="panel-card"):
            yield Label("Startup Lab (100% Offline Venture Studio)", classes="section-title")
            yield Select(opts, value=first_val, id="st-module")
            yield TextArea(
                "Campus micro-mobility & e-waste battery swap network for Indian university hostels.",
                id="st-idea",
            )
            with Horizontal(classes="btn-row"):
                yield Button("Run Startup Module", id="st-run-btn", variant="success")
                yield Button("Refresh History", id="st-hist-btn", variant="default")
            yield RichLog(id="st-log", wrap=True, markup=True)

        with Vertical(classes="panel-card"):
            yield Label("Saved Startup Projects", classes="section-title")
            yield DataTable(id="st-table")

    def on_mount(self) -> None:
        table = self.query_one("#st-table", DataTable)
        table.add_columns("ID", "Module", "Idea", "Output Path", "Created")
        self.refresh_history()

    def refresh_history(self) -> None:
        table = self.query_one("#st-table", DataTable)
        table.clear()
        for p in vbi_service.list_startup_projects()[:25]:
            table.add_row(
                str(p.get("id", ""))[:10],
                str(p.get("module", "")),
                str(p.get("idea", ""))[:36],
                str(p.get("output_path", "")),
                str(p.get("created_at", ""))[:19],
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "st-hist-btn":
            self.refresh_history()
            return
        if event.button.id == "st-run-btn":
            mod = str(self.query_one("#st-module", Select).value or "ideation")
            idea = self.query_one("#st-idea", TextArea).text.strip()
            if not idea:
                self.app.notify("Enter a startup idea or business context.", severity="warning")
                return
            log = self.query_one("#st-log", RichLog)
            log.clear()
            log.write(f"[bold #38bdf8]Running Startup Lab module '{mod}' locally...[/]")

            def _done(res):
                log.clear()
                log.write(f"[bold #22c55e]Complete[/] | Saved: {res.get('output_path', '')}\n")
                log.write(res.get("output_markdown", str(res)))
                self.refresh_history()

            self.app.run_bg_task(f"Startup Lab ({mod})", lambda: vbi_service.run_startup_module(mod, idea), _done, log_widget=log)
