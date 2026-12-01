"""Read-only Pluto reviewer report and outcome attribution. No trading APIs."""

import argparse
import json
import time
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from nirv.market.candles import Candle
from nirv.services.trade_reviewer import POLICY, entry_review, performance_report, position_review
from nirv.strategies.catalog import CATALOG_STRATEGIES


def rows(path):
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    result = []
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            result.append(json.loads(line))
        except json.JSONDecodeError:
            if index != len(lines) - 1:
                raise
    return result


def atomic(path, content):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


def bar_candles(rates):
    if rates is None:
        return []
    return [Candle(float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"])) for b in rates]


def snapshot(folder, mt5, news_path=None):
    if not mt5.initialize(timeout=5000):
        raise RuntimeError("MT5 connection unavailable")
    try:
        account, terminal = mt5.account_info(), mt5.terminal_info()
        if not account or not terminal or not terminal.connected:
            raise RuntimeError("Account/terminal unavailable")
        if account.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
            raise RuntimeError("Demo account required")
        risk_path = folder / "risk-state.json"
        if risk_path.exists():
            risk = json.loads(risk_path.read_text())
            if account.login != risk["account_login"] or account.server != risk["account_server"]:
                raise RuntimeError("Session account changed")
        positions = mt5.positions_get()
        if positions is None:
            raise RuntimeError("Positions unavailable")
        active = {p.ticket: p for p in positions}
        portfolio = [
            dict(ticket=p.ticket, symbol=p.symbol, direction="BUY" if p.type == mt5.ORDER_TYPE_BUY else "SELL")
            for p in positions
        ]
        previous_path = folder / "reviewer-position-state.json"
        previous = json.loads(previous_path.read_text()) if previous_path.exists() else {}
        peaks = dict(previous)
        fills, trades, open_reviews = {}, [], []
        news = json.loads(Path(news_path).read_text()) if news_path else None
        for strategy in CATALOG_STRATEGIES:
            scans = {}
            for row in rows(folder / (strategy + "-demo.jsonl")):
                if row["event"] == "SCAN":
                    scans[row["timeframe"]] = row
                elif row["event"] == "FILLED":
                    fills[int(row["ticket"])] = (strategy, row, scans.get(row["timeframe"], {}))
        for ticket, (strategy, fill, scan) in fills.items():
            p = active.get(ticket)
            if p and p.magic != fill["magic"]:
                continue
            deals = mt5.history_deals_get(position=ticket)
            closed = bool(deals and any(d.entry in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_OUT_BY) for d in deals))
            net = sum(d.profit + d.commission + d.swap + d.fee for d in deals) if deals else None
            trades.append(
                dict(
                    ticket=ticket,
                    strategy=strategy,
                    review_id=fill.get("review_id"),
                    status="OPEN" if p else "CLOSED" if closed else "UNRESOLVED",
                    net=net,
                )
            )
            if not p:
                continue
            tick, info = mt5.symbol_info_tick(p.symbol), mt5.symbol_info(p.symbol)
            if tick is None or info is None:
                raise RuntimeError("Quote/symbol unavailable")
            mark = tick.bid if fill["direction"] == "BUY" else tick.ask
            floating = mt5.order_calc_profit(p.type, p.symbol, p.volume, p.price_open, mark)
            locked = mt5.order_calc_profit(p.type, p.symbol, p.volume, p.price_open, p.sl) if p.sl else None
            if floating is None or locked is None:
                raise RuntimeError("Protective stop or broker risk calculation unavailable")
            review = position_review(
                ticket=ticket,
                direction=fill["direction"],
                entry=p.price_open,
                stop=p.sl,
                mark=mark,
                initial_risk=fill["planned_risk"],
                floating_gross=floating,
                locked_gross=locked,
                prior_peak_gross=peaks.get(str(ticket), 0),
            )
            peaks[str(ticket)] = review["sampled_peak_gross"]
            tf = getattr(mt5, "TIMEFRAME_" + fill["timeframe"])
            bars = mt5.copy_rates_from_pos(p.symbol, tf, 1, 200)
            h1 = mt5.copy_rates_from_pos(p.symbol, mt5.TIMEFRAME_H1, 1, 200)
            context = entry_review(
                strategy=strategy,
                direction=fill["direction"],
                symbol=p.symbol,
                signal_key="current_context",
                candles=bar_candles(bars),
                h1_candles=bar_candles(h1),
                positions=portfolio,
                bid=tick.bid,
                ask=tick.ask,
                news=news,
            )
            review.update(
                strategy=strategy,
                timeframe=fill["timeframe"],
                entry_reasons=scan.get("confluences", []),
                reviewed_before_entry=bool(fill.get("review_id")),
                current_context_decision=context["decision"],
                current_context_reasons=context["reasons"],
                current_context_facts=context["facts"],
                context_scope="Current conditions only; not a reconstruction of the original entry.",
            )
            open_reviews.append(review)
        reviews = [r for r in rows(folder / "reviewer-entry.jsonl") if r["event"] == "ENTRY_REVIEW"]
        metrics = performance_report(reviews, trades)
        result = dict(
            checked_at=datetime.now(timezone.utc).isoformat(),
            policy=POLICY,
            mode=("technical_confirmation_report" if folder.name.startswith("saturn-")
                  and not any(r.get("saturn_catalog") for r in rows(folder / "supervisor.jsonl"))
                  else "observation_only"),
            session=folder.name,
            equity=account.equity,
            news_status="UNKNOWN" if not news else "See individual calendar checks",
            positions=open_reviews,
            recent_entry_reviews=reviews[-20:],
            metrics=metrics,
            unresolved_trades=sum(t["status"] == "UNRESOLVED" for t in trades),
            error=None,
            limitation="No orders or stops are changed. Peaks are sampled from reviewer activation, "
            "not tick-perfect or complete trade peaks. No profitability conclusion yet.",
        )
        atomic(previous_path, json.dumps(peaks))
        publish(folder, result)
        return result
    finally:
        mt5.shutdown()


def publish(folder, result):
    atomic(folder / "reviewer-latest.json", json.dumps(result, indent=2))
    saturn = folder.name.startswith("saturn-")
    lines = [
        "# " + ("Saturn" if saturn else "Pluto") + " trade reviewer",
        "",
        "Updated (UTC): " + result["checked_at"],
        "",
        ("READ-ONLY REPORT — Saturn's technical confirmation is enforced by its runner; this report sends no orders."
         if result.get("mode") == "technical_confirmation_report" else "OBSERVATION ONLY — no order or stop changes."),
        "",
        "News: " + result["news_status"],
        "",
        result["limitation"],
        "",
    ]
    if result.get("error"):
        lines += ["ERROR: " + result["error"], ""]
    lines += ["## Open trade reviews", ""]
    for p in result["positions"]:
        lines += [
            f"### {p['strategy']} {p['timeframe']} — {p['direction']} #{p['ticket']}",
            "",
            "Entry reason: " + ", ".join(p["entry_reasons"]),
            f"Entry {p['entry']:.2f}; current stop {p['stop']:.2f}; mark {p['mark']:.2f}.",
            f"Floating gross ${p['floating_gross']:.2f}; stop locks gross ${p['locked_gross']:.2f}; "
            f"potential giveback ${p['potential_giveback_gross']:.2f} ({p['giveback_r']:.2f}R).",
            "Stop review: " + p["decision"] + " — " + p["reason"],
            "Current-context review: " + p["current_context_decision"],
            "Reasons: " + ", ".join(p["current_context_reasons"]),
            "Original entry reviewed prospectively: " + str(p["reviewed_before_entry"]),
            "",
        ]
    lines += [
        "## Prospective performance",
        "",
        "```json",
        json.dumps(result["metrics"], indent=2),
        "```",
        "",
        "## Latest pre-entry reviews",
        "",
    ]
    for r in result["recent_entry_reviews"]:
        lines += [
            f"- {r['strategy']} {r['signal_key']} {r['direction']}: {r['decision']} "
            f"(technical: {r['technical_decision']}); " + ", ".join(r["reasons"])
        ]
    markdown = "\n".join(lines) + "\n"
    atomic(folder / "reviewer-latest.md", markdown)
    html = (
        "<!doctype html><html lang='en'><meta charset='utf-8'><meta http-equiv='refresh' content='15'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'><title>Pluto trade reviewer</title>"
        "<style>body{background:#081517;color:#f5fbf8;font:15px/1.6 system-ui;margin:24px}"
        "pre{white-space:pre-wrap;overflow-wrap:anywhere;max-width:1100px;margin:auto}</style>"
        "<body><pre>" + escape(markdown) + "</pre></body></html>"
    )
    atomic(folder / "reviewer-latest.html", html)


def serve(folder, port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            name = "reviewer-latest.json" if self.path == "/api/status" else "reviewer-latest.html"
            if self.path not in ("/", "/api/status"):
                self.send_error(404)
                return
            path = folder / name
            if not path.exists():
                self.send_error(503, "Waiting for first reviewer snapshot")
                return
            payload = path.read_bytes()
            self.send_response(200)
            self.send_header(
                "Content-Type", "application/json" if name.endswith("json") else "text/html; charset=utf-8"
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    import MetaTrader5 as mt5

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", required=True)
    parser.add_argument("--end-at", required=True)
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--port", type=int, default=8200)
    parser.add_argument("--news-calendar")
    args = parser.parse_args()
    end = datetime.fromisoformat(args.end_at)
    if end.tzinfo is None or args.interval <= 0:
        parser.error("timezone-aware cutoff and positive interval required")
    folder = Path(args.folder)
    if not folder.is_dir():
        parser.error("existing session folder required")
    server = serve(folder, args.port)
    try:
        while True:
            try:
                result = snapshot(folder, mt5, args.news_calendar)
                print(json.dumps({"checked_at": result["checked_at"], "metrics": result["metrics"]}), flush=True)
            except Exception as error:
                result = dict(
                    checked_at=datetime.now(timezone.utc).isoformat(),
                    mode="observation_only",
                    news_status="UNKNOWN",
                    positions=[],
                    recent_entry_reviews=[],
                    metrics={},
                    error=str(error),
                    limitation="Reviewer unavailable; previous observations are stale.",
                )
                publish(folder, result)
                print(json.dumps({"reviewer_error": str(error)}), flush=True)
            if time.time() >= end.timestamp():
                break
            time.sleep(min(args.interval, max(0, end.timestamp() - time.time())))
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
