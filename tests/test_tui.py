"""End-to-end Textual TUI, service layer, persistence, error-recovery, and async task tests."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
import pytest
from textual.widgets import ContentSwitcher, Input, Label, RichLog, TabbedContent

import nec.storage as nec_storage
from services.vbi_service import vbi_service
from tui.app import NAV_ITEMS, VBITerminalApp
from tui.widgets import HelpModal


@pytest.mark.asyncio
async def test_tui_startup_and_screen_navigation() -> None:
    app = VBITerminalApp()
    async with app.run_test(size=(120, 44)) as pilot:
        switcher = app.query_one("#content-switcher", ContentSwitcher)
        assert switcher.current == "pane-dashboard"

        # Navigate all 11 panes via keyboard shortcuts
        key_map = [
            ("2", "pane-presentations"),
            ("3", "pane-templates"),
            ("4", "pane-research"),
            ("5", "pane-finance"),
            ("6", "pane-startup"),
            ("7", "pane-vault"),
            ("8", "pane-nec-battle"),
            ("9", "pane-nec-cc"),
            ("0", "pane-training"),
            ("s", "pane-settings"),
            ("1", "pane-dashboard"),
        ]
        for key, expected_pane in key_map:
            await pilot.press(key)
            assert switcher.current == expected_pane

        # Navigate via sidebar button click
        await pilot.click("#nav-9")
        assert switcher.current == "pane-nec-cc"

        # Help modal opens and closes cleanly
        await pilot.press("question_mark")
        assert isinstance(app.screen, HelpModal)
        await pilot.press("escape")
        assert not isinstance(app.screen, HelpModal)


@pytest.mark.asyncio
async def test_tui_error_recovery_and_async_task() -> None:
    app = VBITerminalApp()
    async with app.run_test(size=(120, 44)) as pilot:
        # 1. Error recovery: invalid numeric input in Finance does not crash app
        await pilot.press("5")
        app.query_one("#fin-months", Input).value = "not-a-number"
        btn = app.query_one("#fin-run-btn")
        btn.scroll_visible(animate=False)
        await pilot.pause(0.05)
        await pilot.click("#fin-run-btn")
        assert app.is_running

        # 2. Long-running async task test via run_bg_task
        done_flag = []

        def _slow_work():
            time.sleep(0.15)
            return {"ok": True}

        log = app.query_one("#dash-ask-log", RichLog)
        app.run_bg_task("Test Async Job", _slow_work, lambda res: done_flag.append(res), log_widget=log)
        await pilot.pause(0.35)
        assert done_flag == [{"ok": True}]
        assert app.query_one("#task-indicator", Label).render().plain == ""


@pytest.mark.asyncio
async def test_tui_nec_persistence_isolated(tmp_path: Path, monkeypatch) -> None:
    test_db = tmp_path / "tui_nec_test.db"
    monkeypatch.setattr(nec_storage, "_db_path", lambda: test_db)
    nec_storage.init_nec_db()

    app = VBITerminalApp()
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.press("9")
        app.query_one("#cc-tabs", TabbedContent).active = "cc-tab-team"
        await pilot.pause(0.05)
        await pilot.click("#cc-team-seed")
        await pilot.click("#cc-team-rotate")
        await pilot.pause(0.1)
        status_text = app.query_one("#cc-team-status", Label).render().plain
        assert "18 members" in status_text
        assert "Rotation Step 1" in status_text


def test_service_layer_integration_and_presentation_workflow() -> None:
    st = vbi_service.get_system_status()
    assert st["offline_mode"] is True
    assert "ppt_mcp" in st

    tpls = vbi_service.list_templates()
    assert len(tpls) > 0

    opts = vbi_service.get_design_options()
    assert len(opts["palettes"]) > 0
    assert len(opts["typography"]) > 0

    fin = vbi_service.run_financial_model({"business_name": "TUI Service Check", "months": 6}, export_xlsx=False)
    assert fin["model"]["summary"]["total_revenue"] > 0

    hits = vbi_service.search_vault("unit economics", top_k=3)
    assert len(hits) > 0


def test_existing_databases_preserved() -> None:
    root = Path("/Users/parteekjoon/V-Business-Intelligence")
    vbi_con = sqlite3.connect(root / "database" / "vbi.db")
    docs_count = vbi_con.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    wf_count = vbi_con.execute("SELECT COUNT(*) FROM nec_workflows").fetchone()[0]
    vbi_con.close()
    assert docs_count >= 47
    assert wf_count >= 29

    nec_con = sqlite3.connect(root / "database" / "nec_command_center.db")
    mem_count = nec_con.execute("SELECT COUNT(*) FROM nec_members").fetchone()[0]
    nec_con.close()
    assert mem_count >= 18


@pytest.mark.asyncio
async def test_tui_terminal_resizing() -> None:
    app = VBITerminalApp()
    async with app.run_test(size=(120, 44)) as pilot:
        await pilot.resize_terminal(80, 24)
        await pilot.pause(0.05)
        await pilot.resize_terminal(140, 48)
        await pilot.pause(0.05)
        assert app.is_running


def test_vbi_cli_version_and_doctor() -> None:
    from tui.cli import main as cli_main

    assert cli_main(["version"]) == 0
    assert cli_main(["doctor"]) == 0
