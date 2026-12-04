"""Module 4: Financial Studio + Financial Reality Engine + Decision Matrix."""
from __future__ import annotations

import json
from textual.app import ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, Checkbox, DataTable, Input, Label, RichLog

from services.vbi_service import vbi_service


class FinancePane(Vertical):
    """Deterministic Financial Studio, Reality Engine, and 5-Strategy Decision Matrix."""

    def compose(self) -> ComposeResult:
        with Vertical(classes="panel-card"):
            yield Label("Financial Studio & Reality Engine (Deterministic P&L + Excel Export)", classes="section-title")
            with Horizontal(classes="row"):
                yield Input(value="Venture Alpha", placeholder="Business Name", id="fin-name")
                yield Input(value="12", placeholder="Months (1-60)", id="fin-months")
                yield Input(value="500000", placeholder="Initial Cash (INR)", id="fin-cash")
            with Horizontal(classes="row"):
                yield Input(value="50", placeholder="Starting Customers", id="fin-start-cust")
                yield Input(value="25", placeholder="Monthly New Customers", id="fin-new-cust")
                yield Input(value="0.04", placeholder="Monthly Churn (0.04)", id="fin-churn")
            with Horizontal(classes="row"):
                yield Input(value="2000", placeholder="Price / Unit", id="fin-price")
                yield Input(value="500", placeholder="Variable Cost / Unit", id="fin-var")
                yield Input(value="120000", placeholder="Fixed Monthly Opex", id="fin-opex")
            with Horizontal(classes="btn-row"):
                yield Checkbox("Export Excel Workbook (.xlsx)", value=True, id="fin-export-xlsx")
                yield Button("Run Standard Model", id="fin-run-btn", variant="success")
                yield Button("Run Reality Engine (4-Scenario + Sensitivity)", id="fin-reality-btn", variant="primary")
                yield Button("Run 5-Strategy Decision Matrix", id="fin-matrix-btn", variant="default")
            yield DataTable(id="fin-table")
            yield RichLog(id="fin-log", wrap=True, markup=True)

    def on_mount(self) -> None:
        table = self.query_one("#fin-table", DataTable)
        table.add_columns("Metric", "Value")

    def _collect_inputs(self) -> dict:
        return {
            "business_name": self.query_one("#fin-name", Input).value.strip() or "Venture Alpha",
            "months": int(self.query_one("#fin-months", Input).value or 12),
            "initial_cash": float(self.query_one("#fin-cash", Input).value or 500000),
            "starting_customers": int(self.query_one("#fin-start-cust", Input).value or 50),
            "monthly_new_customers": int(self.query_one("#fin-new-cust", Input).value or 25),
            "monthly_churn_rate": float(self.query_one("#fin-churn", Input).value or 0.04),
            "price_per_unit": float(self.query_one("#fin-price", Input).value or 2000),
            "variable_cost_per_unit": float(self.query_one("#fin-var", Input).value or 500),
            "fixed_monthly_opex": float(self.query_one("#fin-opex", Input).value or 120000),
        }

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        table = self.query_one("#fin-table", DataTable)
        log = self.query_one("#fin-log", RichLog)
        export_xlsx = self.query_one("#fin-export-xlsx", Checkbox).value

        if bid == "fin-run-btn":
            try:
                params = self._collect_inputs()
            except ValueError as exc:
                self.app.notify(f"Invalid numeric input: {exc}", severity="error")
                return

            def _done(res):
                table.clear()
                summary = res["model"]["summary"]
                for k, v in summary.items():
                    table.add_row(str(k), str(v))
                log.clear()
                log.write(f"[bold #22c55e]Financial Model Complete[/] | XLSX: {res.get('xlsx_path', 'None')}")
                log.write(json.dumps(res["verification"], indent=2))

            self.app.run_bg_task("Financial Model", lambda: vbi_service.run_financial_model(params, export_xlsx=export_xlsx), _done, log_widget=log)

        elif bid == "fin-reality-btn":
            try:
                p = self._collect_inputs()
                reality_params = {
                    "business_name": p["business_name"],
                    "months": p["months"],
                    "initial_cash": p["initial_cash"],
                    "price_per_unit": p["price_per_unit"],
                    "variable_cost_per_unit": p["variable_cost_per_unit"],
                    "fixed_monthly_opex": p["fixed_monthly_opex"],
                }
            except ValueError as exc:
                self.app.notify(f"Invalid numeric input: {exc}", severity="error")
                return

            def _done(res):
                table.clear()
                for k, v in res["model"].get("summary", {}).items():
                    table.add_row(str(k), str(v))
                log.clear()
                log.write(f"[bold #22c55e]Reality Engine Complete[/] | XLSX: {res.get('xlsx_path', 'None')}")
                log.write(json.dumps({"scenarios": res["scenarios"], "reality_checks": res["reality_checks"]}, indent=2))

            self.app.run_bg_task("Reality Engine", lambda: vbi_service.run_reality_model(reality_params, export_xlsx=export_xlsx), _done, log_widget=log)

        elif bid == "fin-matrix-btn":
            def _done(res):
                table.clear()
                for row in res.get("strategies", []):
                    table.add_row(str(row.get("name", "")), f"Score: {row.get('weighted_score', '')}")
                log.clear()
                log.write(json.dumps(res["comparison"], indent=2))

            self.app.run_bg_task("Decision Matrix", vbi_service.run_decision_matrix, _done, log_widget=log)
