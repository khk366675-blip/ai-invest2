import hashlib
import json


def _patch_paths(tmp_path, monkeypatch):
    import history.snapshot as snapshot

    paths = {
        "data": tmp_path / "data",
        "radar": tmp_path / "radar",
        "history": tmp_path / "data" / "history",
    }
    paths["data"].mkdir(parents=True)
    paths["radar"].mkdir(parents=True)
    monkeypatch.setattr(snapshot, "DATA_DIR", paths["data"])
    monkeypatch.setattr(snapshot, "RADAR_PATH", paths["radar"])
    monkeypatch.setattr(snapshot, "HISTORY_DIR", paths["history"])
    return snapshot, paths


def _write(path, text="content"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_list_snapshot_targets_contains_radar_and_operation_board_files(tmp_path, monkeypatch):
    snapshot, _ = _patch_paths(tmp_path, monkeypatch)

    targets = snapshot.list_snapshot_targets()
    rels = {target["relative_snapshot_path"] for target in targets}

    assert "radar/오늘의후보_A.csv" in rels
    assert "radar/오늘의후보_F.csv" in rels
    assert "radar/오늘의후보_요약.md" in rels
    assert "operation_board/market_snapshot.json" in rels
    assert "operation_board/action_queue.json" in rels
    assert "operation_board/portfolio_manager_report.md" in rels


def test_news_source_items_and_status_are_in_snapshot_targets(tmp_path, monkeypatch):
    """C-2D: history snapshot은 news_source_items.json / news_source_status.json을 포함한다."""
    snapshot, _ = _patch_paths(tmp_path, monkeypatch)

    targets = snapshot.list_snapshot_targets()
    rels = {target["relative_snapshot_path"] for target in targets}

    assert "operation_board/news_source_items.json" in rels, (
        "news_source_items.json must be included in daily snapshots"
    )
    assert "operation_board/news_source_status.json" in rels, (
        "news_source_status.json must be included in daily snapshots"
    )
    assert "operation_board/news_impacts.json" in rels


def test_save_daily_snapshot_creates_date_structure(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    _write(paths["radar"] / "오늘의후보_A.csv", "radar-a")
    _write(paths["data"] / "market_snapshot.json", "{}")

    result = snapshot.save_daily_snapshot("2026-05-06")

    assert result["status"] == "ok"
    assert (paths["history"] / "2026-05-06").is_dir()
    assert (paths["history"] / "2026-05-06" / "manifest.json").exists()


def test_radar_files_are_copied_under_radar(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    _write(paths["radar"] / "오늘의후보_F.csv", "code,name\n000001,FCo\n")

    snapshot.save_daily_snapshot("2026-05-06")

    copied = paths["history"] / "2026-05-06" / "radar" / "오늘의후보_F.csv"
    assert copied.read_text(encoding="utf-8") == "code,name\n000001,FCo\n"


def test_operation_board_files_are_copied_under_operation_board(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    _write(paths["data"] / "action_queue.json", '{"items":[]}')

    snapshot.save_daily_snapshot("2026-05-06")

    copied = paths["history"] / "2026-05-06" / "operation_board" / "action_queue.json"
    assert copied.read_text(encoding="utf-8") == '{"items":[]}'


def test_positions_are_private_and_excluded_by_default(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    _write(paths["data"] / "portfolio_positions.csv", "private")

    snapshot.save_daily_snapshot("2026-05-06")

    assert not (paths["history"] / "2026-05-06" / "private" / "portfolio_positions.csv").exists()


def test_include_positions_copies_private_positions(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    _write(paths["data"] / "portfolio_positions.csv", "private")

    snapshot.save_daily_snapshot("2026-05-06", include_positions=True)

    copied = paths["history"] / "2026-05-06" / "private" / "portfolio_positions.csv"
    assert copied.read_text(encoding="utf-8") == "private"


def test_protected_files_are_not_snapshot_targets(tmp_path, monkeypatch):
    snapshot, _ = _patch_paths(tmp_path, monkeypatch)

    rels = {target["relative_snapshot_path"] for target in snapshot.list_snapshot_targets(include_positions=True)}
    source_names = {target["source_path"].name for target in snapshot.list_snapshot_targets(include_positions=True)}

    assert "action_queue_state.json" not in source_names
    assert "stock_database.db" not in source_names
    assert not any(".cache" in rel for rel in rels)


def test_manifest_summary_counts_copied_and_missing(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    _write(paths["radar"] / "오늘의후보_A.csv", "a")
    _write(paths["data"] / "market_snapshot.json", "{}")

    result = snapshot.save_daily_snapshot("2026-05-06")
    manifest = json.loads((paths["history"] / "2026-05-06" / "manifest.json").read_text(encoding="utf-8"))

    assert manifest["summary"]["target_count"] == len(snapshot.list_snapshot_targets())
    assert manifest["summary"]["copied_count"] == 2
    assert manifest["summary"]["missing_count"] == len(snapshot.list_snapshot_targets()) - 2
    assert result["manifest"]["summary"] == manifest["summary"]


def test_existing_snapshot_without_overwrite_does_not_replace_files(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    source = paths["data"] / "market_snapshot.json"
    _write(source, "old")
    snapshot.save_daily_snapshot("2026-05-06")
    _write(source, "new")

    result = snapshot.save_daily_snapshot("2026-05-06", overwrite=False)

    copied = paths["history"] / "2026-05-06" / "operation_board" / "market_snapshot.json"
    assert result["status"] == "exists"
    assert copied.read_text(encoding="utf-8") == "old"


def test_overwrite_replaces_snapshot_files(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    source = paths["data"] / "market_snapshot.json"
    _write(source, "old")
    snapshot.save_daily_snapshot("2026-05-06")
    _write(source, "new")

    result = snapshot.save_daily_snapshot("2026-05-06", overwrite=True)

    copied = paths["history"] / "2026-05-06" / "operation_board" / "market_snapshot.json"
    assert result["status"] == "ok"
    assert copied.read_text(encoding="utf-8") == "new"


def test_invalid_date_returns_error(tmp_path, monkeypatch):
    snapshot, _ = _patch_paths(tmp_path, monkeypatch)

    result = snapshot.save_daily_snapshot("../bad")

    assert result["status"] == "error"
    assert "YYYY-MM-DD" in result["warnings"][0]


def test_missing_sources_warn_without_crashing(tmp_path, monkeypatch):
    snapshot, _ = _patch_paths(tmp_path, monkeypatch)

    result = snapshot.save_daily_snapshot("2026-05-06")

    assert result["status"] == "ok"
    assert result["manifest"]["summary"]["copied_count"] == 0
    assert result["warnings"]


def test_sha256_is_stable(tmp_path, monkeypatch):
    snapshot, paths = _patch_paths(tmp_path, monkeypatch)
    _write(paths["data"] / "market_snapshot.json", "stable")

    result = snapshot.save_daily_snapshot("2026-05-06")
    file_record = next(
        item for item in result["manifest"]["files"]
        if item["relative_snapshot_path"] == "operation_board/market_snapshot.json"
    )

    assert file_record["sha256"] == hashlib.sha256(b"stable").hexdigest()
