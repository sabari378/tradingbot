import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter

from nirv.services.paper_status import get_paper_status

router = APIRouter(tags=["journal"])

DATA_DIR = Path(__file__).resolve().parents[3] / "data"


@router.get("/strategy-tests")
async def strategy_tests() -> list[dict]:
    runs = []
    for path in sorted(DATA_DIR.rglob("*.jsonl")):
        events = []
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and isinstance(event.get("event"), str):
                events.append(event)
        if not events:
            continue
        started = next((e for e in events if e["event"].endswith("_STARTED")), None)
        if started is None:
            continue
        finished = next((e for e in reversed(events) if e["event"].endswith("_FINISHED")), None)
        prefix = started["event"].removesuffix("_STARTED")
        start_at = started.get("timestamp") or started.get("started_at")
        last_at = events[-1].get("timestamp") or events[-1].get("started_at")
        elapsed = None
        try:
            start_time = datetime.fromisoformat(start_at).astimezone(timezone.utc)
            end_time = datetime.fromisoformat(last_at).astimezone(timezone.utc)
            elapsed = max(0, (end_time - start_time).total_seconds())
            active = (datetime.now(timezone.utc) - end_time).total_seconds() < 180
        except (TypeError, ValueError):
            active = False
        profits = [e["profit"] for e in events if isinstance(e.get("profit"), (int, float))]
        runs.append(
            {
                "id": path.relative_to(DATA_DIR).as_posix(),
                "file": path.relative_to(DATA_DIR).as_posix(),
                "strategy": prefix.replace("_", " ").capitalize(),
                "status": "completed" if finished else "active" if active else "interrupted",
                "symbol": started.get("symbol"),
                "started_at": start_at,
                "finished_at": finished.get("timestamp") if finished else None,
                "last_updated": last_at or datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                "configured_duration_seconds": started.get("duration_seconds"),
                "elapsed_seconds": elapsed,
                "events": len(events),
                "scans": sum(e["event"].endswith("_SCAN") for e in events),
                "entries": sum(e["event"].endswith(("_FILLED", "_ENTRY")) for e in events),
                "closures": sum(e["event"].endswith("_CLOSED") for e in events),
                "rejections": sum(e["event"].endswith("_REJECTED") for e in events),
                "wins": sum(p > 0 for p in profits),
                "losses": sum(p < 0 for p in profits),
                "recorded_pnl": sum(profits) if profits else None,
                "latest_event": events[-1]["event"],
                "latest_reason": events[-1].get("reason"),
                "recent_events": events[-20:],
            }
        )
    return runs


@router.get("/audit")
async def audit() -> list[dict]:
    return []


@router.get("/paper-history")
async def paper_history(limit: int = 500) -> list[dict]:
    records: list[dict] = []
    history_files = sorted([*DATA_DIR.glob("*-paper-*.jsonl"), *DATA_DIR.glob("*-demo-*.jsonl")])
    for history_file in history_files:
        for line in history_file.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(record, dict):
                records.append(record)
    records.sort(key=lambda record: record.get("timestamp") or record.get("started_at") or "")
    return records[-max(1, min(limit, 2000)) :]


@router.get("/paper-status")
async def paper_status() -> dict:
    return get_paper_status()
