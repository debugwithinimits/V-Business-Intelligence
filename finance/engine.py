import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.config import settings
from core.database import db


@dataclass
class FinancialInputs:
    business_name: str = "Venture Alpha"
    currency: str = "INR"
    months: int = 12
    initial_cash: float = 500000.0
    starting_customers: int = 50
    monthly_new_customers: int = 25
    monthly_churn_rate: float = 0.04
    price_per_unit: float = 2000.0
    variable_cost_per_unit: float = 500.0
    fixed_monthly_opex: float = 120000.0
    monthly_marketing_spend: float = 40000.0
    tax_rate: float = 0.25


def compute_financial_model(inp: FinancialInputs) -> Dict[str, Any]:
    """Compute deterministic monthly P&L, cash flow, unit economics, break-even, and scenarios."""
    if inp.months < 1 or inp.months > 60:
        raise ValueError("Months must be between 1 and 60.")
    if inp.price_per_unit <= 0:
        raise ValueError("Price per unit must be positive.")

    rows: List[Dict[str, Any]] = []
    customers = float(inp.starting_customers)
    cash_balance = float(inp.initial_cash)
    total_revenue = 0.0
    total_cogs = 0.0
    total_opex = 0.0
    total_net_profit = 0.0

    for m in range(1, inp.months + 1):
        if m > 1:
            retained = customers * (1.0 - inp.monthly_churn_rate)
            customers = retained + inp.monthly_new_customers
        active_customers = round(customers, 2)
        revenue = round(active_customers * inp.price_per_unit, 2)
        cogs = round(active_customers * inp.variable_cost_per_unit, 2)
        gross_profit = round(revenue - cogs, 2)
        opex = round(inp.fixed_monthly_opex + inp.monthly_marketing_spend, 2)
        ebitda = round(gross_profit - opex, 2)
        taxes = round(max(0.0, ebitda * inp.tax_rate), 2)
        net_profit = round(ebitda - taxes, 2)
        cash_balance = round(cash_balance + net_profit, 2)

        total_revenue += revenue
        total_cogs += cogs
        total_opex += opex
        total_net_profit += net_profit

        rows.append(
            {
                "month": m,
                "active_customers": active_customers,
                "revenue": revenue,
                "cogs": cogs,
                "gross_profit": gross_profit,
                "opex": opex,
                "ebitda": ebitda,
                "taxes": taxes,
                "net_profit": net_profit,
                "ending_cash": cash_balance,
            }
        )

    # Unit Economics
    gross_margin_pct = round(((inp.price_per_unit - inp.variable_cost_per_unit) / inp.price_per_unit) * 100.0, 2)
    contribution_margin = round(inp.price_per_unit - inp.variable_cost_per_unit, 2)
    contribution_ratio = contribution_margin / inp.price_per_unit

    cac = round(inp.monthly_marketing_spend / max(1, inp.monthly_new_customers), 2)
    monthly_gp_per_customer = inp.price_per_unit * (gross_margin_pct / 100.0)
    churn = max(inp.monthly_churn_rate, 0.005)
    ltv = round(monthly_gp_per_customer / churn, 2)
    ltv_cac_ratio = round(ltv / cac, 2) if cac > 0 else 0.0
    payback_months = round(cac / monthly_gp_per_customer, 2) if monthly_gp_per_customer > 0 else 0.0

    total_monthly_fixed = inp.fixed_monthly_opex + inp.monthly_marketing_spend
    breakeven_units = round(total_monthly_fixed / contribution_margin, 1) if contribution_margin > 0 else None
    breakeven_revenue = round(total_monthly_fixed / contribution_ratio, 2) if contribution_ratio > 0 else None

    total_investment = inp.initial_cash if inp.initial_cash > 0 else total_monthly_fixed * 3
    roi_pct = round((total_net_profit / total_investment) * 100.0, 2) if total_investment > 0 else 0.0

    # Scenario Analysis (Worst: 0.75x growth / +15% opex, Base: 1.0x, Best: 1.35x growth / -5% opex)
    scenarios = {}
    for label, cust_mult, opex_mult in [("Worst", 0.75, 1.15), ("Base", 1.0, 1.0), ("Best", 1.35, 0.95)]:
        sc_inp = FinancialInputs(
            business_name=inp.business_name,
            currency=inp.currency,
            months=inp.months,
            initial_cash=inp.initial_cash,
            starting_customers=inp.starting_customers,
            monthly_new_customers=max(1, int(round(inp.monthly_new_customers * cust_mult))),
            monthly_churn_rate=inp.monthly_churn_rate,
            price_per_unit=inp.price_per_unit,
            variable_cost_per_unit=inp.variable_cost_per_unit,
            fixed_monthly_opex=round(inp.fixed_monthly_opex * opex_mult, 2),
            monthly_marketing_spend=inp.monthly_marketing_spend,
            tax_rate=inp.tax_rate,
        )
        # Compute lightweight totals without infinite recursion
        c = float(sc_inp.starting_customers)
        sc_rev = 0.0
        sc_net = 0.0
        sc_cash = float(sc_inp.initial_cash)
        for m in range(1, sc_inp.months + 1):
            if m > 1:
                c = c * (1.0 - sc_inp.monthly_churn_rate) + sc_inp.monthly_new_customers
            rev = c * sc_inp.price_per_unit
            gp = rev - (c * sc_inp.variable_cost_per_unit)
            ebitda = gp - (sc_inp.fixed_monthly_opex + sc_inp.monthly_marketing_spend)
            net = ebitda - max(0.0, ebitda * sc_inp.tax_rate)
            sc_rev += rev
            sc_net += net
            sc_cash += net
        scenarios[label] = {
            "total_revenue": round(sc_rev, 2),
            "total_net_profit": round(sc_net, 2),
            "ending_cash": round(sc_cash, 2),
        }

    result = {
        "inputs": inp.__dict__,
        "summary": {
            "total_revenue": round(total_revenue, 2),
            "total_cogs": round(total_cogs, 2),
            "total_gross_profit": round(total_revenue - total_cogs, 2),
            "total_opex": round(total_opex, 2),
            "total_net_profit": round(total_net_profit, 2),
            "ending_cash": rows[-1]["ending_cash"],
            "gross_margin_pct": gross_margin_pct,
            "contribution_margin": contribution_margin,
            "cac": cac,
            "ltv": ltv,
            "ltv_cac_ratio": ltv_cac_ratio,
            "payback_months": payback_months,
            "breakeven_units_monthly": breakeven_units,
            "breakeven_revenue_monthly": breakeven_revenue,
            "roi_pct": roi_pct,
        },
        "monthly": rows,
        "scenarios": scenarios,
    }
    return result


