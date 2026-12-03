"""Business Model Reality Checks & Evidence/Assumption Intelligence."""
from dataclasses import asdict
from typing import Any, Dict, List

from finance.reality_engine import RealityFinancialInputs, compute_reality_model


def run_reality_checks(model: Dict[str, Any]) -> Dict[str, Any]:
    """Audit a financial model for commercial plausibility traps without silently altering inputs."""
    inp_dict = model["inputs"]
    summary = model["summary"]
    monthly = model["monthly"]
    warnings: List[Dict[str, Any]] = []

    def flag(code: str, severity: str, explanation: str, correction_effect: str) -> None:
        warnings.append({
            "code": code,
            "severity": severity,
            "explanation": explanation,
            "correction_effect": correction_effect,
        })

    # 1. Implausibly high LTV:CAC
    ltv_cac = summary.get("ltv_cac_ratio", 0.0)
    if ltv_cac > 8.0:
        adj_d = dict(inp_dict)
        adj_d["monthly_churn_rate"] = max(inp_dict["monthly_churn_rate"], 0.08)
        adj_d["monthly_marketing_spend"] = inp_dict["monthly_marketing_spend"] * 1.5
        adj_s = compute_reality_model(RealityFinancialInputs(**adj_d))["summary"]
        flag(
            "IMPLAUSIBLE_LTV_CAC",
            "high",
            f"LTV:CAC is {ltv_cac}x (> 8x threshold), which typically understates churn or CAC.",
            f"At 8% churn & +50% marketing spend, LTV:CAC drops to {adj_s['ltv_cac_ratio']}x and Net Profit becomes {adj_s['total_net_profit']:,.0f}.",
        )

    # 2. Acquisition without a conversion funnel
    if inp_dict.get("monthly_leads", 0) <= 0 or (inp_dict.get("qualified_lead_rate", 1.0) >= 0.99 and inp_dict.get("conversion_rate", 1.0) >= 0.99):
        flag(
            "MISSING_CONVERSION_FUNNEL",
            "high",
            "Customer acquisition lacks a realistic lead -> qualified -> conversion funnel.",
            "Applying a 50% qualification rate and 30% close rate reduces new customers by 85% unless leads scale.",
        )

    # 3 & 4. Customer vs Refurbished Device Supply Capacity
    peak_cust = max(r["active_customers"] for r in monthly)
    avg_refurb = sum(r["refurbished_units"] for r in monthly) / max(1, len(monthly))
    if peak_cust > (avg_refurb + inp_dict.get("starting_customers", 0)) * 2.5:
        flag(
            "CAPACITY_SUPPLY_MISMATCH",
            "medium",
            f"Peak active customers ({peak_cust:.0f}) exceed steady-state monthly refurbished supply ({avg_refurb:.1f} units/mo) by >2.5x.",
            "Either increase monthly_devices_collected or source corporate IT-park inventory to prevent stockouts.",
        )

    # 5. Unrealistic gross margins for physical hardware/logistics
    gm = summary.get("gross_margin_pct", 0.0)
    if gm > 75.0:
        flag(
            "UNREALISTIC_PHYSICAL_MARGIN",
            "medium",
            f"Gross margin is {gm}% (> 75%), unusually high for physical collection, logistics, and refurbishment.",
            "Adding realistic spare parts & reverse-logistics costs reduces gross margin toward 45-65%.",
        )
    elif gm < 25.0:
        flag(
            "LOW_GROSS_MARGIN",
            "high",
            f"Gross margin is {gm}% (< 25%), leaving insufficient room to cover fixed OpEx.",
            "Increase pricing, improve refurbishment yield, or lower logistics cost per device.",
        )

    # 6. Missing CapEx or Working Capital
    if inp_dict.get("initial_capex", 0) <= 0:
        flag(
            "MISSING_CAPEX",
            "high",
            "Initial CapEx is 0; physical refurbishment/storage requires tools, test benches, and wiping stations.",
            "Allocating INR 180,000 initial CapEx lowers starting cash immediately and adds monthly depreciation.",
        )
    if inp_dict.get("receivables_days", 0) == 0 and inp_dict.get("inventory_holding_days", 0) == 0:
        flag(
            "MISSING_WORKING_CAPITAL",
            "medium",
            "Receivables and inventory holding days are both 0, overstating operating cash flow.",
            "Modeling 15-day receivables + 20-day inventory ties up working capital during growth.",
        )

    # 7. Break-even consistency
    be_units = summary.get("breakeven_units_monthly")
    if be_units is None or be_units <= 0:
        flag(
            "INVALID_BREAKEVEN",
            "high",
            "Contribution margin is non-positive; venture never breaks even at current unit pricing/costs.",
            "Raise unit price or cut variable cost below price_per_unit.",
        )

    # 8. Profitability hiding cash-flow insolvency
    if summary.get("total_net_profit", 0) > 0 and summary.get("min_cash_balance", 0) < 0:
        flag(
            "PROFITABLE_BUT_INSOLVENT",
            "high",
            f"Model shows positive Net Profit ({summary['total_net_profit']:,.0f}) but hits negative cash ({summary['min_cash_balance']:,.0f} in Month {summary['min_cash_month']}).",
            "Increase initial_cash/grants (e.g. SISFS/NIDHI-PRAYAS) or phase CapEx to avoid a cash-flow crunch.",
        )

    return {
        "passed": len(warnings) == 0,
        "warning_count": len(warnings),
        "warnings": warnings,
    }


