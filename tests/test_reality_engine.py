"""Tests for Financial Reality Engine, Reality Checks, Assumption Register, Decision Matrix & v4 outputs."""
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient
from pptx import Presentation

from agents.decision_matrix import campuscycle_five_strategies
from app.server import app
from core.config import settings
from finance.reality_checks import build_assumption_register, run_reality_checks
from finance.reality_engine import (
    RealityFinancialInputs,
    compute_reality_model,
    export_reality_workbook,
    run_four_scenarios,
    run_sensitivity_analysis,
)


def test_seasonality_funnel_capex_taxes_and_cashflow():
    inp = RealityFinancialInputs(months=12)
    m = compute_reality_model(inp)
    rows = m["monthly"]
    assert len(rows) == 12

    # Seasonality: M5 (May 1.35x) > M7 (July 0.70x)
    assert rows[4]["leads"] > rows[6]["leads"]
    assert rows[4]["devices_collected"] > rows[6]["devices_collected"]

    # Depreciation & EBIT & Taxes identity
    for r in rows:
        assert abs((r["ebitda"] - r["depreciation"]) - r["operating_profit"]) < 0.05
        expected_tax = round(max(0.0, r["operating_profit"] * inp.tax_rate), 2)
        assert abs(r["taxes"] - expected_tax) < 0.05

    # Free Cash Flow differs from Net Profit due to CapEx & Working Capital
    assert m["summary"]["total_free_cash_flow"] != m["summary"]["total_net_profit"]


def test_four_scenarios_and_sensitivity():
    inp = RealityFinancialInputs(months=36)
    sc = run_four_scenarios(inp)
    assert set(sc.keys()) == {"Conservative", "Base", "Optimistic", "Severe Downside"}
    assert sc["Optimistic"]["total_revenue"] > sc["Base"]["total_revenue"] > sc["Conservative"]["total_revenue"] > sc["Severe Downside"]["total_revenue"]

    sens = run_sensitivity_analysis(inp)
    assert len(sens["drivers"]) == 8
    assert len(sens["top_3_profit_drivers"]) == 3
    assert len(sens["top_3_cash_drivers"]) == 3


def test_reality_checks_and_assumption_register():
    # Trigger profitable-but-insolvent & missing CapEx & implausible LTV:CAC
    bad_inp = RealityFinancialInputs(initial_cash=20000.0, initial_capex=0.0, monthly_churn_rate=0.01, receivables_days=0, inventory_holding_days=0)
    m = compute_reality_model(bad_inp)
    rc = run_reality_checks(m)
    codes = {w["code"] for w in rc["warnings"]}
    assert "MISSING_CAPEX" in codes
    assert "MISSING_WORKING_CAPITAL" in codes
    assert "IMPLAUSIBLE_LTV_CAC" in codes

    reg = build_assumption_register(bad_inp)
    tiers = {a["classification"] for a in reg}
    assert "Verified fact" in tiers
    assert "Working assumption" in tiers
    assert "Unknown / requires validation" in tiers


def test_five_strategy_decision_matrix_and_api():
    dm = campuscycle_five_strategies()
    assert len(dm["ranked_strategies"]) == 5
    assert dm["winner"]["weighted_score"] >= dm["ranked_strategies"][1]["weighted_score"]
    assert len(dm["what_could_make_it_fail"]) >= 2

    client = TestClient(app)
    r1 = client.post("/api/finance/reality-model", json={"months": 12, "export_xlsx": False})
    assert r1.status_code == 200
    assert "reality_checks" in r1.json()
    r2 = client.post("/api/strategy/decision-matrix")
    assert r2.status_code == 200
    assert len(r2.json()["ranked_strategies"]) == 5


def test_campuscycle_v4_outputs_and_formulas():
    v4_dir = settings.OUTPUTS_DIR / "campuscycle_reality_v4"
    pptx_p = v4_dir / "campuscycle_v4_deck.pptx"
    xlsx_p = v4_dir / "campuscycle_v4_reality_financials.xlsx"
    assert pptx_p.exists()
    assert xlsx_p.exists()
    assert (v4_dir / "campuscycle_v4_deck.pdf").exists()
    assert (v4_dir / "campuscycle_v4_deck_handout.pdf").exists()
    assert (v4_dir / "campuscycle_v4_report.docx").exists()

    prs = Presentation(str(pptx_p))
    assert len(prs.slides) == 14

    wb = openpyxl.load_workbook(str(xlsx_p), data_only=False)
    assert "Monthly P&L & Cash Flow" in wb.sheetnames
    assert str(wb["Monthly P&L & Cash Flow"]["E2"].value).startswith("=")
