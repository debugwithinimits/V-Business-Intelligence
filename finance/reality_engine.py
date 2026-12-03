"""Financial Reality Engine: seasonal demand, lead funnel, CapEx/working capital, 4 scenarios & sensitivity."""
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.config import settings
from core.database import db


DEFAULT_ACADEMIC_SEASONALITY = [
    1.10,  # M1 Jan: Spring semester start
    1.00,  # M2 Feb
    0.95,  # M3 Mar
    1.05,  # M4 Apr: Pre-exam / early move-out
    1.35,  # M5 May: Academic year end / peak collection
    1.20,  # M6 Jun: Move-out tail
    0.70,  # M7 Jul: Summer break dip
    1.25,  # M8 Aug: Fall intake / new student lease demand
    1.10,  # M9 Sep
    1.00,  # M10 Oct
    0.95,  # M11 Nov
    1.15,  # M12 Dec: Winter break / semester end
]


@dataclass
class RealityFinancialInputs:
    business_name: str = "CampusCycle E-Waste"
    currency: str = "INR"
    months: int = 36
    initial_cash: float = 500000.0
    initial_capex: float = 180000.0
    capex_useful_life_months: int = 36
    replacement_capex_interval_months: int = 18
    replacement_capex_amount: float = 60000.0

    # Lead Funnel & Customer Acquisition
    starting_customers: int = 25
    monthly_leads: int = 120
    qualified_lead_rate: float = 0.50
    conversion_rate: float = 0.30  # 120 * 0.5 * 0.3 = 18 base new customers/mo
    monthly_churn_rate: float = 0.055
    price_per_unit: float = 1400.0

    # Device Collection, Yield & Capacity
    monthly_devices_collected: int = 45
    refurbishment_yield: float = 0.65
    device_return_rate: float = 0.06
    scrap_recovery_per_device: float = 180.0

    # Direct Unit Costs (Collection, Logistics, Storage, Labor, Parts)
    collection_logistics_per_device: float = 110.0
    storage_per_device_mo: float = 45.0
    refurb_labor_per_device: float = 180.0
    spare_parts_per_device: float = 220.0

    # Partnerships, OpEx & Marketing
    campus_rev_share_pct: float = 0.12
    fixed_monthly_opex: float = 65000.0
    monthly_marketing_spend: float = 22000.0

    # Working Capital, Bad Debt & Taxes
    receivables_days: int = 15
    inventory_holding_days: int = 20
    security_deposit_per_customer: float = 500.0
    bad_debt_rate: float = 0.03
    cash_collection_rate: float = 0.96
    tax_rate: float = 0.25
    semester_seasonality: List[float] = field(default_factory=lambda: list(DEFAULT_ACADEMIC_SEASONALITY))


