"""Tests for NEC Advanced Track & E-Summit Command Center (all 8 modules + API)."""
from __future__ import annotations

from pathlib import Path
import time
import pytest
from fastapi.testclient import TestClient

import nec.storage as nec_storage
from app.server import app
from nec.command_center import (
    ARENA_FORMATS,
    RESTRICTION_MODES,
    allocate_and_rotate_roles,
    evaluate_submission_with_judge,
    generate_surprise_twist,
    get_performance_dashboard,
    get_persisted_rotation_step,
    ingest_nec_knowledge,
    run_ecell_operations_plan,
    run_finals_simulation,
    seed_team_roster,
)


def _use_isolated_nec_db(tmp_path: Path, monkeypatch) -> None:
    test_db = tmp_path / "nec_test.db"
    monkeypatch.setattr(nec_storage, "_db_path", lambda: test_db)
    nec_storage.init_nec_db()


def test_team_roster_18_members_and_rotation(tmp_path: Path, monkeypatch) -> None:
    _use_isolated_nec_db(tmp_path, monkeypatch)
    members = seed_team_roster(count=18)
    assert len(members) == 18

    rot0 = allocate_and_rotate_roles(rotation_step=0)
    rot1 = allocate_and_rotate_roles(rotation_step=1)
    assert rot0["team_size"] == 18
    assert sum(1 for a in rot0["assignments"] if a["is_backup_member"]) >= 3
    assert rot0["assignments"][0]["assigned_role"] != rot1["assignments"][0]["assigned_role"]


def test_ecell_operations_budget_crisis_and_semester(tmp_path: Path, monkeypatch) -> None:
    _use_isolated_nec_db(tmp_path, monkeypatch)
    plan = run_ecell_operations_plan(
        event_name="E-Summit 2026 Mock",
        expected_footfall=2500,
        ticket_price_inr=300.0,
        sponsorship_target_inr=400000.0,
        fixed_ops_cost_inr=250000.0,
        team_size=18,
        crisis_scenario="Title sponsor pulls out 48h prior",
    )
    assert plan["budget_summary"]["total_revenue_inr"] > 0
    assert plan["budget_summary"]["break_even_tickets"] >= 1
    assert len(plan["sponsorship_tiers"]) >= 3
    assert len(plan["departments"]) >= 4
    assert "Title sponsor pulls out" in plan["crisis_contingency"]
    assert len(plan["semester_ecosystem_plan"]) >= 3


def test_judge_simulator_and_improvement_delta(tmp_path: Path, monkeypatch) -> None:
    _use_isolated_nec_db(tmp_path, monkeypatch)
    weak = evaluate_submission_with_judge(
        module="case_battle",
        scenario_title="Campus Logistics Case",
        scenario_prompt="Fix 14% EBITDA drop.",
        submission_text="We will cut costs and grow revenue.",
        restriction_mode="no_ai_no_internet",
        use_llm=False,
    )
    strong = evaluate_submission_with_judge(
        module="case_battle",
        scenario_title="Campus Logistics Case",
        scenario_prompt="Fix 14% EBITDA drop.",
        submission_text=(
            "1. Unit economics: LTV INR 4,200 vs CAC INR 900 (4.6x), gross margin 38%. "
            "2. Fleet utilization: raise from 52% to 74% via dynamic zone batching, saving INR 1.8L/month. "
            "3. Risk & contingency: fuel spike hedge + 2 backup vendors, 90-day milestone cadence with SLA."
        ),
        restriction_mode="no_ai_no_internet",
        use_llm=False,
    )
    assert strong["overall_score"] > weak["overall_score"]
    assert strong["improvement_delta"] > 0
    assert len(strong["follow_up_questions"]) >= 2

    twist = generate_surprise_twist("Fix 14% EBITDA drop.", use_llm=False)
    assert "SURPRISE CONSTRAINT" in twist["twist"]


def test_finals_simulator_restriction_modes(tmp_path: Path, monkeypatch) -> None:
    _use_isolated_nec_db(tmp_path, monkeypatch)
    members = seed_team_roster(count=15)
    member_ids = [m["id"] for m in members[:5]]

    for mode in ("no_device_pen_paper", "no_ai_no_internet"):
        assert mode in RESTRICTION_MODES
        res = run_finals_simulation(
            title=f"Finals {mode}",
            restriction_mode=mode,
            member_ids=member_ids,
            round_submissions=[
                {"round_title": "R1 Case", "prompt": "Case", "submission_text": "TAM 500 Cr, CAC INR 400, 90-day pilot, risk mitigation."},
                {"round_title": "R2 Duel", "prompt": "Duel", "submission_text": "Margin 32%, BATNA floor INR 3L, SLA contingency."},
            ],
            use_llm=False,
        )
        assert res["restriction_mode"] == mode
        assert res["final_report"]["overall_team_score"] > 0
        assert len(res["rounds"]) == 2
        assert res["final_report"]["team_size"] == 5


