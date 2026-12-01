"""Read-only all-history audit: deduplicate journal fills against MT5 positions."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from nirv.services.trade_reviewer import performance_report

FILL_EVENTS = {
    "FILLED",
    "DEMO_ORDER_FILLED",
    "STRUCTURE_DEMO_FILLED",
    "HIERARCHICAL_FILLED",
    "DOUBLE_TOP_FILLED",
    "VENUS_V2_FILLED",
}


def read_rows(path):
    result, malformed = [], 0
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if isinstance(row, dict):
            result.append(row)
    return result, malformed


def family(path, catalog):
    if catalog:
        if path.parent.name.startswith("saturn-"):
            return "Saturn"
        return "Pluto/catalog"
    if "venus" in path.name:
        return "Venus v2"
    if "double" in path.name:
        return "Double Top standalone"
    if "structure" in path.name:
        return "Structure confluence"
    if "hierarchical" in path.name or "balanced" in path.name:
        return "Hierarchical"
    return "Early demo confluence"


def metrics(trades):
    closed = [t for t in trades if t["status"] == "CLOSED"]
    wins = [t["net"] for t in closed if t["net"] > 0]
    losses = [t["net"] for t in closed if t["net"] < 0]
    ordered = sorted(closed, key=lambda t: (t["exit_time_msc"], t["position_id"]))
    equity, peak, drawdown = 0.0, 0.0, 0.0
    losing_streak = max_streak = 0
    for t in ordered:
        equity += t["net"]
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
        losing_streak = losing_streak + 1 if t["net"] < 0 else 0
        max_streak = max(max_streak, losing_streak)
    rs = [t["net"] / t["planned_risk"] for t in closed if t.get("planned_risk", 0) > 0]
    best = sorted(wins, reverse=True)
    return dict(
        entries=len(trades),
        closed=len(closed),
        open=sum(t["status"] == "OPEN" for t in trades),
        wins=len(wins),
        losses=len(losses),
        breakeven=len(closed) - len(wins) - len(losses),
        win_rate=round(len(wins) / len(closed) * 100, 2) if closed else None,
        net=round(sum(t["net"] for t in closed), 2),
        gross_winning_outcomes=round(sum(wins), 2),
        gross_losing_outcomes=round(sum(losses), 2),
        profit_factor=round(sum(wins) / -sum(losses), 3) if losses else None,
        average_win=round(sum(wins) / len(wins), 2) if wins else None,
        average_loss=round(sum(losses) / len(losses), 2) if losses else None,
        average_trade=round(equity / len(closed), 2) if closed else None,
        realized_trade_sequence_drawdown=round(drawdown, 2),
        longest_losing_streak=max_streak,
        mean_recorded_R=round(sum(rs) / len(rs), 4) if rs else None,
        recorded_R_count=len(rs),
        net_without_largest_winner=round(equity - (best[0] if best else 0), 2),
        net_without_top_three_winners=round(equity - sum(best[:3]), 2),
    )


def audit(data, mt5):
    inventory, occurrences, unkeyed = [], defaultdict(list), []
    rejection_counts, scan_errors = Counter(), Counter()
    all_reviews = []
    for path in sorted(data.rglob("*.jsonl")):
        if "experiments" in path.parts or "paper" in path.name:
            continue
        rows, malformed = read_rows(path)
        catalog = any(r.get("event") == "CATALOG_STARTED" for r in rows)
        if not catalog and not any(
            r.get("event") in FILL_EVENTS
            or "DEMO" in r.get("event", "")
            or r.get("event", "").startswith(("VENUS", "HIERARCHICAL", "DOUBLE_TOP"))
            for r in rows
        ):
            if path.name == "reviewer-entry.jsonl":
                all_reviews += [r for r in rows if r.get("event") == "ENTRY_REVIEW"]
            if path.name == "supervisor.jsonl":
                scan_errors.update(r.get("reason", "unknown") for r in rows if r.get("event") == "SCAN_ERROR")
            continue
        events = Counter(r.get("event", "unknown") for r in rows)
        starts = [r for r in rows if r.get("event", "").endswith("STARTED")]
        inventory.append(
            dict(
                path=str(path).replace("\\", "/"),
                events=dict(events),
                malformed=malformed,
                family=family(path, catalog),
                timestamps=[r["timestamp"] for r in starts if r.get("timestamp")],
            )
        )
        for r in rows:
            if "REJECT" in r.get("event", ""):
                rejection_counts[str(r.get("reason", "unspecified"))] += 1
            if r.get("event") not in FILL_EVENTS:
                continue
            ticket = r.get("ticket", r.get("broker_ticket"))
            if not ticket:
                unkeyed.append(dict(path=str(path), event=r.get("event")))
                continue
            try:
                ticket = int(ticket)
            except (TypeError, ValueError):
                unkeyed.append(dict(path=str(path), event=r.get("event")))
                continue
            occurrences[ticket].append(
                dict(
                    path=str(path).replace("\\", "/"),
                    fill=r,
                    family=family(path, catalog),
                    session=path.parent.name if catalog else path.stem,
                    strategy=path.name.removesuffix("-demo.jsonl") if catalog else family(path, catalog),
                )
            )
    if not mt5.initialize(timeout=10000):
        raise RuntimeError(f"MT5 unavailable: {mt5.last_error()}")
    try:
        account = mt5.account_info()
        positions = mt5.positions_get()
        if not account or positions is None or account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            raise RuntimeError("Connected demo account and position list required")
        end = datetime.now(timezone.utc)
        deals = mt5.history_deals_get(datetime(2026, 1, 1, tzinfo=timezone.utc), end)
        if deals is None:
            raise RuntimeError("Broker history unavailable")
        grouped, order_positions = defaultdict(list), {}
        cash = []
        for d in deals:
            if d.type in (mt5.DEAL_TYPE_BUY, mt5.DEAL_TYPE_SELL) and d.position_id:
                grouped[d.position_id].append(d)
                order_positions[d.order] = d.position_id
            else:
                cash.append(d)
        resolved, unmatched, conflicts = defaultdict(list), [], []
        for ticket, source_rows in occurrences.items():
            position = ticket if ticket in grouped else order_positions.get(ticket)
            if position is None:
                unmatched.append(dict(ticket=ticket, paths=[r["path"] for r in source_rows]))
            else:
                resolved[position] += source_rows
        active = {p.ticket: p for p in positions}
        trades = []
        for position, ds in grouped.items():
            ds = sorted(ds, key=lambda d: (d.time_msc, d.ticket))
            entries = [d for d in ds if d.entry == mt5.DEAL_ENTRY_IN]
            exits = [d for d in ds if d.entry in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_OUT_BY)]
            sources = resolved.get(position, [])
            source = sources[0] if sources else None
            labels = {(r["family"], r["session"], r["strategy"]) for r in sources}
            if len(labels) > 1:
                conflicts.append(dict(position_id=position, labels=sorted(labels)))
            status = "OPEN" if position in active else "CLOSED" if exits else "UNRESOLVED"
            fill = source["fill"] if source else {}
            trades.append(
                dict(
                    position_id=position,
                    attributed=bool(source),
                    source_paths=sorted({r["path"] for r in sources}),
                    family=source["family"] if source else "Unattributed broker trades",
                    session=source["session"] if source else "Unattributed broker trades",
                    strategy=source["strategy"] if source else "Unattributed broker trades",
                    timeframe=fill.get("timeframe", "UNKNOWN"),
                    direction=fill.get("direction")
                    or ("BUY" if entries and entries[0].type == mt5.DEAL_TYPE_BUY else "SELL"),
                    symbol=ds[0].symbol,
                    status=status,
                    net=round(sum(d.profit + d.commission + d.swap + d.fee for d in ds), 8),
                    commission=round(sum(d.commission for d in ds), 8),
                    swap=round(sum(d.swap for d in ds), 8),
                    fee=round(sum(d.fee for d in ds), 8),
                    first_broker_time=ds[0].time,
                    exit_time_msc=exits[-1].time_msc if exits else ds[-1].time_msc,
                    entry_journal_timestamp=fill.get("timestamp"),
                    planned_risk=fill.get("planned_risk", 0),
                    review_id=fill.get("review_id"),
                    entry_exit_volume_difference=round(
                        sum(d.volume for d in entries) - sum(d.volume for d in exits), 8
                    ),
                    exit_reasons=sorted(
                        {
                            next(
                                (
                                    name.removeprefix("DEAL_REASON_")
                                    for name, value in vars(mt5).items()
                                    if name.startswith("DEAL_REASON_") and value == d.reason
                                ),
                                str(d.reason),
                            )
                            for d in exits
                        }
                    ),
                )
            )
        summaries = {}
        for key in ("family", "session"):
            labels = sorted({t[key] for t in trades})
            summaries[key] = {label: metrics([t for t in trades if t[key] == label]) for label in labels}
        catalog = [t for t in trades if t["family"] == "Pluto/catalog"]
        summaries["catalog_strategy"] = {
            s: metrics([t for t in catalog if t["strategy"] == s]) for s in sorted({t["strategy"] for t in catalog})
        }
        summaries["catalog_timeframe"] = {
            tf: metrics([t for t in catalog if t["timeframe"] == tf])
            for tf in sorted({t["timeframe"] for t in catalog})
        }
        summaries["catalog_strategy_session"] = {
            session: {
                s: metrics([t for t in catalog if t["session"] == session and t["strategy"] == s])
                for s in sorted({t["strategy"] for t in catalog if t["session"] == session})
            }
            for session in sorted({t["session"] for t in catalog})
        }
        nontrading = sum(d.profit + d.commission + d.swap + d.fee for d in cash)
        trade_net = sum(t["net"] for t in trades)
        return dict(
            checked_at=end.isoformat(),
            currency=account.currency,
            account_balance=account.balance,
            account_equity=account.equity,
            broker_open_positions=len(positions),
            broker_history_deal_count=len(deals),
            broker_history_first_time=min(d.time for d in deals),
            nontrading_deal_types=dict(Counter(str(d.type) for d in cash)),
            nontrading_net=round(nontrading, 2),
            total_trade_deal_net=round(trade_net, 2),
            balance_reconciliation_difference=round(account.balance - (nontrading + trade_net), 2),
            overall=metrics(trades),
            attributed=metrics([t for t in trades if t["attributed"]]),
            catalog=metrics(catalog),
            summaries=summaries,
            trades=trades,
            journal_inventory=inventory,
            fill_rows=sum(len(r) for r in occurrences.values()),
            unique_journal_ticket_count=len(occurrences),
            duplicate_fill_rows=sum(len(r) - 1 for r in occurrences.values()),
            unmatched_journal_tickets=unmatched,
            ambiguous_attributions=conflicts,
            unkeyed_fills=unkeyed,
            incomplete_closed_positions=[
                t["position_id"]
                for t in trades
                if t["status"] == "CLOSED" and abs(t["entry_exit_volume_difference"]) > 1e-6
            ],
            top_rejections=rejection_counts.most_common(15),
            scan_errors=dict(scan_errors),
            reviewer=performance_report(all_reviews, trades),
        )
    finally:
        mt5.shutdown()


def main():
    import MetaTrader5 as mt5

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="backend/data")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = audit(Path(args.data), mt5)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "checked_at",
                    "account_balance",
                    "account_equity",
                    "broker_open_positions",
                    "overall",
                    "attributed",
                    "catalog",
                    "fill_rows",
                    "unique_journal_ticket_count",
                    "duplicate_fill_rows",
                    "nontrading_net",
                    "total_trade_deal_net",
                    "balance_reconciliation_difference",
                    "reviewer",
                )
            }
        )
    )
    print(
        json.dumps(
            {
                "families": result["summaries"]["family"],
                "sessions": result["summaries"]["session"],
                "unmatched": result["unmatched_journal_tickets"],
                "ambiguous": result["ambiguous_attributions"],
            }
        )
    )


if __name__ == "__main__":
    main()