def compute_reality_model(inp: RealityFinancialInputs) -> Dict[str, Any]:
    """Compute 36-month P&L, EBIT, Taxes, Working Capital, CapEx, Cash Flow, and Unit Economics."""
    if inp.months < 1 or inp.months > 60:
        raise ValueError("Months must be between 1 and 60.")

    monthly_depreciation = round(inp.initial_capex / max(1, inp.capex_useful_life_months), 2)
    cash_balance = float(inp.initial_cash) - float(inp.initial_capex)
    customers = float(inp.starting_customers)
    prev_customers = customers
    prev_wc = 0.0

    rows: List[Dict[str, Any]] = []
    tot_rev = tot_cogs = tot_gp = tot_ebitda = tot_ebit = tot_tax = tot_net = tot_cf = 0.0
    min_cash = cash_balance
    min_cash_month = 0

    for m in range(1, inp.months + 1):
        season = inp.semester_seasonality[(m - 1) % len(inp.semester_seasonality)]

        # Funnel
        leads = round(inp.monthly_leads * season, 1)
        qualified_leads = round(leads * inp.qualified_lead_rate, 1)
        new_customers = round(qualified_leads * inp.conversion_rate, 2)

        if m > 1:
            customers = max(0.0, customers * (1.0 - inp.monthly_churn_rate) + new_customers)
        active_customers = round(customers, 2)

        # Device supply & refurbishment capacity
        devices_collected = round(inp.monthly_devices_collected * season, 1)
        refurbished_units = round(devices_collected * inp.refurbishment_yield, 1)
        scrap_units = max(0.0, devices_collected - refurbished_units)
        effective_billable_units = min(active_customers, max(active_customers * 0.85, refurbished_units + inp.starting_customers))

        gross_lease_rev = effective_billable_units * inp.price_per_unit
        scrap_rev = scrap_units * inp.scrap_recovery_per_device
        bad_debt = gross_lease_rev * inp.bad_debt_rate
        revenue = round(gross_lease_rev + scrap_rev - bad_debt, 2)

        # Direct COGS & Partner Commission
        logistics_cost = devices_collected * inp.collection_logistics_per_device
        storage_cost = devices_collected * inp.storage_per_device_mo
        refurb_cost = refurbished_units * (inp.refurb_labor_per_device + inp.spare_parts_per_device)
        return_handling = effective_billable_units * inp.device_return_rate * inp.collection_logistics_per_device
        campus_commission = gross_lease_rev * inp.campus_rev_share_pct
        cogs = round(logistics_cost + storage_cost + refurb_cost + return_handling + campus_commission, 2)

        gross_profit = round(revenue - cogs, 2)
        opex = round(inp.fixed_monthly_opex + inp.monthly_marketing_spend, 2)
        ebitda = round(gross_profit - opex, 2)
        operating_profit = round(ebitda - monthly_depreciation, 2)  # EBIT
        taxes = round(max(0.0, operating_profit * inp.tax_rate), 2)
        net_profit = round(operating_profit - taxes, 2)

        # Working Capital & CapEx
        receivables = revenue * (inp.receivables_days / 30.0)
        inventory_val = cogs * (inp.inventory_holding_days / 30.0)
        working_capital = receivables + inventory_val
        wc_delta = working_capital - prev_wc
        prev_wc = working_capital

        deposit_delta = (active_customers - prev_customers) * inp.security_deposit_per_customer
        prev_customers = active_customers

        rep_capex = inp.replacement_capex_amount if (inp.replacement_capex_interval_months > 0 and m % inp.replacement_capex_interval_months == 0) else 0.0
        uncollected_drag = revenue * (1.0 - inp.cash_collection_rate)
        operating_cash_flow = ebitda - taxes - wc_delta - uncollected_drag + deposit_delta
        free_cash_flow = round(operating_cash_flow - rep_capex, 2)
        cash_balance = round(cash_balance + free_cash_flow, 2)

        if cash_balance < min_cash:
            min_cash = cash_balance
            min_cash_month = m

        tot_rev += revenue
        tot_cogs += cogs
        tot_gp += gross_profit
        tot_ebitda += ebitda
        tot_ebit += operating_profit
        tot_tax += taxes
        tot_net += net_profit
        tot_cf += free_cash_flow

        rows.append({
            "month": m,
            "season_factor": season,
            "leads": leads,
            "qualified_leads": qualified_leads,
            "new_customers": new_customers,
            "active_customers": active_customers,
            "devices_collected": devices_collected,
            "refurbished_units": refurbished_units,
            "revenue": revenue,
            "cogs": cogs,
            "gross_profit": gross_profit,
            "opex": opex,
            "ebitda": ebitda,
            "depreciation": monthly_depreciation,
            "operating_profit": operating_profit,
            "taxes": taxes,
            "net_profit": net_profit,
            "working_capital_delta": round(wc_delta, 2),
            "replacement_capex": rep_capex,
            "cash_flow": free_cash_flow,
            "ending_cash": cash_balance,
        })

    # Unit Economics (grounded in funnel & full direct costs)
    base_new_cust = max(1.0, inp.monthly_leads * inp.qualified_lead_rate * inp.conversion_rate)
    cac = round(inp.monthly_marketing_spend / base_new_cust, 2)
    avg_unit_cogs = round(tot_cogs / max(1.0, sum(r["active_customers"] for r in rows)), 2)
    gross_margin_pct = round((tot_gp / max(1.0, tot_rev)) * 100.0, 2)
    contribution_margin = round(inp.price_per_unit * (gross_margin_pct / 100.0), 2)
    ltv = round(contribution_margin / max(0.01, inp.monthly_churn_rate), 2)
    ltv_cac_ratio = round(ltv / cac, 2) if cac > 0 else 0.0
    payback_months = round(cac / max(1.0, contribution_margin), 2)

    monthly_fixed_all = inp.fixed_monthly_opex + inp.monthly_marketing_spend + monthly_depreciation
    breakeven_units = round(monthly_fixed_all / contribution_margin, 1) if contribution_margin > 0 else None
    breakeven_revenue = round(breakeven_units * inp.price_per_unit, 2) if breakeven_units else None

    return {
        "inputs": asdict(inp),
        "summary": {
            "total_revenue": round(tot_rev, 2),
            "total_cogs": round(tot_cogs, 2),
            "total_gross_profit": round(tot_gp, 2),
            "total_ebitda": round(tot_ebitda, 2),
            "total_operating_profit": round(tot_ebit, 2),
            "total_taxes": round(tot_tax, 2),
            "total_net_profit": round(tot_net, 2),
            "total_free_cash_flow": round(tot_cf, 2),
            "ending_cash": rows[-1]["ending_cash"],
            "min_cash_balance": round(min_cash, 2),
            "min_cash_month": min_cash_month,
            "gross_margin_pct": gross_margin_pct,
            "avg_unit_cogs": avg_unit_cogs,
            "contribution_margin": contribution_margin,
            "base_monthly_new_customers": round(base_new_cust, 1),
            "cac": cac,
            "ltv": ltv,
            "ltv_cac_ratio": ltv_cac_ratio,
            "payback_months": payback_months,
            "breakeven_units_monthly": breakeven_units,
            "breakeven_revenue_monthly": breakeven_revenue,
        },
        "monthly": rows,
    }


