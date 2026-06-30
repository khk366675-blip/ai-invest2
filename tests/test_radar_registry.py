"""Tests for Radar CSV → candidate_registry.csv merge."""

import csv
from pathlib import Path

import pytest


class TestRadarRegistryMerge:
    def test_radar_abcd_format_csv_merged_into_registry(self, tmp_path, monkeypatch):
        """Radar A~D 형식(종목코드/종목명) CSV가 registry에 반영된다."""
        from portfolio.registry import build_registry, _merge_radar_candidates, CandidateRecord
        from config import RADAR_PATH

        radar_dir = tmp_path / "radar"
        radar_dir.mkdir()
        csv_path = radar_dir / "오늘의후보_A.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["종목코드", "종목명"])
            writer.writeheader()
            writer.writerow({"종목코드": "005930", "종목명": "삼성전자"})
            writer.writerow({"종목코드": "000660", "종목명": "SK하이닉스"})

        monkeypatch.setattr("portfolio.registry.RADAR_PATH", radar_dir)

        latest: dict[str, CandidateRecord] = {}
        _merge_radar_candidates(latest)

        assert len(latest) == 2
        assert latest["005930"].values["name"] == "삼성전자"
        assert latest["000660"].values["name"] == "SK하이닉스"
        assert latest["005930"].values["action"] == "data_required"
        assert latest["005930"].values["status"] == "radar_candidate"

    def test_radar_ef_format_csv_merged_into_registry(self, tmp_path, monkeypatch):
        """Radar E/F 형식(code/name) CSV가 registry에 반영된다."""
        from portfolio.registry import build_registry, _merge_radar_candidates, CandidateRecord
        from config import RADAR_PATH

        radar_dir = tmp_path / "radar"
        radar_dir.mkdir()
        csv_path = radar_dir / "오늘의후보_E.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["code", "name"])
            writer.writeheader()
            writer.writerow({"code": "377300", "name": "카이바이오"})
            writer.writerow({"code": "402340", "name": "SK스퀘어"})

        monkeypatch.setattr("portfolio.registry.RADAR_PATH", radar_dir)

        latest: dict[str, CandidateRecord] = {}
        _merge_radar_candidates(latest)

        assert len(latest) == 2
        assert latest["377300"].values["name"] == "카이바이오"
        assert latest["402340"].values["name"] == "SK스퀘어"
        assert latest["377300"].values["action"] == "data_required"

    def test_debate_result_takes_precedence_over_radar_csv(self, tmp_path, monkeypatch):
        """동일 종목이 debate 결과와 Radar CSV에 모두 있으면 debate 결과가 우선한다."""
        from portfolio.registry import build_registry, _merge_radar_candidates, CandidateRecord
        from datetime import datetime

        radar_dir = tmp_path / "radar"
        radar_dir.mkdir()
        csv_path = radar_dir / "오늘의후보_A.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["종목코드", "종목명"])
            writer.writeheader()
            writer.writerow({"종목코드": "005930", "종목명": "삼성전자"})

        monkeypatch.setattr("portfolio.registry.RADAR_PATH", radar_dir)

        # Simulate existing debate result
        latest: dict[str, CandidateRecord] = {
            "005930": CandidateRecord(
                values={
                    "code": "005930",
                    "name": "삼성전자_Debate",
                    "date": "2026-01-01",
                    "action": "include",
                    "include": "true",
                    "weight_pct": "5.0",
                    "watch_weight_pct": "0",
                    "conviction": "high",
                    "status": "active",
                    "sector": "",
                    "theme": "",
                    "risk_tags": "",
                    "report_mode": "",
                    "quality_grade": "",
                    "quality_score": "",
                    "quality_score_source": "",
                    "investment_score": "",
                    "optionality_score": "",
                    "risk_score": "",
                    "max_position_pct": "",
                    "key_issues": "",
                    "monitoring_triggers": "",
                    "risk_summary": "",
                    "source_file": "/debate/005930.md",
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                },
                sort_key=("2026-01-01", 999.0, "/debate/005930.md"),
            )
        }
        _merge_radar_candidates(latest)

        assert len(latest) == 1
        assert latest["005930"].values["name"] == "삼성전자_Debate"
        assert latest["005930"].values["action"] == "include"

    def test_radar_csv_13_candidates_end_to_end(self, tmp_path, monkeypatch):
        """A~F CSV에 13개 후보가 있으면 registry에 13개가 반영된다."""
        from portfolio.registry import build_registry
        from config import CANDIDATE_REGISTRY_CSV, RADAR_PATH

        radar_dir = tmp_path / "radar"
        radar_dir.mkdir()

        # A: 2
        for radar, rows in [
            ("A", [("005930", "삼성전자"), ("000660", "SK하이닉스")]),
            ("B", [("035420", "NAVER"), ("051910", "LG화학")]),
            ("C", [("207940", "삼성바이오로직스"), ("068270", "셀트리온")]),
            ("D", []),
            ("E", [("377300", "카이바이오"), ("402340", "SK스퀘어"), ("088130", "유진테크")]),
            ("F", [("214450", "파마리서치"), ("480370", "휴메딕스"), ("389140", "대명코퍼"), ("298830", "에스에스알")]),
        ]:
            csv_path = radar_dir / f"오늘의후보_{radar}.csv"
            if radar in ("A", "B", "C", "D"):
                headers = ["종목코드", "종목명"]
            else:
                headers = ["code", "name"]
            with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                writer.writeheader()
                for code, name in rows:
                    if radar in ("A", "B", "C", "D"):
                        writer.writerow({"종목코드": code, "종목명": name})
                    else:
                        writer.writerow({"code": code, "name": name})

        monkeypatch.setattr("portfolio.registry.RADAR_PATH", radar_dir)
        output = tmp_path / "candidate_registry.csv"

        rows = build_registry(input_dirs=[], output_path=output, radar_path=radar_dir)
        assert len(rows) == 13
        codes = {r["code"] for r in rows}
        expected = {
            "005930", "000660", "035420", "051910", "207940", "068270",
            "377300", "402340", "088130", "214450", "480370", "389140", "298830",
        }
        assert codes == expected

    def test_code_normalization_to_six_digits(self, tmp_path, monkeypatch):
        """5자리 이하 종목코드는 6자리로 zero-pad된다."""
        from portfolio.registry import _merge_radar_candidates, CandidateRecord

        radar_dir = tmp_path / "radar"
        radar_dir.mkdir()
        csv_path = radar_dir / "오늘의후보_A.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["종목코드", "종목명"])
            writer.writeheader()
            writer.writerow({"종목코드": "1234", "종목명": "테스트"})

        monkeypatch.setattr("portfolio.registry.RADAR_PATH", radar_dir)

        latest: dict[str, CandidateRecord] = {}
        _merge_radar_candidates(latest)

        assert "001234" in latest
        assert latest["001234"].values["name"] == "테스트"


class TestConfigRadarPathStrip:
    def test_radar_path_env_var_strips_quotes(self, monkeypatch):
        """RADAR_PATH 환경변수에 따옴표가 있어도 안전하게 strip된다."""
        import importlib
        import os

        quoted_path = '"C:/Users/test/OneDrive/문서/Finance_AI_Vault/00_Radar/"'
        monkeypatch.setenv("RADAR_PATH", quoted_path)

        # Force reload of config module
        import config
        importlib.reload(config)

        assert str(config.RADAR_PATH) == "C:\\Users\\test\\OneDrive\\문서\\Finance_AI_Vault\\00_Radar"
