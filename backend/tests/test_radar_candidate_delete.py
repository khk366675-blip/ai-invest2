import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import backend.main as main


@pytest.fixture()
def radar_client(tmp_path, monkeypatch):
    radar_dir = tmp_path / "radar"
    radar_dir.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(main, "RADAR", radar_dir)
    monkeypatch.setattr(main, "BASE", tmp_path)
    return TestClient(main.app), radar_dir, data_dir


def _write_candidate(path, code="123456", name="테스트후보"):
    pd.DataFrame([
        {"code": code, "name": name, "radar": path.stem[-1], "score": "42"},
        {"code": "999999", "name": "잔여후보", "radar": path.stem[-1], "score": "12"},
    ]).to_csv(path, index=False, encoding="utf-8-sig")


def test_delete_radar_e_candidate_by_code_and_name(radar_client):
    client, radar_dir, data_dir = radar_client
    csv_path = radar_dir / "오늘의후보_E.csv"
    _write_candidate(csv_path)

    res = client.request(
        "DELETE",
        "/radar/candidates",
        json={"radar": "E", "code": "123456", "name": "테스트후보"},
    )

    assert res.status_code == 200
    body = res.json()
    assert body["removed_rows"] == 1
    assert body["remaining_rows"] == 1

    df = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    assert df["code"].tolist() == ["999999"]

    log_rows = json.loads((data_dir / "radar_removed_candidates.json").read_text(encoding="utf-8"))
    assert log_rows[-1]["radar"] == "E"
    assert log_rows[-1]["reason"] == "user_removed_from_radar_ui"


def test_delete_radar_f_candidate_by_name_when_code_missing(radar_client):
    client, radar_dir, _ = radar_client
    csv_path = radar_dir / "오늘의후보_F.csv"
    _write_candidate(csv_path, code="", name="이름삭제")

    res = client.request(
        "DELETE",
        "/radar/candidates",
        json={"radar": "F", "name": "이름삭제"},
    )

    assert res.status_code == 200
    assert res.json()["remaining_rows"] == 1


def test_delete_radar_a_is_rejected(radar_client):
    client, radar_dir, _ = radar_client
    _write_candidate(radar_dir / "오늘의후보_A.csv")

    res = client.request(
        "DELETE",
        "/radar/candidates",
        json={"radar": "A", "code": "123456", "name": "테스트후보"},
    )

    assert res.status_code == 403
    assert "high-risk Radar E/F" in res.json()["detail"]


def test_delete_missing_candidate_returns_404(radar_client):
    client, radar_dir, _ = radar_client
    _write_candidate(radar_dir / "오늘의후보_E.csv")

    res = client.request(
        "DELETE",
        "/radar/candidates",
        json={"radar": "E", "code": "000001", "name": "없는후보"},
    )

    assert res.status_code == 404


def test_delete_radar_path_traversal_is_rejected(radar_client):
    client, _, _ = radar_client

    res = client.request(
        "DELETE",
        "/radar/candidates",
        json={"radar": "../E", "code": "123456"},
    )

    assert res.status_code == 403