def run_four_scenarios(base_inp: RealityFinancialInputs) -> Dict[str, Any]:
    """Run Conservative, Base, Optimistic, and Severe Downside scenarios."""
    configs = {
        "Conservative": {"conversion_rate": base_inp.conversion_rate * 0.80, "monthly_churn_rate": base_inp.monthly_churn_rate * 1.25, "refurbishment_yield": max(0.3, base_inp.refurbishment_yield - 0.10), "fixed_monthly_opex": base_inp.fixed_monthly_opex * 1.10},
        "Base": {},
        "Optimistic": {"conversion_rate": min(0.8, base_inp.conversion_rate * 1.25), "monthly_churn_rate": max(0.015, base_inp.monthly_churn_rate * 0.80), "refurbishment_yield": min(0.90, base_inp.refurbishment_yield + 0.08), "fixed_monthly_opex": base_inp.fixed_monthly_opex * 0.95},
        "Severe Downside": {"conversion_rate": base_inp.conversion_rate * 0.55, "monthly_churn_rate": min(0.25, base_inp.monthly_churn_rate * 1.65), "refurbishment_yield": max(0.25, base_inp.refurbishment_yield - 0.20), "collection_logistics_per_device": base_inp.collection_logistics_per_device * 1.40, "fixed_monthly_opex": base_inp.fixed_monthly_opex * 1.20},
    }
    out = {}
    for name, overrides in configs.items():
        d = asdict(base_inp)
        d.update(overrides)
        res = compute_reality_model(RealityFinancialInputs(**d))
        out[name] = res["summary"]
    return out


def run_sensitivity_analysis(base_inp: RealityFinancialInputs) -> Dict[str, Any]:
    """One-at-a-time sensitivity analysis across 8 key drivers, ranking top 3 profit & cash drivers."""
    base_res = compute_reality_model(base_inp)["summary"]
    base_profit = base_res["total_net_profit"]
    base_cash = base_res["ending_cash"]

    drivers = [
        ("price_per_unit", "Price per Unit", 0.80, 1.20),
        ("monthly_leads", "Monthly Leads (Acquisition)", 0.75, 1.25),
        ("monthly_churn_rate", "Monthly Churn Rate", 0.70, 1.30),
        ("spare_parts_per_device", "Spare Parts COGS", 0.75, 1.25),
        ("collection_logistics_per_device", "Collection & Logistics", 0.75, 1.25),
        ("refurbishment_yield", "Refurbishment Yield", 0.80, 1.15),
        ("monthly_marketing_spend", "Marketing Spend", 0.75, 1.25),
        ("campus_rev_share_pct", "Campus Revenue Share", 0.70, 1.30),
    ]

    impacts = []
    for attr, label, low_m, high_m in drivers:
        d_low = asdict(base_inp)
        d_high = asdict(base_inp)
        val = getattr(base_inp, attr)
        d_low[attr] = type(val)(val * low_m) if isinstance(val, int) else round(val * low_m, 4)
        d_high[attr] = type(val)(val * high_m) if isinstance(val, int) else round(val * high_m, 4)
        if attr == "refurbishment_yield":
            d_high[attr] = min(0.95, d_high[attr])

        s_low = compute_reality_model(RealityFinancialInputs(**d_low))["summary"]
        s_high = compute_reality_model(RealityFinancialInputs(**d_high))["summary"]
        profit_swing = round(abs(s_high["total_net_profit"] - s_low["total_net_profit"]), 2)
        cash_swing = round(abs(s_high["ending_cash"] - s_low["ending_cash"]), 2)
        impacts.append({
            "driver": attr,
            "label": label,
            "low_net_profit": s_low["total_net_profit"],
            "high_net_profit": s_high["total_net_profit"],
            "profit_swing": profit_swing,
            "cash_swing": cash_swing,
        })

    impacts.sort(key=lambda x: x["profit_swing"], reverse=True)
    return {
        "base_net_profit": base_profit,
        "base_ending_cash": base_cash,
        "drivers": impacts,
        "top_3_profit_drivers": [x["label"] for x in impacts[:3]],
        "top_3_cash_drivers": [x["label"] for x in sorted(impacts, key=lambda y: y["cash_swing"], reverse=True)[:3]],
    }