def build_assumption_register(inp: RealityFinancialInputs) -> List[Dict[str, Any]]:
    """Classify every key business input by evidence tier, confidence, source, and validation plan."""
    return [
        {"parameter": "tax_rate", "value": f"{inp.tax_rate*100:.0f}%", "classification": "Verified fact", "confidence": "High", "source": "06_indian_startup_ecosystem_and_funding.md / Indian corporate tax baseline", "validation_needed": "Confirm DPIIT 80-IAC tax holiday eligibility."},
        {"parameter": "campus_rev_share_pct", "value": f"{inp.campus_rev_share_pct*100:.0f}%", "classification": "Source-backed estimate", "confidence": "Medium", "source": "07_ecell_and_event_management.md (E-Cell & campus partnership norms)", "validation_needed": "Sign pilot MOU with 2 campus administrations."},
        {"parameter": "monthly_leads", "value": inp.monthly_leads, "classification": "Working assumption", "confidence": "Medium", "source": "Campus E-Cell outreach capacity estimate", "validation_needed": "Run 14-day campus landing-page smoke test."},
        {"parameter": "qualified_lead_rate", "value": f"{inp.qualified_lead_rate*100:.0f}%", "classification": "Working assumption", "confidence": "Medium", "source": "Internal funnel assumption", "validation_needed": "Measure actual student/lab sign-up qualification."},
        {"parameter": "conversion_rate", "value": f"{inp.conversion_rate*100:.0f}%", "classification": "Working assumption", "confidence": "Low-Medium", "source": "Internal funnel assumption", "validation_needed": "Validate with 30 paid pilot leases."},
        {"parameter": "monthly_churn_rate", "value": f"{inp.monthly_churn_rate*100:.1f}%", "classification": "Working assumption", "confidence": "Medium", "source": "Semester-aligned student lease turnover", "validation_needed": "Track Cohort Month-1 to Month-6 retention."},
        {"parameter": "refurbishment_yield", "value": f"{inp.refurbishment_yield*100:.0f}%", "classification": "Unknown / requires validation", "confidence": "Low", "source": "Requires physical audit of campus e-waste batch", "validation_needed": "Grade first 100 collected campus devices."},
        {"parameter": "collection_logistics_per_device", "value": f"INR {inp.collection_logistics_per_device}", "classification": "Working assumption", "confidence": "Medium", "source": "Local intra-city pickup estimate", "validation_needed": "Obtain 3 quotes from CPCB-authorized logistics partners."},
        {"parameter": "spare_parts_per_device", "value": f"INR {inp.spare_parts_per_device}", "classification": "Unknown / requires validation", "confidence": "Low", "source": "Blended RAM/SSD/battery replacement estimate", "validation_needed": "Benchmark BOM cost on 25 refurbished laptops."},
        {"parameter": "initial_capex", "value": f"INR {inp.initial_capex:,.0f}", "classification": "Source-backed estimate", "confidence": "Medium", "source": "Refurbishment bench + data-wiping & initial spares", "validation_needed": "Finalize vendor quotes before seed disbursement."},
    ]
