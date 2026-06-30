from pathlib import Path


def test_dry_run_does_not_delete_files(tmp_path, monkeypatch):
    import operations.cleanup_generated as cleanup

    generated = tmp_path / "market_snapshot.json"
    generated.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(cleanup, "list_generated_artifacts", lambda: [generated])

    result = cleanup.cleanup_generated_artifacts(dry_run=True)

    assert generated.exists()
    assert result["would_delete"] == [str(generated)]
    assert result["deleted"] == []


def test_apply_deletes_generated_artifacts_only(tmp_path, monkeypatch):
    import operations.cleanup_generated as cleanup

    generated = tmp_path / "action_queue.json"
    protected = tmp_path / "portfolio_positions.csv"
    generated.write_text("{}", encoding="utf-8")
    protected.write_text("private", encoding="utf-8")
    monkeypatch.setattr(cleanup, "list_generated_artifacts", lambda: [generated])

    result = cleanup.cleanup_generated_artifacts(dry_run=False)

    assert not generated.exists()
    assert protected.exists()
    assert result["deleted"] == [str(generated)]


def test_protected_files_are_not_cleanup_targets():
    from operations.cleanup_generated import list_generated_artifacts

    targets = {path.name for path in list_generated_artifacts()}

    assert "portfolio_positions.csv" not in targets
    assert "action_queue_state.json" not in targets
    assert "macro_events.yaml" not in targets
    assert "stock_database.db" not in targets


def test_obsidian_paths_are_not_cleanup_targets():
    from operations.cleanup_generated import list_generated_artifacts

    targets = [str(path) for path in list_generated_artifacts()]

    assert not any("Finance_AI_Vault" in path for path in targets)
    assert not any("01_Factsheets" in path for path in targets)
    assert not any("03_Portfolio" in path for path in targets)