def export_reality_workbook(
    model: Dict[str, Any],
    scenarios: Dict[str, Any],
    sensitivity: Dict[str, Any],
    filename: Optional[str] = None,
) -> Path:
    """Export an editable Excel workbook with live formulas, 4 scenarios, sensitivity, and charts."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    inp = model["inputs"]
    safe = (filename or f"reality_model_{inp['business_name'].replace(' ', '_')}").removesuffix(".xlsx")
    out_path = settings.OUTPUTS_DIR / f"{safe}.xlsx"

    wb = openpyxl.Workbook()
    hdr_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    hdr_font = Font(color="FFFFFF", bold=True, size=11)
    curr_fmt = "#,##0.00"

    # Sheet 1: Assumptions & Funnel
    ws1 = wb.active
    ws1.title = "Assumptions & Funnel"
    ws1["A1"] = f"{inp['business_name']} — Financial Reality Model"
    ws1["A1"].font = Font(bold=True, size=14)
    ws1["A3"], ws1["B3"] = "Parameter", "Value"
    for c in (ws1["A3"], ws1["B3"]):
        c.fill, c.font = hdr_fill, hdr_font

    params = [
        ("Initial Cash", inp["initial_cash"]),
        ("Initial CapEx", inp["initial_capex"]),
        ("Monthly Leads", inp["monthly_leads"]),
        ("Qualified Rate", inp["qualified_lead_rate"]),
        ("Conversion Rate", inp["conversion_rate"]),
        ("Monthly Churn Rate", inp["monthly_churn_rate"]),
        ("Price per Unit", inp["price_per_unit"]),
        ("Monthly Marketing Spend", inp["monthly_marketing_spend"]),
        ("Fixed Monthly OpEx", inp["fixed_monthly_opex"]),
        ("Campus Rev Share %", inp["campus_rev_share_pct"]),
        ("Tax Rate", inp["tax_rate"]),
    ]
    for i, (k, v) in enumerate(params, start=4):
        ws1[f"A{i}"] = k
        ws1[f"B{i}"] = v

    ws1["D3"], ws1["E3"] = "Derived Funnel & Unit KPIs", "Formula"
    for c in (ws1["D3"], ws1["E3"]):
        c.fill, c.font = hdr_fill, hdr_font
    kpis = [
        ("Base New Customers / Mo", "=B6*B7*B8"),
        ("CAC", "=B11/E4"),
        ("Gross Margin % (Model)", model["summary"]["gross_margin_pct"] / 100.0),
        ("LTV", "=(B10*E6)/B9"),
        ("LTV:CAC Ratio", "=E7/E5"),
    ]
    for i, (lbl, val) in enumerate(kpis, start=4):
        ws1[f"D{i}"] = lbl
        ws1[f"E{i}"] = val
        ws1[f"E{i}"].number_format = "0.0%" if "%" in lbl else curr_fmt

    # Sheet 2: Monthly P&L & Cash Flow (with live formulas for GP, EBITDA, EBIT, Net Profit)
    ws2 = wb.create_sheet("Monthly P&L & Cash Flow")
    cols = ["Month", "Active Cust", "Revenue", "COGS", "Gross Profit", "OpEx", "EBITDA", "Depreciation", "EBIT", "Taxes", "Net Profit", "Cash Flow", "Ending Cash"]
    for ci, h in enumerate(cols, start=1):
        c = ws2.cell(row=1, column=ci, value=h)
        c.fill, c.font = hdr_fill, hdr_font
    for ri, r in enumerate(model["monthly"], start=2):
        ws2.cell(row=ri, column=1, value=r["month"])
        ws2.cell(row=ri, column=2, value=r["active_customers"])
        ws2.cell(row=ri, column=3, value=r["revenue"]).number_format = curr_fmt
        ws2.cell(row=ri, column=4, value=r["cogs"]).number_format = curr_fmt
        ws2.cell(row=ri, column=5, value=f"=C{ri}-D{ri}").number_format = curr_fmt
        ws2.cell(row=ri, column=6, value=r["opex"]).number_format = curr_fmt
        ws2.cell(row=ri, column=7, value=f"=E{ri}-F{ri}").number_format = curr_fmt
        ws2.cell(row=ri, column=8, value=r["depreciation"]).number_format = curr_fmt
        ws2.cell(row=ri, column=9, value=f"=G{ri}-H{ri}").number_format = curr_fmt
        ws2.cell(row=ri, column=10, value=f"=MAX(0,I{ri}*'Assumptions & Funnel'!$B$14)").number_format = curr_fmt
        ws2.cell(row=ri, column=11, value=f"=I{ri}-J{ri}").number_format = curr_fmt
        ws2.cell(row=ri, column=12, value=r["cash_flow"]).number_format = curr_fmt
        ws2.cell(row=ri, column=13, value=r["ending_cash"]).number_format = curr_fmt

    ch = LineChart()
    ch.title = "Monthly Cash Balance Trajectory"
    ch.add_data(Reference(ws2, min_col=13, min_row=1, max_row=len(model["monthly"]) + 1), titles_from_data=True)
    ch.set_categories(Reference(ws2, min_col=1, min_row=2, max_row=len(model["monthly"]) + 1))
    ch.width, ch.height = 18, 10
    ws2.add_chart(ch, f"A{len(model['monthly']) + 4}")

    # Sheet 3: 4 Scenarios
    ws3 = wb.create_sheet("4-Scenario Comparison")
    s_hdr = ["Scenario", "Total Revenue", "EBITDA", "Net Profit", "Ending Cash", "Min Cash", "LTV:CAC"]
    for ci, h in enumerate(s_hdr, start=1):
        c = ws3.cell(row=1, column=ci, value=h)
        c.fill, c.font = hdr_fill, hdr_font
    for ri, (sname, svals) in enumerate(scenarios.items(), start=2):
        ws3.cell(row=ri, column=1, value=sname)
        ws3.cell(row=ri, column=2, value=svals["total_revenue"]).number_format = curr_fmt
        ws3.cell(row=ri, column=3, value=svals["total_ebitda"]).number_format = curr_fmt
        ws3.cell(row=ri, column=4, value=svals["total_net_profit"]).number_format = curr_fmt
        ws3.cell(row=ri, column=5, value=svals["ending_cash"]).number_format = curr_fmt
        ws3.cell(row=ri, column=6, value=svals["min_cash_balance"]).number_format = curr_fmt
        ws3.cell(row=ri, column=7, value=svals["ltv_cac_ratio"])

    # Sheet 4: Sensitivity
    ws4 = wb.create_sheet("Sensitivity Analysis")
    for ci, h in enumerate(["Driver", "Low Net Profit", "High Net Profit", "Profit Swing", "Cash Swing"], start=1):
        c = ws4.cell(row=1, column=ci, value=h)
        c.fill, c.font = hdr_fill, hdr_font
    for ri, d in enumerate(sensitivity["drivers"], start=2):
        ws4.cell(row=ri, column=1, value=d["label"])
        ws4.cell(row=ri, column=2, value=d["low_net_profit"]).number_format = curr_fmt
        ws4.cell(row=ri, column=3, value=d["high_net_profit"]).number_format = curr_fmt
        ws4.cell(row=ri, column=4, value=d["profit_swing"]).number_format = curr_fmt
        ws4.cell(row=ri, column=5, value=d["cash_swing"]).number_format = curr_fmt

    for ws in wb.worksheets:
        for col in ws.columns:
            max_l = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(max_l + 4, 14), 34)

    wb.save(str(out_path))
    db.register_generated_file(str(uuid.uuid4()), f"{inp['business_name']} Reality Model", "xlsx", "finance_reality", str(out_path), out_path.stat().st_size, True)
    return out_path
