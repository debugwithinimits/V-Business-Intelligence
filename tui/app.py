"""V-Business Intelligence Terminal Edition — Main Textual Application."""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Optional

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, ContentSwitcher, Footer, Header, Label, RichLog, Static

from core.resource_manager import apply_offline_environment
from services.vbi_service import vbi_service
from tui.screens.dashboard import DashboardPane
from tui.screens.finance import FinancePane
from tui.screens.nec import NecBattlePane, NecCommandCenterPane
from tui.screens.presentations import PresentationsPane, TemplatesPane
from tui.screens.research import ResearchPane
from tui.screens.startup import StartupPane
from tui.screens.training_settings import SettingsPane, TrainingPane
from tui.screens.vault import VaultPane
from tui.widgets import HelpModal


NAV_ITEMS = [
    ("pane-dashboard", "1. Dashboard", "nav-1"),
    ("pane-presentations", "2. AI Presentations", "nav-2"),
    ("pane-templates", "3. Template Library", "nav-3"),
    ("pane-research", "4. Deep Research", "nav-4"),
    ("pane-finance", "5. Financial Studio", "nav-5"),
    ("pane-startup", "6. Startup Lab", "nav-6"),
    ("pane-vault", "7. Knowledge Vault", "nav-7"),
    ("pane-nec-battle", "8. NEC Battle Mode", "nav-8"),
    ("pane-nec-cc", "9. NEC Command Center", "nav-9"),
    ("pane-training", "0. MLX Training Lab", "nav-0"),
    ("pane-settings", "s. Settings & Diag", "nav-s"),
]


class VBITerminalApp(App[None]):
    """Offline-first V-Business Intelligence Textual TUI."""

    TITLE = "V-Business Intelligence — Terminal Edition (Offline)"
    CSS_PATH = "styles.tcss"

    BINDINGS = [
        Binding("1", "nav('pane-dashboard')", "Dashboard", show=False),
        Binding("2", "nav('pane-presentations')", "Presentations", show=False),
        Binding("3", "nav('pane-templates')", "Templates", show=False),
        Binding("4", "nav('pane-research')", "Research", show=False),
        Binding("5", "nav('pane-finance')", "Finance", show=False),
        Binding("6", "nav('pane-startup')", "Startup", show=False),
        Binding("7", "nav('pane-vault')", "Vault", show=False),
        Binding("8", "nav('pane-nec-battle')", "NEC Battle", show=False),
        Binding("9", "nav('pane-nec-cc')", "NEC CmdCtr", show=False),
        Binding("0", "nav('pane-training')", "Training", show=False),
        Binding("s", "nav('pane-settings')", "Settings", show=False),
        Binding("r", "refresh_all", "Refresh"),
        Binding("question_mark", "show_help", "Help"),
        Binding("q", "quit_gracefully", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self._active_tasks = 0

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="status-strip"):
            yield Static("Initializing offline environment...", id="status-text")
            yield Label("", id="task-indicator")
        with Horizontal(id="main-layout"):
            with Vertical(id="sidebar"):
                yield Label("MODULES", classes="nav-title")
                for idx, (pane_id, label, btn_id) in enumerate(NAV_ITEMS):
                    classes = "nav-btn -active" if idx == 0 else "nav-btn"
                    yield Button(label, id=btn_id, classes=classes)
            with ContentSwitcher(initial="pane-dashboard", id="content-switcher"):
                yield DashboardPane(id="pane-dashboard")
                yield PresentationsPane(id="pane-presentations")
                yield TemplatesPane(id="pane-templates")
                yield ResearchPane(id="pane-research")
                yield FinancePane(id="pane-finance")
                yield StartupPane(id="pane-startup")
                yield VaultPane(id="pane-vault")
                yield NecBattlePane(id="pane-nec-battle")
                yield NecCommandCenterPane(id="pane-nec-cc")
                yield TrainingPane(id="pane-training")
                yield SettingsPane(id="pane-settings")
        yield Footer()

    def on_mount(self) -> None:
        apply_offline_environment()
        self.refresh_status_bar()

    def refresh_status_bar(self) -> None:
        try:
            st = vbi_service.get_system_status()
            res = st["resources"]
            ppt = st["ppt_mcp"]
            ollama_txt = f"Ollama:READY ({st['active_model']})" if st["ollama_ok"] else "Ollama:OFFLINE"
            ppt_txt = "PPT-MCP:READY" if ppt.get("ready") else "PPT-MCP:LIMITED"
            self.query_one("#status-text", Static).update(
                f"OFFLINE | {ollama_txt} | {ppt_txt} | RAM Free: {res.get('ram_available_gb', '?')}GB | Vault: {st['vault_docs_count']} docs"
            )
        except Exception as exc:
            self.query_one("#status-text", Static).update(f"Status error: {exc}")

    def switch_pane(self, pane_id: str) -> None:
        self.query_one("#content-switcher", ContentSwitcher).current = pane_id
        for pid, _, btn_id in NAV_ITEMS:
            btn = self.query_one(f"#{btn_id}", Button)
            if pid == pane_id:
                btn.add_class("-active")
            else:
                btn.remove_class("-active")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        for pane_id, _, btn_id in NAV_ITEMS:
            if bid == btn_id:
                self.switch_pane(pane_id)
                return

    def action_nav(self, pane_id: str) -> None:
        self.switch_pane(pane_id)

    def action_refresh_all(self) -> None:
        self.refresh_status_bar()
        self.query_one("#pane-dashboard", DashboardPane).refresh_dashboard()
        self.notify("Refreshed status & dashboard.", severity="information")

    def action_show_help(self) -> None:
        self.push_screen(HelpModal())

    def action_quit_gracefully(self) -> None:
        self.exit()

    def _update_task_badge(self) -> None:
        ind = self.query_one("#task-indicator", Label)
        ind.update(f"Running ({self._active_tasks})..." if self._active_tasks > 0 else "")

    @work(exclusive=False)
    async def run_bg_task(
        self,
        task_name: str,
        work_fn: Callable[[], Any],
        on_success: Callable[[Any], Any],
        log_widget: Optional[RichLog] = None,
    ) -> None:
        self._active_tasks += 1
        self._update_task_badge()
        try:
            result = await asyncio.to_thread(work_fn)
            on_success(result)
            self.notify(f"{task_name} completed.", severity="information")
        except Exception as exc:
            err_msg = f"{task_name} failed: {exc}"
            self.notify(err_msg, severity="error")
            if log_widget is not None:
                log_widget.write(f"[bold #ef4444]Error:[/] {exc}")
        finally:
            self._active_tasks = max(0, self._active_tasks - 1)
            self._update_task_badge()
            self.refresh_status_bar()


def main() -> None:
    VBITerminalApp().run()


if __name__ == "__main__":
    main()