def verify_financial_model(model: Dict[str, Any]) -> Dict[str, Any]:
    """Independently verify accounting identities and unit-economics math."""
    checks: List[Dict[str, Any]] = []
    monthly = model["monthly"]
    inp = model["inputs"]

    # Check 1: Revenue - COGS == Gross Profit for every month
    gp_ok = all(abs((r["revenue"] - r["cogs"]) - r["gross_profit"]) < 0.05 for r in monthly)
    checks.append({"check": "Gross Profit Identity (Revenue - COGS)", "passed": gp_ok})

    # Check 2: Cash continuity
    cash = inp["initial_cash"]
    cash_ok = True
    for r in monthly:
        cash = round(cash + r["net_profit"], 2)
        if abs(cash - r["ending_cash"]) > 0.05:
            cash_ok = False
            break
    checks.append({"check": "Cash Flow Continuity", "passed": cash_ok})

    # Check 3: Totals match sum of months
    sum_rev = round(sum(r["revenue"] for r in monthly), 2)
    tot_ok = abs(sum_rev - model["summary"]["total_revenue"]) < 0.1
    checks.append({"check": "Annual Revenue Summation", "passed": tot_ok})

    # Check 4: Break-even consistency
    cm = model["summary"]["contribution_margin"]
    be_units = model["summary"]["breakeven_units_monthly"]
    if cm > 0 and be_units is not None:
        fixed = inp["fixed_monthly_opex"] + inp["monthly_marketing_spend"]
        be_ok = abs((be_units * cm) - fixed) <= cm
    else:
        be_ok = True
    checks.append({"check": "Break-Even Units Math", "passed": be_ok})

    all_passed = all(c["passed"] for c in checks)
    return {"verified": all_passed, "checks": checks}


