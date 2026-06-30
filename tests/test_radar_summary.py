import csv
import os
from pathlib import Path


def _write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_build_radar_summary_from_existing_csvs(tmp_path):
    from run_radar import build_radar_summary

    _write_csv(
        tmp_path / "오늘의후보_A.csv",
        ["종목코드", "종목명", "통과엔진_목록", "현재가", "발견일자"],
        [{"종목코드": "000001", "종목명": "Alpha", "통과엔진_목록": "1A", "현재가": "1000", "발견일자": "2026-05-04"}],
    )
    _write_csv(
        tmp_path / "오늘의후보_F.csv",
        ["code", "name", "radar_f_score", "label", "needs_pipeline", "recommended_next_step", "recent_positive_events"],
        [{
            "code": "900001",
            "name": "EarlyCo",
            "radar_f_score": "42.5",
            "label": "Early Growth Candidate",
            "needs_pipeline": "true",
            "recommended_next_step": "pipeline_candidate",
            "recent_positive_events": "공급계약 체결",
        }],
    )

    md = build_radar_summary(tmp_path)

    assert "# 오늘의 Radar 후보 요약" in md
    assert "generated_at:" in md
    assert "included_radars:" in md
    assert "missing_or_stale_radars:" in md
    included_line = md.split("included_radars:")[1].split("\n")[0].strip()
    assert "A" in included_line
    assert "F" in included_line
    # B/C/D/E are missing
    assert "Radar B (file missing)" in md
    assert "Radar E (file missing)" in md
    assert "| Radar A | 1 | 1 |" in md
    assert "| Radar F | 1 | 1 |" in md
    assert "Alpha (000001)" in md
    assert "EarlyCo (900001)" in md
    assert "공급계약 체결" in md
    assert "## Pipeline 우선 후보" in md


def test_build_radar_summary_handles_missing_csvs(tmp_path):
    from run_radar import build_radar_summary

    md = build_radar_summary(tmp_path)

    assert "| Radar A | 0 | 0 |" in md
    assert "| - | 후보 없음 | - | - | - |" in md
    assert "missing_or_stale_radars:" in md
    assert "Radar A (file missing)" in md


def test_build_radar_summary_shows_stale_radars(tmp_path):
    from run_radar import build_radar_summary

    _write_csv(
        tmp_path / "오늘의후보_A.csv",
        ["종목코드", "종목명"],
        [{"종목코드": "000001", "종목명": "Alpha"}],
    )
    _write_csv(
        tmp_path / "오늘의후보_B.csv",
        ["종목코드", "종목명"],
        [{"종목코드": "000002", "종목명": "Beta"}],
    )
    # Make B stale (more than 24h old)
    stale_time = 86400 * 2  # 2 days ago
    b_path = tmp_path / "오늘의후보_B.csv"
    os.utime(b_path, (b_path.stat().st_atime, b_path.stat().st_mtime - stale_time))

    md = build_radar_summary(tmp_path)

    included_line = md.split("included_radars:")[1].split("\n")[0].strip()
    assert "A" in included_line
    assert "B" not in included_line
    stale_line = md.split("missing_or_stale_radars:")[1].split("\n")[0].strip()
    assert "Radar B (stale," in stale_line


def test_write_radar_summary_does_not_touch_csvs(tmp_path):
    from run_radar import write_radar_summary

    csv_path = tmp_path / "오늘의후보_B.csv"
    _write_csv(
        csv_path,
        ["종목코드", "종목명", "통과엔진_목록"],
        [{"종목코드": "000002", "종목명": "Beta", "통과엔진_목록": "1B"}],
    )
    before = csv_path.read_text(encoding="utf-8-sig")

    out = write_radar_summary(tmp_path, tmp_path / "오늘의후보_요약.md")

    assert out.exists()
    assert csv_path.read_text(encoding="utf-8-sig") == before
    assert "Beta (000002)" in out.read_text(encoding="utf-8")


def test_summary_only_cli_skips_radar_execution(monkeypatch, tmp_path):
    import run_radar

    called = {"run": False}

    def fake_run_selected(radars):
        called["run"] = True

    monkeypatch.setattr(run_radar, "run_selected_radars", fake_run_selected)
    monkeypatch.setattr(run_radar, "write_radar_summary", lambda: tmp_path / "오늘의후보_요약.md")
    monkeypatch.setattr("sys.argv", ["run_radar.py", "--summary-only"])

    run_radar.main()

    assert called["run"] is False


def test_refresh_radar_summary_script_exists():
    script = Path(__file__).resolve().parent.parent / "scripts" / "refresh_radar_summary.py"
    assert script.exists(), "scripts/refresh_radar_summary.py must exist"


def test_refresh_radar_summary_script_uses_allowlist_only():
    script = Path(__file__).resolve().parent.parent / "scripts" / "refresh_radar_summary.py"
    src = script.read_text(encoding="utf-8")
    assert "write_radar_summary" in src
    assert "run_selected_radars" not in src, "refresh script must not re-run screeners"
