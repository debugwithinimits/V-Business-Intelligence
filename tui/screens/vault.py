"""Module 6: Knowledge Vault pane."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, DataTable, Input, Label, RichLog

from services.vbi_service import vbi_service
from tui.widgets import ConfirmModal


class VaultPane(Vertical):
    """Local Knowledge Vault: hybrid search, document table, file ingestion, reindex."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("Knowledge Vault (100% Offline Hybrid RAG)", classes="section-title")
            with Horizontal(classes="row"):
                yield Input(placeholder="Search local documents (unit economics, sponsorship, NEC)...", id="vault-query")
                yield Input(placeholder="Optional category filter", id="vault-cat")
            with Horizontal(classes="btn-row"):
                yield Button("Search Vault", id="vault-search-btn", variant="primary")
                yield Button("Reindex Knowledge Library", id="vault-reindex-btn", variant="warning")
                yield Button("Refresh Documents", id="vault-refresh-btn", variant="default")
            yield DataTable(id="vault-docs-table")

        with Vertical(classes="panel-card"):
            yield Label("Ingest Local Document (.pdf / .docx / .pptx / .md / .txt / .csv / .xlsx)", classes="section-title")
            with Horizontal(classes="row"):
                yield Input(placeholder="Absolute path to local file...", id="vault-ingest-path")
                yield Input(value="uploaded", placeholder="Category", id="vault-ingest-cat")
            yield Button("Ingest & Index File", id="vault-ingest-btn", variant="success")
            yield RichLog(id="vault-log", wrap=True, markup=True)

    def on_mount(self) -> None:
        table = self.query_one("#vault-docs-table", DataTable)
        table.add_columns("Filename", "Category", "Pages/Chunks", "Created")
        self.refresh_docs()

    def refresh_docs(self) -> None:
        table = self.query_one("#vault-docs-table", DataTable)
        table.clear()
        for d in vbi_service.list_vault_documents()[:60]:
            table.add_row(
                str(d.get("filename", "")),
                str(d.get("category", "")),
                str(d.get("chunk_count", d.get("page_count", ""))),
                str(d.get("created_at", ""))[:19],
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        log = self.query_one("#vault-log", RichLog)

        if bid == "vault-refresh-btn":
            self.refresh_docs()
        elif bid == "vault-search-btn":
            q = self.query_one("#vault-query", Input).value.strip()
            if not q:
                self.app.notify("Enter a search query.", severity="warning")
                return
            cat = self.query_one("#vault-cat", Input).value.strip() or None
            hits = vbi_service.search_vault(q, top_k=6, category=cat)
            log.clear()
            log.write(f"[bold #22c55e]Search Results ({len(hits)} hits):[/]")
            for h in hits:
                log.write(f"\n[bold #38bdf8][{h['filename']}, p.{h['page_number']}] ({h['category']}) score={h['score']:.3f}[/]")
                log.write(h["text"][:320])

        elif bid == "vault-reindex-btn":
            def _confirm(ok: bool | None) -> None:
                if not ok:
                    return
                self.app.run_bg_task(
                    "Reindex Knowledge Vault",
                    vbi_service.reindex_vault,
                    lambda res: (log.write(f"[bold #22c55e]Reindex Complete:[/] {res}"), self.refresh_docs()),
                    log_widget=log,
                )

            self.app.push_screen(
                ConfirmModal("Reindex Knowledge Vault", "Re-scan and index all files in knowledge_library/?"),
                _confirm,
            )

        elif bid == "vault-ingest-btn":
            path = self.query_one("#vault-ingest-path", Input).value.strip()
            cat = self.query_one("#vault-ingest-cat", Input).value.strip() or "uploaded"
            if not path:
                self.app.notify("Enter a file path to ingest.", severity="warning")
                return
            self.app.run_bg_task(
                "Ingest Vault File",
                lambda: vbi_service.ingest_vault_file(path, category=cat),
                lambda res: (log.write(f"[bold #22c55e]Ingested:[/] {res}"), self.refresh_docs()),
                log_widget=log,
            )
