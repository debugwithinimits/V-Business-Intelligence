"""Modules 7 & 8: NEC Battle Mode and Complete NEC Command Center (5 sub-tabs, 8 capabilities)."""
from __future__ import annotations

import json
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
    TabbedContent,
    TabPane,
    TextArea,
)

from services.vbi_service import vbi_service


class NecBattlePane(Vertical):
    """Module 7: NEC Battle Mode (20 cases, 6 modes, countdown timer, 4-stage workflow, quick solve)."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._seconds_left = 1800
        self._timer_running = False
        self._cases: list[dict] = []
        self._active_wf_id: str | None = None

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("NEC Battle Mode — Timed Case & 4-Stage Workflow", classes="section-title")
            with Horizontal(classes="row"):
                yield Label("30:00", id="nec-timer-label")
                yield Button("15m", id="nec-t15", variant="default")
                yield Button("30m", id="nec-t30", variant="default")
                yield Button("60m", id="nec-t60", variant="default")
                yield Button("Start/Pause Timer", id="nec-t-toggle", variant="primary")
            with Horizontal(classes="row"):
                yield Select(
                    [
                        ("Case Solver", "case_solver"),
                        ("Rapid Ideation", "rapid_ideation"),
                        ("Sponsorship Strategist", "sponsorship_strategist"),
                        ("Event Architect", "event_architect"),
                        ("Financial Analyst", "financial_analyst"),
                        ("Timed Practice", "timed_practice"),
                    ],
                    value="case_solver",
                    id="nec-mode",
                )
                yield Select([("-- Custom Challenge --", "")], value="", id="nec-case-select")
            yield Input(placeholder="Challenge Title", id="nec-title")
            yield TextArea(placeholder="Enter NEC challenge prompt or select one of the 20 practice cases...", id="nec-prompt")
            with Horizontal(classes="btn-row"):
                yield Button("New Staged Workflow (Stage 1)", id="nec-wf-new", variant="primary")
                yield Button("Run Stage 2", id="nec-wf-s2", variant="default")
                yield Button("Run Stage 3", id="nec-wf-s3", variant="default")
                yield Button("Run Stage 4", id="nec-wf-s4", variant="default")
                yield Button("Export Workflow Files", id="nec-wf-export", variant="default")
                yield Button("One-Shot Quick Solve", id="nec-quick-solve", variant="success")
            yield RichLog(id="nec-battle-log", wrap=True, markup=True)

    def on_mount(self) -> None:
        self._cases = vbi_service.list_nec_cases()
        opts = [("-- Custom Challenge --", "")] + [
            (f"[{c['recommended_minutes']}m | {c['category']}] {c['title']}", c["id"])
            for c in self._cases
        ]
        self.query_one("#nec-case-select", Select).set_options(opts)
        self.set_interval(1.0, self._tick_timer)

    def _tick_timer(self) -> None:
        if not self._timer_running:
            return
        if self._seconds_left > 0:
            self._seconds_left -= 1
            mins, secs = divmod(self._seconds_left, 60)
            self.query_one("#nec-timer-label", Label).update(f"{mins:02d}:{secs:02d}")
        else:
            self._timer_running = False
            self.app.notify("NEC Battle Timer finished!", severity="warning")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "nec-case-select" and event.value:
            case = next((c for c in self._cases if c["id"] == event.value), None)
            if case:
                self.query_one("#nec-title", Input).value = case["title"]
                self.query_one("#nec-prompt", TextArea).text = case["prompt"]
                self._seconds_left = int(case.get("recommended_minutes", 30)) * 60
                mins, secs = divmod(self._seconds_left, 60)
                self.query_one("#nec-timer-label", Label).update(f"{mins:02d}:{secs:02d}")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        log = self.query_one("#nec-battle-log", RichLog)

        if bid in ("nec-t15", "nec-t30", "nec-t60"):
            mins = 15 if bid == "nec-t15" else (30 if bid == "nec-t30" else 60)
            self._seconds_left = mins * 60
            self._timer_running = False
            self.query_one("#nec-timer-label", Label).update(f"{mins:02d}:00")
        elif bid == "nec-t-toggle":
            self._timer_running = not self._timer_running
        elif bid == "nec-wf-new":
            title = self.query_one("#nec-title", Input).value.strip() or "NEC Competition Challenge"
            prompt = self.query_one("#nec-prompt", TextArea).text.strip()
            mode = str(self.query_one("#nec-mode", Select).value or "case_solver")
            if not prompt:
                self.app.notify("Enter a prompt or select a case first.", severity="warning")
                return

            def _work():
                wf = vbi_service.create_nec_workflow(title, mode, prompt)
                return vbi_service.run_nec_workflow_stage(wf["id"], 1)

            def _done(wf):
                self._active_wf_id = wf["id"]
                log.clear()
                log.write(f"[bold #22c55e]Workflow {wf['id']} — Stage 1 Complete[/]")
                log.write(json.dumps(wf.get("stages", {}).get("1", {}), indent=2))

            self.app.run_bg_task("NEC Stage 1", _work, _done, log_widget=log)

        elif bid in ("nec-wf-s2", "nec-wf-s3", "nec-wf-s4"):
            if not self._active_wf_id:
                self.app.notify("Start a New Staged Workflow first.", severity="warning")
                return
            stage_num = 2 if bid == "nec-wf-s2" else (3 if bid == "nec-wf-s3" else 4)
            self.app.run_bg_task(
                f"NEC Stage {stage_num}",
                lambda: vbi_service.run_nec_workflow_stage(self._active_wf_id, stage_num),
                lambda wf: (log.clear(), log.write(json.dumps(wf.get("stages", {}).get(str(stage_num), wf.get("slides", {})), indent=2))),
                log_widget=log,
            )

        elif bid == "nec-wf-export":
            if not self._active_wf_id:
                self.app.notify("No active workflow to export.", severity="warning")
                return
            self.app.run_bg_task(
                "Export NEC Workflow",
                lambda: vbi_service.export_nec_workflow(self._active_wf_id),
                lambda res: log.write(f"[bold #22c55e]Exported:[/] {json.dumps(res, indent=2)}"),
                log_widget=log,
            )

        elif bid == "nec-quick-solve":
            prompt = self.query_one("#nec-prompt", TextArea).text.strip()
            mode = str(self.query_one("#nec-mode", Select).value or "case_solver")
            case_id = str(self.query_one("#nec-case-select", Select).value or "") or None
            if not prompt and not case_id:
                self.app.notify("Enter a prompt or select a case.", severity="warning")
                return
            self.app.run_bg_task(
                "NEC Quick Solve",
                lambda: vbi_service.solve_nec_quick(prompt, mode=mode, case_id=case_id),
                lambda res: (log.clear(), log.write(json.dumps(res, indent=2))),
                log_widget=log,
            )


class NecCommandCenterPane(Vertical):
    """Module 8: Complete NEC Command Center (all 5 sub-tabs & all 8 capabilities)."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._overview: dict = {}

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            with Horizontal(classes="row"):
                yield Label("NEC Command Center (Advanced Track & E-Summit Prep)", classes="section-title")
                yield Button("Refresh Command Center", id="cc-refresh-btn", variant="primary")

            with TabbedContent(id="cc-tabs"):
                # Sub-tab 1: Arena & Judge
                with TabPane("Arena & Judge", id="cc-tab-arena"):
                    with Horizontal(classes="row"):
                        yield Select([("Corporate Duel", "corporate_duel")], value="corporate_duel", id="cc-arena-select")
                        yield Select([("Laptop Allowed (No AI, No Internet)", "no_ai_no_internet")], value="no_ai_no_internet", id="cc-mode-select")
                    yield Static("", id="cc-arena-disclaimer", classes="muted")
                    yield Static("", id="cc-arena-restriction-banner", classes="muted")
                    yield TextArea(placeholder="Scenario prompt...", id="cc-scenario-prompt")
                    yield Input(placeholder="Participating member IDs (comma-separated, optional)", id="cc-member-ids")
                    yield TextArea(placeholder="Your team's structured submission (unit economics, risks, 90-day rollout)...", id="cc-submission")
                    with Horizontal(classes="btn-row"):
                        yield Checkbox("Use Local Qwen Judge (post-submission)", value=True, id="cc-use-llm")
                        yield Button("Inject Surprise Twist", id="cc-twist-btn", variant="warning")
                        yield Button("Evaluate with Judge Simulator", id="cc-judge-btn", variant="success")
                    yield RichLog(id="cc-judge-log", wrap=True, markup=True)

                # Sub-tab 2: E-Cell Ops
                with TabPane("E-Cell Ops", id="cc-tab-ecell"):
                    with Horizontal(classes="row"):
                        yield Input(value="E-Summit Flagship Conclave", placeholder="Event Name", id="ecell-name")
                        yield Input(value="2500", placeholder="Expected Footfall", id="ecell-footfall")
                        yield Input(value="299", placeholder="Ticket Price (INR)", id="ecell-ticket")
                    with Horizontal(classes="row"):
                        yield Input(value="350000", placeholder="Sponsorship Target (INR)", id="ecell-sponsor")
                        yield Input(value="220000", placeholder="Fixed Ops Cost (INR)", id="ecell-fixed")
                        yield Input(value="18", placeholder="Team Size", id="ecell-team")
                    yield Input(placeholder="Optional Crisis Scenario (e.g. Title sponsor pulls out 48h prior)", id="ecell-crisis")
                    yield Button("Generate E-Cell Operations & Crisis Plan", id="ecell-run-btn", variant="success")
                    yield RichLog(id="cc-ecell-log", wrap=True, markup=True)

                # Sub-tab 3: Team (15-20)
                with TabPane("Team (15-20)", id="cc-tab-team"):
                    with Horizontal(classes="btn-row"):
                        yield Button("Seed 18-Member Roster", id="cc-team-seed", variant="success")
                        yield Button("Rotate Roles (+1)", id="cc-team-rotate", variant="primary")
                        yield Label("0 members | Step 0", id="cc-team-status")
                    yield DataTable(id="cc-team-table")
                    with Horizontal(classes="row"):
                        yield Input(placeholder="Member Name", id="cc-mem-name")
                        yield Input(value="Strategy & Case Lead", placeholder="Primary Role", id="cc-mem-primary")
                        yield Input(value="Finance & Unit Economics Lead", placeholder="Backup Role", id="cc-mem-backup")
                    with Horizontal(classes="btn-row"):
                        yield Checkbox("Backup / Reserve", value=False, id="cc-mem-is-backup")
                        yield Button("Add / Update Member", id="cc-mem-add", variant="default")

                # Sub-tab 4: Finals Simulator
                with TabPane("Finals Simulator", id="cc-tab-finals"):
                    with Horizontal(classes="row"):
                        yield Input(value="NEC Advanced Track Mock Finals", placeholder="Finals Title", id="cc-finals-title")
                        yield Select([("No Laptop / Pen & Paper Only", "no_device_pen_paper")], value="no_device_pen_paper", id="cc-finals-mode")
                    yield Static("", id="cc-finals-restriction-banner", classes="muted")
                    yield TextArea("TAM/SAM/SOM sizing, 35% gross margin, 90-day pilot rollout.", id="cc-finals-r1")
                    yield TextArea("BATNA floor at INR 2.5L, tiered exclusivity, risk-mitigated SLA.", id="cc-finals-r2")
                    yield TextArea("Reallocate 3 backup leads, shift to backup generator, notify attendees.", id="cc-finals-r3")
                    yield Button("Run Multi-Round Finals Simulation", id="cc-finals-run", variant="success")
                    yield RichLog(id="cc-finals-log", wrap=True, markup=True)

                # Sub-tab 5: NEC Vault & Dashboard
                with TabPane("NEC Vault & Dashboard", id="cc-tab-vault"):
                    yield Static("Loading dashboard...", id="cc-dash-summary", classes="muted")
                    with Horizontal(classes="row"):
                        yield Input(placeholder="Knowledge Title", id="cc-vault-title")
                        yield Select(
                            [
                                ("verified_official", "verified_official"),
                                ("historical_account", "historical_account"),
                                ("generated_practice", "generated_practice"),
                            ],
                            value="historical_account",
                            id="cc-vault-prov",
                        )
                        yield Input(placeholder="Source Label", id="cc-vault-source")
                    yield TextArea(placeholder="Knowledge content (indexed locally into RAG)...", id="cc-vault-content")
                    yield Button("Ingest into NEC Vault", id="cc-vault-ingest", variant="success")
                    yield DataTable(id="cc-vault-table")

    def on_mount(self) -> None:
        team_tbl = self.query_one("#cc-team-table", DataTable)
        team_tbl.add_columns("ID", "Name", "Assigned / Primary Role", "Backup Cover", "Status")
        vault_tbl = self.query_one("#cc-vault-table", DataTable)
        vault_tbl.add_columns("Provenance", "Title", "Source", "Created")
        self.refresh_overview()

    def refresh_overview(self) -> None:
        try:
            ov = vbi_service.get_nec_command_center_overview()
            self._overview = ov

            arenas = ov.get("arena_formats", {})
            arena_opts = [(f"{v['name']} ({v['recommended_minutes']}m)", k) for k, v in arenas.items()]
            self.query_one("#cc-arena-select", Select).set_options(arena_opts)
            if arena_opts:
                first_k = arena_opts[0][1]
                self.query_one("#cc-arena-disclaimer", Static).update(arenas[first_k]["disclaimer"])
                if not self.query_one("#cc-scenario-prompt", TextArea).text.strip():
                    self.query_one("#cc-scenario-prompt", TextArea).text = arenas[first_k]["prompt"]

            modes = ov.get("restriction_modes", {})
            mode_opts = [(v["label"], k) for k, v in modes.items()]
            self.query_one("#cc-mode-select", Select).set_options(mode_opts)
            self.query_one("#cc-finals-mode", Select).set_options(mode_opts)
            self._update_restriction_banner("no_ai_no_internet", "#cc-arena-restriction-banner")
            self._update_restriction_banner("no_device_pen_paper", "#cc-finals-restriction-banner")

            role_info = ov.get("role_assignments")
            rows = role_info["assignments"] if role_info and role_info.get("assignments") else ov.get("members", [])
            self._render_team(rows, ov.get("rotation_step", 0))

            dash = ov.get("dashboard", {})
            self.query_one("#cc-dash-summary", Static).update(
                f"Attempts: [bold]{dash.get('attempts_count', 0)}[/] | "
                f"Team Avg: [bold #22c55e]{dash.get('team_avg_score', 0)}/100[/] | "
                f"Weakest: [bold #f59e0b]{dash.get('weakest_dimension', '-')}[/]\n"
                f"Next Recommended Task: {dash.get('next_recommended_task', '-')}"
            )

            vtbl = self.query_one("#cc-vault-table", DataTable)
            vtbl.clear()
            for v in ov.get("vault_entries", []):
                vtbl.add_row(v["provenance"], v["title"], v["source_label"], str(v.get("created_at", ""))[:19])
        except Exception as exc:
            self.app.notify(f"Command Center refresh error: {exc}", severity="error")

    def _update_restriction_banner(self, mode_key: str, banner_id: str) -> None:
        m = self._overview.get("restriction_modes", {}).get(mode_key)
        if not m:
            return
        enforced = " ".join(m.get("enforced_controls", []))
        proc = " ".join(m.get("procedural_controls", []))
        tools = ", ".join(m.get("permitted_tools", []))
        self.query_one(banner_id, Static).update(
            f"[bold #38bdf8]Enforcement ({m.get('enforcement_type', '')}):[/] {enforced} "
            f"{'[#f59e0b]Procedural:[/] ' + proc if proc else ''} "
            f"[bold]Permitted:[/] {tools}"
        )

    def _render_team(self, rows: list[dict], step: int) -> None:
        self.query_one("#cc-team-status", Label).update(f"{len(rows)} members | Rotation Step {step}")
        tbl = self.query_one("#cc-team-table", DataTable)
        tbl.clear()
        for m in rows:
            is_b = m.get("is_backup") or m.get("is_backup_member")
            tbl.add_row(
                str(m.get("member_id") or m.get("id", "")),
                str(m.get("name", "")),
                str(m.get("assigned_role") or m.get("primary_role", "")),
                str(m.get("backup_cover") or m.get("backup_role", "")),
                "Backup" if is_b else "Active",
            )

    def on_select_changed(self, event: Select.Changed) -> None:
        sid = event.select.id
        if sid == "cc-arena-select" and event.value:
            fmt = self._overview.get("arena_formats", {}).get(str(event.value))
            if fmt:
                self.query_one("#cc-arena-disclaimer", Static).update(fmt.get("disclaimer", ""))
                self.query_one("#cc-scenario-prompt", TextArea).text = fmt.get("prompt", "")
        elif sid == "cc-mode-select" and event.value:
            self._update_restriction_banner(str(event.value), "#cc-arena-restriction-banner")
        elif sid == "cc-finals-mode" and event.value:
            self._update_restriction_banner(str(event.value), "#cc-finals-restriction-banner")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "cc-refresh-btn":
            self.refresh_overview()
        elif bid == "cc-twist-btn":
            prompt = self.query_one("#cc-scenario-prompt", TextArea).text
            res = vbi_service.inject_nec_twist(prompt)
            self.query_one("#cc-scenario-prompt", TextArea).text = res["updated_prompt"]
        elif bid == "cc-judge-btn":
            sub = self.query_one("#cc-submission", TextArea).text.strip()
            if not sub:
                self.app.notify("Enter a submission first.", severity="warning")
                return
            fmt_k = str(self.query_one("#cc-arena-select", Select).value or "corporate_duel")
            fmt_name = self._overview.get("arena_formats", {}).get(fmt_k, {}).get("name", fmt_k)
            mode = str(self.query_one("#cc-mode-select", Select).value or "no_ai_no_internet")
            mids = [s.strip() for s in self.query_one("#cc-member-ids", Input).value.split(",") if s.strip()]
            use_llm = self.query_one("#cc-use-llm", Checkbox).value
            log = self.query_one("#cc-judge-log", RichLog)
            log.clear()
            log.write("[bold #38bdf8]Evaluating submission with Judge Simulator...[/]")

            def _done(res):
                log.clear()
                log.write(f"[bold #22c55e]Overall Score: {res['overall_score']}/100[/] (Delta: {res['improvement_delta']})")
                log.write(f"Scores: {res['scores']}")
                log.write(f"Verdict: {res['verdict']}")
                log.write("\n[bold #f59e0b]Follow-up Questions:[/]")
                for q in res.get("follow_up_questions", []):
                    log.write(f"  - {q}")
                if res.get("unsupported_assumptions"):
                    log.write("\n[bold #ef4444]Unsupported Assumptions:[/]")
                    for u in res["unsupported_assumptions"]:
                        log.write(f"  - {u}")
                self.refresh_overview()

            self.app.run_bg_task(
                "Judge Simulator",
                lambda: vbi_service.evaluate_nec_judge(
                    fmt_k, fmt_name, self.query_one("#cc-scenario-prompt", TextArea).text, sub, mids, mode, use_llm=use_llm
                ),
                _done,
                log_widget=log,
            )

        elif bid == "ecell-run-btn":
            log = self.query_one("#cc-ecell-log", RichLog)
            try:
                plan = vbi_service.run_ecell_ops(
                    event_name=self.query_one("#ecell-name", Input).value.strip() or "E-Summit",
                    expected_footfall=int(self.query_one("#ecell-footfall", Input).value or 2500),
                    ticket_price_inr=float(self.query_one("#ecell-ticket", Input).value or 299),
                    sponsorship_target_inr=float(self.query_one("#ecell-sponsor", Input).value or 350000),
                    fixed_ops_cost_inr=float(self.query_one("#ecell-fixed", Input).value or 220000),
                    team_size=int(self.query_one("#ecell-team", Input).value or 18),
                    crisis_scenario=self.query_one("#ecell-crisis", Input).value.strip() or None,
                )
                log.clear()
                log.write(json.dumps(plan, indent=2))
            except ValueError as exc:
                self.app.notify(f"Invalid E-Cell numeric input: {exc}", severity="error")

        elif bid == "cc-team-seed":
            members = vbi_service.seed_nec_team(18)
            self._render_team(members, vbi_service.get_nec_command_center_overview().get("rotation_step", 0))
            self.app.notify(f"Roster ready ({len(members)} members).", severity="information")

        elif bid == "cc-team-rotate":
            res = vbi_service.rotate_nec_team(increment=True)
            self._render_team(res.get("assignments", []), res.get("rotation_step", 0))

        elif bid == "cc-mem-add":
            name = self.query_one("#cc-mem-name", Input).value.strip()
            if not name:
                self.app.notify("Enter a member name.", severity="warning")
                return
            vbi_service.upsert_nec_member(
                name=name,
                primary_role=self.query_one("#cc-mem-primary", Input).value.strip() or "Strategy & Case Lead",
                backup_role=self.query_one("#cc-mem-backup", Input).value.strip() or "Finance & Unit Economics Lead",
                is_backup=self.query_one("#cc-mem-is-backup", Checkbox).value,
            )
            self.query_one("#cc-mem-name", Input).value = ""
            self.refresh_overview()

        elif bid == "cc-finals-run":
            title = self.query_one("#cc-finals-title", Input).value.strip() or "Mock Finals"
            mode = str(self.query_one("#cc-finals-mode", Select).value or "no_device_pen_paper")
            rounds = [
                {"round_title": "Round 1: Case Battle", "prompt": "Case battle", "submission_text": self.query_one("#cc-finals-r1", TextArea).text},
                {"round_title": "Round 2: Corporate Duel", "prompt": "Corporate duel", "submission_text": self.query_one("#cc-finals-r2", TextArea).text},
                {"round_title": "Round 3: Crisis Challenge", "prompt": "Crisis", "submission_text": self.query_one("#cc-finals-r3", TextArea).text},
            ]
            mids = [m["id"] for m in self._overview.get("members", [])[:6]]
            use_llm = self.query_one("#cc-use-llm", Checkbox).value
            log = self.query_one("#cc-finals-log", RichLog)
            log.clear()
            log.write("[bold #38bdf8]Running multi-round Finals Simulation...[/]")
            self.app.run_bg_task(
                "Finals Simulator",
                lambda: vbi_service.run_nec_finals(title, mode, mids, rounds, use_llm=use_llm),
                lambda res: (log.clear(), log.write(json.dumps(res, indent=2)), self.refresh_overview()),
                log_widget=log,
            )

        elif bid == "cc-vault-ingest":
            title = self.query_one("#cc-vault-title", Input).value.strip()
            content = self.query_one("#cc-vault-content", TextArea).text.strip()
            if not title or not content:
                self.app.notify("Provide title and content.", severity="warning")
                return
            prov = str(self.query_one("#cc-vault-prov", Select).value or "historical_account")
            src = self.query_one("#cc-vault-source", Input).value.strip() or "TUI Entry"
            vbi_service.ingest_nec_vault(title, content, provenance=prov, source_label=src)
            self.query_one("#cc-vault-title", Input).value = ""
            self.query_one("#cc-vault-content", TextArea).text = ""
            self.refresh_overview()
            self.app.notify(f"Ingested with provenance '{prov}'.", severity="information")
