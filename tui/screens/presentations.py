"""AI Presentation Creator, Conversational Editor, PowerPoint MCP, and Local Template Library."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Input,
    Label,
    RichLog,
    Select,
    Static,
    TextArea,
)

from services.vbi_service import vbi_service


class PresentationsPane(Vertical):
    """Module 1: AI Presentation Creator + PowerPoint MCP + Conversational Editor + Quality Audit."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("AI Presentation Creator (Local Qwen + PowerPoint MCP)", classes="section-title")
            yield Static("Checking PowerPoint MCP status...", id="pres-mcp-banner", classes="muted")
            yield TextArea(
                "Create a 7-slide investor pitch deck for a campus circular-economy startup with unit economics and 90-day roadmap.",
                id="pres-prompt",
            )
            with Horizontal(classes="row"):
                yield Select(
                    [("Microsoft PowerPoint MCP (Desktop)", "powerpoint_mcp"), ("Python PPTX Engine (Offline)", "python_pptx")],
                    value="powerpoint_mcp",
                    id="pres-engine",
                )
                yield Input(placeholder="Optional Template ID (leave blank for auto-match)", id="pres-template-id")
            with Horizontal(classes="btn-row"):
                yield Checkbox("Use Knowledge Vault", value=True, id="pres-use-vault")
                yield Button("Generate Presentation", id="pres-create-btn", variant="success")
                yield Button("Retry Saved Spec", id="pres-retry-btn", variant="default")
                yield Button("Open Last PPTX in PowerPoint", id="pres-open-btn", variant="primary")
                yield Button("Inspect Visually", id="pres-inspect-btn", variant="default")

        with Vertical(classes="panel-card"):
            yield Label("Conversational PowerPoint Editor & Redesign", classes="section-title")
            with Horizontal(classes="row"):
                yield Input(placeholder="Saved spec_path (auto-filled after creation)", id="pres-spec-path")
                yield Input(placeholder="Last PPTX path (auto-filled after creation)", id="pres-pptx-path")
            yield Input(
                placeholder="Edit instruction (e.g., 'Make the palette dark navy with gold accents and add a competitive matrix slide')",
                id="pres-edit-instruction",
            )
            with Horizontal(classes="row"):
                yield Input(placeholder="Optional palette override (e.g. dark navy gold)", id="pres-palette-desc")
                yield Input(placeholder="Optional typography override (e.g. modern sans)", id="pres-typo-desc")
            with Horizontal(classes="btn-row"):
                yield Button("Apply Conversational Edit", id="pres-edit-btn", variant="primary")
                yield Button("Load Design Options", id="pres-design-btn", variant="default")
            yield RichLog(id="pres-log", wrap=True, markup=True)

    def on_mount(self) -> None:
        self.refresh_mcp_status()

    def refresh_mcp_status(self) -> None:
        try:
            st = vbi_service.get_ppt_mcp_status()
            ready = st.get("ready", False)
            msg = st.get("message") or st.get("error") or ("PowerPoint MCP connected" if ready else "Check macOS Automation permissions")
            color = "#22c55e" if ready else "#f59e0b"
            self.query_one("#pres-mcp-banner", Static).update(
                f"PowerPoint MCP: [bold {color}]{'READY' if ready else 'LIMITED'}[/] — {msg}"
            )
        except Exception as exc:
            self.query_one("#pres-mcp-banner", Static).update(f"PowerPoint MCP check error: {exc}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        log = self.query_one("#pres-log", RichLog)

        if bid == "pres-create-btn":
            prompt = self.query_one("#pres-prompt", TextArea).text.strip()
            if not prompt:
                self.app.notify("Enter a presentation prompt.", severity="warning")
                return
            engine = str(self.query_one("#pres-engine", Select).value or "powerpoint_mcp")
            tpl = self.query_one("#pres-template-id", Input).value.strip() or None
            use_vault = self.query_one("#pres-use-vault", Checkbox).value
            log.clear()
            log.write("[bold #38bdf8]Planning, designing, and rendering presentation...[/]")

            def _work():
                return vbi_service.create_presentation(prompt, render_engine=engine, use_vault=use_vault, template_id=tpl)

            def _done(res):
                log.clear()
                pptx_p = res.get("filepath") or res.get("pptx_path") or ""
                pdf_p = res.get("pdf_filepath") or res.get("pdf_path") or ""
                if res.get("spec_path"):
                    self.query_one("#pres-spec-path", Input).value = str(res["spec_path"])
                if pptx_p:
                    self.query_one("#pres-pptx-path", Input).value = str(pptx_p)
                log.write(f"[bold #22c55e]Presentation Created[/]")
                log.write(f"Title: {res.get('title', '')}")
                log.write(f"Engine: {res.get('render_engine', engine)}")
                log.write(f"PPTX: {pptx_p}")
                log.write(f"PDF: {pdf_p}")
                log.write(f"Spec: {res.get('spec_path', '')}")

            self.app.run_bg_task("Create Presentation", _work, _done, log_widget=log)

        elif bid == "pres-retry-btn":
            spec = self.query_one("#pres-spec-path", Input).value.strip()
            if not spec:
                self.app.notify("Enter or generate a spec_path first.", severity="warning")
                return
            engine = str(self.query_one("#pres-engine", Select).value or "powerpoint_mcp")
            self.app.run_bg_task(
                "Retry Presentation",
                lambda: vbi_service.retry_presentation(spec, render_engine=engine),
                lambda res: log.write(f"[bold #22c55e]Retry Complete:[/] {res.get('pptx_path', res)}"),
                log_widget=log,
            )

        elif bid == "pres-open-btn":
            pptx = self.query_one("#pres-pptx-path", Input).value.strip()
            if not pptx:
                self.app.notify("No PPTX path specified.", severity="warning")
                return
            self.app.run_bg_task(
                "Open in PowerPoint",
                lambda: vbi_service.open_presentation(pptx),
                lambda res: log.write(f"[bold #22c55e]Opened in PowerPoint:[/] {res}"),
                log_widget=log,
            )

        elif bid == "pres-inspect-btn":
            pptx = self.query_one("#pres-pptx-path", Input).value.strip()
            if not pptx:
                self.app.notify("No PPTX path specified.", severity="warning")
                return
            self.app.run_bg_task(
                "Visual Inspection",
                lambda: vbi_service.inspect_deck_visually(pptx),
                lambda res: log.write(f"[bold #38bdf8]Visual Inspection:[/] {res}"),
                log_widget=log,
            )

        elif bid == "pres-edit-btn":
            spec = self.query_one("#pres-spec-path", Input).value.strip()
            instr = self.query_one("#pres-edit-instruction", Input).value.strip()
            if not spec or not instr:
                self.app.notify("Provide both spec_path and edit instruction.", severity="warning")
                return
            pal = self.query_one("#pres-palette-desc", Input).value.strip() or None
            typo = self.query_one("#pres-typo-desc", Input).value.strip() or None
            self.app.run_bg_task(
                "Conversational Edit",
                lambda: vbi_service.edit_presentation(spec, instr, palette_desc=pal, typography_desc=typo),
                lambda res: log.write(f"[bold #22c55e]Edit Applied:[/] PPTX={res.get('filepath') or res.get('pptx_path', '')} | Summary={res.get('summary', '')}"),
                log_widget=log,
            )

        elif bid == "pres-design-btn":
            opts = vbi_service.get_design_options()
            log.clear()
            log.write(
                f"[bold #22c55e]Design Intelligence:[/]\n"
                f"Palettes: {len(opts['palettes'])} | Typography Presets: {len(opts['typography'])} | "
                f"Visual Styles: {len(opts['styles'])} | Saved Presets: {len(opts['saved_presets'])}\n"
                f"Universe Stats: {opts['universe_stats']}"
            )


class TemplatesPane(Vertical):
    """Module 2: Local Template Library & Design Universe Browser."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("Local Template Library (100% Offline Catalog)", classes="section-title")
            with Horizontal(classes="row"):
                yield Input(placeholder="Search templates (e.g., consulting, dark, pitch)...", id="tpl-search")
                yield Input(placeholder="Category filter (optional)", id="tpl-category")
            with Horizontal(classes="btn-row"):
                yield Button("Search Templates", id="tpl-search-btn", variant="primary")
                yield Button("Show All", id="tpl-all-btn", variant="default")
            yield DataTable(id="tpl-table")

        with Vertical(classes="panel-card"):
            yield Label("Import Local Template (.pptx / .potx / .thmx)", classes="section-title")
            yield Input(placeholder="Absolute path to local .pptx/.potx/.thmx file...", id="tpl-import-path")
            yield Button("Import Template", id="tpl-import-btn", variant="success")
            yield RichLog(id="tpl-log", wrap=True, markup=True)

    def on_mount(self) -> None:
        table = self.query_one("#tpl-table", DataTable)
        table.add_columns("ID", "Name", "Category", "Source", "Slides")
        self.load_templates()

    def load_templates(self, category: str | None = None, search: str | None = None) -> None:
        try:
            items = vbi_service.list_templates(category=category or None, search=search or None)
            table = self.query_one("#tpl-table", DataTable)
            table.clear()
            for t in items[:60]:
                table.add_row(
                    str(t.get("id", "")),
                    str(t.get("name", ""))[:36],
                    str(t.get("category", "")),
                    str(t.get("source", "")),
                    str(t.get("slide_count", "")),
                )
            self.query_one("#tpl-log", RichLog).write(f"Loaded {len(items)} templates.")
        except Exception as exc:
            self.app.notify(f"Template load error: {exc}", severity="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "tpl-search-btn":
            q = self.query_one("#tpl-search", Input).value.strip()
            c = self.query_one("#tpl-category", Input).value.strip()
            self.load_templates(category=c or None, search=q or None)
        elif bid == "tpl-all-btn":
            self.query_one("#tpl-search", Input).value = ""
            self.query_one("#tpl-category", Input).value = ""
            self.load_templates()
        elif bid == "tpl-import-btn":
            path = self.query_one("#tpl-import-path", Input).value.strip()
            if not path:
                self.app.notify("Enter a local template file path.", severity="warning")
                return
            log = self.query_one("#tpl-log", RichLog)
            self.app.run_bg_task(
                "Import Template",
                lambda: vbi_service.import_template_file(path),
                lambda res: (log.write(f"[bold #22c55e]Imported:[/] {res}"), self.load_templates()),
                log_widget=log,
            )
