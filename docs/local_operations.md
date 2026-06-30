# Local Operations

These scripts automate the local operating routine only. They do not place orders, buy, sell, or trade.

## Daily Run

```bat
scripts\daily_run.bat
```

Runs the full daily routine:

1. `run_radar.py --radar all --include-high-risk`
2. `operations.refresh_board --cleanup-generated --market-regime auto`
3. `history.snapshot save --overwrite`

Logs are written to `logs\daily_run\YYYYMMDD_HHMMSS_daily_run.log`.

## Refresh Only

```bat
scripts\refresh_only.bat
```

Refreshes the operation board without running Radar and without saving a history snapshot.

Logs are written to `logs\daily_run\YYYYMMDD_HHMMSS_refresh_only.log`.

## Dev Servers

```bat
scripts\dev_start.bat
```

Starts local development servers in separate Windows command windows:

- Backend: `http://localhost:8000`
- Frontend: `http://localhost:3000`

If a port is already in use, stop the existing server manually. The script does not run `taskkill`.

## Failure Checks

- Check the console for `[FAIL]` and the exit code.
- Open the log file shown by the script.
- Check `data\refresh_board_status.json` for the latest `refresh_board` step status.
- In the app, inspect `source_status` and warnings instead of assuming stale data is current.

`logs\` is local runtime output and should not be committed.