def test_nec_vault_provenance_and_dashboard(tmp_path: Path, monkeypatch) -> None:
    _use_isolated_nec_db(tmp_path, monkeypatch)
    for prov in ("verified_official", "historical_account", "generated_practice"):
        entry = ingest_nec_knowledge(
            title=f"Sample {prov}",
            content="NEC prep notes on unit economics, sponsorship tiers, and offline execution.",
            provenance=prov,
            source_label="Unit Test",
        )
        assert entry["provenance"] == prov

    dash = get_performance_dashboard()
    assert "next_recommended_task" in dash


def test_arena_formats_have_historical_disclaimer() -> None:
    for key, fmt in ARENA_FORMATS.items():
        assert "historical" in fmt["disclaimer"].lower(), f"{key} missing historical disclaimer"


def test_command_center_api_endpoints(tmp_path: Path, monkeypatch) -> None:
    _use_isolated_nec_db(tmp_path, monkeypatch)
    client = TestClient(app)

    r_seed = client.post("/api/nec/command-center/team/seed", json={"count": 16})
    assert r_seed.status_code == 200
    assert r_seed.json()["count"] == 16

    r_rot = client.post("/api/nec/command-center/team/rotate", json={"rotation_step": 2})
    assert r_rot.status_code == 200
    assert r_rot.json()["team_size"] == 16

    r_judge = client.post(
        "/api/nec/command-center/judge-evaluate",
        json={
            "module": "corporate_duel",
            "scenario_title": "API Duel",
            "scenario_prompt": "Defend margin.",
            "submission_text": "1. Gross margin 40%, CAC INR 500, payback 3 months. 2. Risk contingency with backup supplier.",
            "restriction_mode": "no_device_pen_paper",
            "use_llm": False,
        },
    )
    assert r_judge.status_code == 200
    assert r_judge.json()["overall_score"] > 0

    r_over = client.get("/api/nec/command-center/overview")
    assert r_over.status_code == 200
    body = r_over.json()
    assert len(body["members"]) == 16
    assert body["dashboard"]["attempts_count"] >= 1
    assert body["rotation_step"] == 2
    assert body["role_assignments"]["rotation_step"] == 2

    # Repeated overview or non-incrementing rotate must NOT skip rotation steps
    r_over_2 = client.get("/api/nec/command-center/overview")
    assert r_over_2.json()["rotation_step"] == 2

    r_rot_inc = client.post("/api/nec/command-center/team/rotate", json={"increment": True})
    assert r_rot_inc.status_code == 200
    assert r_rot_inc.json()["rotation_step"] == 3
    assert get_persisted_rotation_step() == 3


def test_restriction_modes_transparency_metadata() -> None:
    assert RESTRICTION_MODES["no_device_pen_paper"]["enforcement_type"] == "procedural + post_submission_ai_only"
    assert any("procedural" in p.lower() for p in RESTRICTION_MODES["no_device_pen_paper"]["procedural_controls"])
    assert RESTRICTION_MODES["no_ai_no_internet"]["ai_allowed"] is False
    assert any("procedural" in p.lower() for p in RESTRICTION_MODES["no_ai_no_internet"]["procedural_controls"])
    assert RESTRICTION_MODES["offline_vbi_allowed"]["ai_allowed"] is True
    assert len(RESTRICTION_MODES["offline_vbi_allowed"]["permitted_tools"]) >= 3


@pytest.mark.slow_llm
def test_nec_command_center_real_qwen_judge(tmp_path: Path, monkeypatch) -> None:
    _use_isolated_nec_db(tmp_path, monkeypatch)
    t0 = time.perf_counter()
    res = evaluate_submission_with_judge(
        module="ace_the_case",
        scenario_title="Real Qwen Judge Acceptance",
        scenario_prompt="Improve campus delivery unit economics by 20% in 60 days.",
        submission_text="1. Raise AOV to INR 240 via bundles, batch 3 orders/rider cutting delivery cost to INR 18. 2. CAC INR 110, LTV INR 1400. 3. Contingency: 2 backup riders.",
        restriction_mode="no_ai_no_internet",
        use_llm=True,
    )
    elapsed = round(time.perf_counter() - t0, 2)
    assert res["overall_score"] > 0
    assert len(res["follow_up_questions"]) >= 2
    assert elapsed < 90.0
