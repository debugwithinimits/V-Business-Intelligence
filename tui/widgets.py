"""Reusable Textual widgets & modals for VBI Terminal Edition."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.screen import ModalScreen
from textual.widgets import Button, Label, Static


class ConfirmModal(ModalScreen[bool]):
    """Confirmation dialog for heavy or destructive actions."""

    def __init__(self, title: str, message: str) -> None:
        super().__init__()
        self._title = title
        self._message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="modal-box"):
            yield Label(f"[bold #f59e0b]{self._title}[/]", markup=True)
            yield Static(self._message, classes="muted")
            with Horizontal(classes="btn-row"):
                yield Button("Confirm", variant="success", id="confirm-yes")
                yield Button("Cancel", variant="default", id="confirm-no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm-yes")


class HelpModal(ModalScreen[None]):
    """Keyboard shortcuts & offline usage guide modal."""

    def compose(self) -> ComposeResult:
        with Vertical(id="modal-box"):
            yield Label("[bold #22c55e]VBI Terminal Edition — Keyboard Shortcuts[/]", markup=True)
            yield Static(
                "Navigation:\n"
                "  1: Dashboard         2: AI Presentations   3: Template Library\n"
                "  4: Deep Research     5: Financial Studio   6: Startup Lab\n"
                "  7: Knowledge Vault   8: NEC Battle Mode    9: NEC Command Center\n"
                "  0: MLX Training Lab  s: Settings & Diag\n\n"
                "Global:\n"
                "  r: Refresh Status    ?: Help               q: Quit Gracefully\n\n"
                "Offline Guarantee:\n"
                "  All inference runs locally via Ollama (Qwen3) and local PowerPoint MCP.\n"
                "  No cloud APIs or internet access are used.",
                classes="muted",
            )
            with Horizontal(classes="btn-row"):
                yield Button("Close (Esc / Enter)", variant="primary", id="help-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(None)

    def key_escape(self) -> None:
        self.dismiss(None)