def export_financial_workbook(model: Dict[str, Any], filename: Optional[str] = None) -> Path:
    """Generate an editable Excel workbook with live Excel formulas and charts."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = (filename or f"financial_model_{model['inputs']['business_name'].replace(' ', '_')}").rstrip(".xlsx")
    out_path = settings.OUTPUTS_DIR / f"{safe_name}.xlsx"

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    accent_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    bold_font = Font(bold=True, size=11)
    curr_fmt = "#,##0.00"

    # Sheet 1: Assumptions & Unit Economics
    ws_assump = wb.active
    ws_assump.title = "Assumptions & KPIs"
    ws_assump["A1"] = f"{model['inputs']['business_name']} — Financial Model"
    ws_assump["A1"].font = Font(bold=True, size=14)
    ws_assump["A3"] = "Input Parameter"
    ws_assump["B3"] = "Value"
    for cell in (ws_assump["A3"], ws_assump["B3"]):
        cell.fill = header_fill
        cell.font = header_font

    inp = model["inputs"]
    param_rows = [
        ("Currency", inp["currency"]),
        ("Forecast Horizon (Months)", inp["months"]),
        ("Initial Cash", inp["initial_cash"]),
        ("Starting Customers", inp["starting_customers"]),
        ("Monthly New Customers", inp["monthly_new_customers"]),
        ("Monthly Churn Rate", inp["monthly_churn_rate"]),
        ("Price per Unit", inp["price_per_unit"]),
        ("Variable Cost per Unit", inp["variable_cost_per_unit"]),
        ("Fixed Monthly OpEx", inp["fixed_monthly_opex"]),
        ("Monthly Marketing Spend", inp["monthly_marketing_spend"]),
        ("Tax Rate", inp["tax_rate"]),
    ]
    for i, (k, v) in enumerate(param_rows, start=4):
        ws_assump[f"A{i}"] = k
        ws_assump[f"B{i}"] = v
        if isinstance(v, float) and v >= 10:
            ws_assump[f"B{i}"].number_format = curr_fmt

    # KPI Formulas referencing Inputs
    ws_assump["D3"] = "Unit Economics & KPIs"
    ws_assump["E3"] = "Formula Value"
    for cell in (ws_assump["D3"], ws_assump["E3"]):
        cell.fill = header_fill
        cell.font = header_font

    kpi_formulas = [
        ("Contribution Margin / Unit", "=B10-B11"),
        ("Gross Margin %", "=(B10-B11)/B10"),
        ("CAC", "=B13/B8"),
        ("LTV", "=((B10-B11))/B9"),
        ("LTV:CAC Ratio", "=E6/E5"),
        ("Payback Period (Months)", "=E5/(B10-B11)"),
        ("Monthly Break-Even Units", "=(B12+B13)/E4"),
        ("Monthly Break-Even Revenue", "=E10*B10"),
    ]
    for i, (label, formula) in enumerate(kpi_formulas, start=4):
        ws_assump[f"D{i}"] = label
        ws_assump[f"E{i}"] = formula
        ws_assump[f"E{i}"].number_format = "0.0%" if "%" in label else curr_fmt

    # Sheet 2: Monthly P&L & Cash Flow with Formulas
    ws_pl = wb.create_sheet("Monthly P&L & Cash Flow")
    headers = [
        "Month", "Active Customers", "Revenue", "COGS", "Gross Profit",
        "OpEx", "EBITDA", "Taxes", "Net Profit", "Ending Cash"
    ]
    for col_idx, h in enumerate(headers, start=1):
        c = ws_pl.cell(row=1, column=col_idx, value=h)
        c.fill = header_fill
        c.font = header_font
        c.alignment = Alignment(horizontal="center")

    monthly = model["monthly"]
    for idx, r in enumerate(monthly, start=2):
        ws_pl.cell(row=idx, column=1, value=r["month"])
        if idx == 2:
            ws_pl.cell(row=idx, column=2, value="='Assumptions & KPIs'!B7")
        else:
            ws_pl.cell(row=idx, column=2, value=f"=B{idx-1}*(1-'Assumptions & KPIs'!$B$9)+'Assumptions & KPIs'!$B$8")
        ws_pl.cell(row=idx, column=3, value=f"=B{idx}*'Assumptions & KPIs'!$B$10")
        ws_pl.cell(row=idx, column=4, value=f"=B{idx}*'Assumptions & KPIs'!$B$11")
        ws_pl.cell(row=idx, column=5, value=f"=C{idx}-D{idx}")
        ws_pl.cell(row=idx, column=6, value="='Assumptions & KPIs'!$B$12+'Assumptions & KPIs'!$B$13")
        ws_pl.cell(row=idx, column=7, value=f"=E{idx}-F{idx}")
        ws_pl.cell(row=idx, column=8, value=f"=MAX(0,G{idx}*'Assumptions & KPIs'!$B$14)")
        ws_pl.cell(row=idx, column=9, value=f"=G{idx}-H{idx}")
        if idx == 2:
            ws_pl.cell(row=idx, column=10, value=f"='Assumptions & KPIs'!$B$6+I{idx}")
        else:
            ws_pl.cell(row=idx, column=10, value=f"=J{idx-1}+I{idx}")

        for col_i in range(3, 11):
            ws_pl.cell(row=idx, column=col_i).number_format = curr_fmt

    tot_row = len(monthly) + 2
    ws_pl.cell(row=tot_row, column=1, value="TOTAL").font = bold_font
    for col_i in range(3, 10):
        col_let = get_column_letter(col_i)
        c = ws_pl.cell(row=tot_row, column=col_i, value=f"=SUM({col_let}2:{col_let}{tot_row-1})")
        c.font = bold_font
        c.number_format = curr_fmt

    # Chart on Monthly P&L
    chart = BarChart()
    chart.title = "Monthly Revenue vs Net Profit"
    chart.y_axis.title = inp["currency"]
    chart.x_axis.title = "Month"
    data_ref = Reference(ws_pl, min_col=3, min_row=1, max_col=3, max_row=tot_row - 1)
    net_ref = Reference(ws_pl, min_col=9, min_row=1, max_col=9, max_row=tot_row - 1)
    cats = Reference(ws_pl, min_col=1, min_row=2, max_row=tot_row - 1)
    chart.add_data(data_ref, titles_from_data=True)
    chart.add_data(net_ref, titles_from_data=True)
    chart.set_categories(cats)
    chart.width = 18
    chart.height = 10
    ws_pl.add_chart(chart, f"A{tot_row+2}")

    # Sheet 3: Scenario Analysis
    ws_sc = wb.create_sheet("Scenario Analysis")
    sc_headers = ["Scenario", "Total Revenue", "Total Net Profit", "Ending Cash"]
    for col_idx, h in enumerate(sc_headers, start=1):
        c = ws_sc.cell(row=1, column=col_idx, value=h)
        c.fill = header_fill
        c.font = header_font
    for r_idx, (sc_name, vals) in enumerate(model["scenarios"].items(), start=2):
        ws_sc.cell(row=r_idx, column=1, value=sc_name)
        ws_sc.cell(row=r_idx, column=2, value=vals["total_revenue"]).number_format = curr_fmt
        ws_sc.cell(row=r_idx, column=3, value=vals["total_net_profit"]).number_format = curr_fmt
        ws_sc.cell(row=r_idx, column=4, value=vals["ending_cash"]).number_format = curr_fmt

    # Auto-fit column widths
    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max((len(str(cell.value or "")) for cell in col), default=10)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(max_len + 4, 14), 36)

    wb.save(str(out_path))
    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=f"{inp['business_name']} Financial Model",
        file_type="xlsx",
        module="finance",
        filepath=str(out_path),
        size_bytes=out_path.stat().st_size,
        validated=True,
    )
    return out_path
