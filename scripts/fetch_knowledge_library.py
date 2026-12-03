"""Fetch legally downloadable, reputable business & startup reference documents for offline Knowledge Vault."""
import html
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.config import settings
from retrieval.engine import retrieval_engine

DOWNLOAD_DATE = "2026-12-03"

# Curated list of reputable, open-access reference sources
SOURCES = [
    # --- Startup Strategy & Ideas (Paul Graham Essays - static HTML) ---
    ("startup_strategy", "pg_startup_ideas.md", "How to Get Startup Ideas", "Paul Graham", "2012-11", "https://paulgraham.com/startupideas.html"),
    ("startup_strategy", "pg_do_things_unscalable.md", "Do Things that Don't Scale", "Paul Graham", "2013-07", "https://paulgraham.com/ds.html"),
    ("startup_strategy", "pg_startup_growth.md", "Startup = Growth", "Paul Graham", "2012-09", "https://paulgraham.com/growth.html"),
    ("startup_strategy", "pg_default_alive.md", "Default Alive or Default Dead?", "Paul Graham", "2015-10", "https://paulgraham.com/aord.html"),
    ("startup_strategy", "pg_ramen_profitable.md", "Ramen Profitable", "Paul Graham", "2009-07", "https://paulgraham.com/ramenprofitable.html"),
    ("startup_strategy", "pg_schlep_blindness.md", "Schlep Blindness", "Paul Graham", "2012-01", "https://paulgraham.com/schlep.html"),
    ("startup_strategy", "pg_organic_ideas.md", "Organic Startup Ideas", "Paul Graham", "2010-04", "https://paulgraham.com/organic.html"),
    ("finance_vc", "pg_how_to_fundraise.md", "How to Raise Money", "Paul Graham", "2013-09", "https://paulgraham.com/fr.html"),
    ("finance_vc", "pg_investor_herd.md", "Investor Herd Dynamics", "Paul Graham", "2013-08", "https://paulgraham.com/herd.html"),
    ("finance_vc", "pg_equity_equation.md", "The Equity Equation", "Paul Graham", "2007-07", "https://paulgraham.com/equity.html"),
    ("startup_strategy", "pg_maker_schedule.md", "Maker's Schedule, Manager's Schedule", "Paul Graham", "2009-07", "https://paulgraham.com/makersschedule.html"),
    ("startup_strategy", "pg_relentlessly_resourceful.md", "Relentlessly Resourceful", "Paul Graham", "2009-03", "https://paulgraham.com/relres.html"),

    # --- Indian Startup Ecosystem & Government Schemes ---
    ("indian_ecosystem", "wiki_startup_india.md", "Startup India Initiative", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/summary/Startup_India"),
    ("indian_ecosystem", "startup_india_portal.md", "Startup India Official Portal Overview", "DPIIT, Govt. of India", "2026", "https://www.startupindia.gov.in/content/sih/en/about-us.html"),
    ("indian_ecosystem", "msme_ministry_overview.md", "Ministry of MSME Schemes Overview", "Ministry of MSME, Govt. of India", "2026", "https://msme.gov.in/know-about-msme"),
    ("indian_ecosystem", "sidbi_overview.md", "SIDBI MSME & Startup Financing", "SIDBI / Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/summary/Small_Industries_Development_Bank_of_India"),
    ("indian_ecosystem", "aim_niti_aayog.md", "Atal Innovation Mission (AIM)", "NITI Aayog / Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/summary/Atal_Innovation_Mission"),

    # --- Business Strategy, Finance, Marketing, Market Research, VC, Events (Wikipedia REST Plain/HTML extracts) ---
    ("startup_strategy", "bmc_reference.md", "Business Model Canvas", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Business_Model_Canvas"),
    ("startup_strategy", "value_prop_reference.md", "Value Proposition", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Value_proposition"),
    ("startup_strategy", "porters_five_forces_ref.md", "Porter's Five Forces Analysis", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Porter%27s_five_forces_analysis"),
    ("startup_strategy", "swot_analysis_ref.md", "SWOT Analysis", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/SWOT_analysis"),
    ("startup_strategy", "pestle_analysis_ref.md", "PEST Analysis (PESTLE)", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/PEST_analysis"),
    ("startup_strategy", "lean_startup_ref.md", "Lean Startup Methodology", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Lean_startup"),
    ("startup_strategy", "mvp_reference.md", "Minimum Viable Product (MVP)", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Minimum_viable_product"),
    ("finance_vc", "venture_capital_ref.md", "Venture Capital", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Venture_capital"),
    ("finance_vc", "angel_investor_ref.md", "Angel Investor", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Angel_investor"),
    ("finance_vc", "term_sheet_ref.md", "Term Sheet", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Term_sheet"),
    ("finance_vc", "financial_modeling_ref.md", "Financial Modeling", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Financial_modeling"),
    ("finance_vc", "break_even_ref.md", "Break-Even (Economics)", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Break-even_(economics)"),
    ("finance_vc", "cac_ltv_ref.md", "Customer Acquisition Cost & Lifetime Value", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Customer_acquisition_cost"),
    ("finance_vc", "customer_lifetime_value_ref.md", "Customer Lifetime Value", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Customer_lifetime_value"),
    ("marketing_sales", "gtm_strategy_ref.md", "Go-to-Market Strategy", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Go-to-market"),
    ("marketing_sales", "market_research_ref.md", "Market Research", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Market_research"),
    ("marketing_sales", "tam_sam_som_ref.md", "Total Addressable Market (TAM)", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Total_addressable_market"),
    ("marketing_sales", "pitch_deck_ref.md", "Pitch (Filmmaking / Startup Presentation)", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Elevator_pitch"),
    ("operations_events", "event_management_ref.md", "Event Management", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Event_management"),
    ("operations_events", "sponsorship_ref.md", "Sponsorship (Commercial)", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Sponsorship_(commercial)"),
    ("operations_events", "case_study_method_ref.md", "Case Study Method", "Wikipedia (CC-BY-SA)", "2026", "https://en.wikipedia.org/api/rest_v1/page/mobile-sections/Case_study"),
]


def _clean_html(raw: str) -> str:
    text = re.sub(r"<script[^>]*>.*?</script>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<(br|p|div|li|h[1-6]|tr)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    return "\n\n".join(ln for ln in lines if len(ln) > 25)


def main() -> None:
    headers = {"User-Agent": "V-Business-Intelligence/1.0 (Offline Educational Research)"}
    downloaded = []
    skipped = []

    with httpx.Client(timeout=10.0, follow_redirects=True, headers=headers) as client:
        for category, fname, title, publisher, pub_date, url in SOURCES:
            target_dir = settings.KNOWLEDGE_LIBRARY_DIR / category
            target_dir.mkdir(parents=True, exist_ok=True)
            out_path = target_dir / fname
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    skipped.append((title, url, f"HTTP {resp.status_code}"))
                    continue

                ctype = resp.headers.get("content-type", "")
                if "json" in ctype:
                    data = resp.json()
                    parts = []
                    if "extract" in data:
                        parts.append(data["extract"])
                    if "lead" in data:
                        for sec in data["lead"].get("sections", []):
                            parts.append(_clean_html(sec.get("text", "")))
                    if "remaining" in data:
                        for sec in data["remaining"].get("sections", [])[:12]:
                            heading = sec.get("line", "")
                            body = _clean_html(sec.get("text", ""))
                            if body:
                                parts.append(f"## {heading}\n\n{body}" if heading else body)
                    body_text = "\n\n".join(p for p in parts if p.strip())
                else:
                    body_text = _clean_html(resp.text)

                if len(body_text) < 200:
                    skipped.append((title, url, "Content too short (<200 chars)"))
                    continue

                md_content = (
                    f"# {title}\n\n"
                    f"- **Publisher:** {publisher}\n"
                    f"- **Publication / Revision Date:** {pub_date}\n"
                    f"- **Download Date:** {DOWNLOAD_DATE}\n"
                    f"- **Source URL:** {url}\n\n"
                    f"---\n\n{body_text[:18000]}\n"
                )
                out_path.write_text(md_content, encoding="utf-8")
                downloaded.append((category, fname, title, publisher, pub_date, url))
                print(f"[OK] {category}/{fname} ({len(md_content)} bytes)")
            except Exception as exc:
                skipped.append((title, url, str(exc)))
                print(f"[SKIP] {fname}: {exc}")

    # Record skipped URLs
    skip_md = "# Skipped / Unavailable Sources\n\n"
    for t, u, reason in skipped:
        skip_md += f"- **{t}** ({u}): `{reason}`\n"
    (settings.KNOWLEDGE_LIBRARY_DIR / "SKIPPED_SOURCES.md").write_text(skip_md, encoding="utf-8")

    # Append downloaded items to SOURCE_INVENTORY.md
    inv_path = settings.KNOWLEDGE_LIBRARY_DIR / "SOURCE_INVENTORY.md"
    existing = inv_path.read_text(encoding="utf-8") if inv_path.exists() else "# Knowledge Vault Inventory\n"
    if "## Expanded Downloaded Sources" not in existing:
        existing += f"\n## Expanded Downloaded Sources (Fetched {DOWNLOAD_DATE})\n\n| Category | File | Title | Publisher | Pub Date | Source URL |\n|---|---|---|---|---|---|\n"
    for cat, fn, t, pub, pd, u in downloaded:
        existing += f"| {cat} | `{fn}` | {t} | {pub} | {pd} | {u} |\n"
    inv_path.write_text(existing, encoding="utf-8")

    print(f"\nDownloaded: {len(downloaded)}, Skipped: {len(skipped)}")
    print("Reindexing Knowledge Vault...")
    idx_res = retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)
    print("Index result:", idx_res)
    print("Vault stats:", retrieval_engine.stats())


if __name__ == "__main__":
    main()
