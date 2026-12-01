"""Evidence-based shadow reviews. This module never authorizes or sends orders."""

import hashlib
import math
from datetime import datetime, timezone
from statistics import fmean

from nirv.strategies.adaptive_exits import TREND

POLICY = "why_review_v1"


def news_review(snapshot, now):
    """Only a fresh, sourced calendar covering now can report CLEAR.

    Scheduled events only: even CLEAR says nothing about unscheduled headlines.
    """
    try:
        if not snapshot or not snapshot.get("source"):
            raise ValueError("calendar_not_connected")
        updated = datetime.fromisoformat(snapshot["updated_at"])
        start = datetime.fromisoformat(snapshot["coverage_start"])
        end = datetime.fromisoformat(snapshot["coverage_end"])
        if any(d.tzinfo is None for d in (now, updated, start, end)):
            raise ValueError("calendar_timezone_missing")
        age = (now - updated).total_seconds()
        if not 0 <= age <= 900 or not start <= now <= end:
            raise ValueError("calendar_stale_or_outside_coverage")
        events = snapshot["events"]
        if not isinstance(events, list):
            raise ValueError("invalid_events")
        relevant = []
        for event in events:
            at = datetime.fromisoformat(event["at"])
            if at.tzinfo is None:
                raise ValueError("event_timezone_missing")
            if event["currency"] == "USD" and event["impact"] == "high":
                if abs((at - now).total_seconds()) <= 900:
                    relevant.append({"name": event["name"], "at": at.isoformat()})
        return {
            "status": "BLOCK" if relevant else "CLEAR",
            "reason": "scheduled_USD_event_within_15_minutes" if relevant else "no_scheduled_event_in_window",
            "source": snapshot["source"],
            "updated_at": updated.isoformat(),
            "events": relevant,
            "unscheduled_headlines": "UNKNOWN",
        }
    except (KeyError, TypeError, ValueError) as error:
        return {"status": "UNKNOWN", "reason": str(error), "unscheduled_headlines": "UNKNOWN"}


def entry_review(
    *, strategy, direction, symbol, signal_key, candles, h1_candles, positions, bid, ask, news=None, now=None
):
    """A fixed technical hypothesis, independent of the strategy's own vote.

    Inputs are completed bars available at review time. PASS is not a forecast.
    An opposite trade needs a directional close beyond the previous bar, rather
    than an oversold/overbought reading alone. H1 alignment uses SMA20/SMA50.
    """
    now = now or datetime.now(timezone.utc)
    reasons, unknown = [], []
    facts = {"bid": bid, "ask": ask, "h1_bias": "UNKNOWN", "reversal_confirmed": None}
    valid_bars = len(candles) >= 2 and len(h1_candles) >= 50
    valid_bars = valid_bars and all(
        math.isfinite(v) for c in [*candles[-2:], *h1_candles[-50:]] for v in (c.open, c.high, c.low, c.close)
    )
    if direction not in ("BUY", "SELL") or not valid_bars:
        unknown.append("completed_bar_context_unavailable")
    elif not all(math.isfinite(v) for v in (bid, ask)) or not 0 < bid < ask:
        unknown.append("valid_quote_unavailable")
    else:
        current, previous = candles[-1], candles[-2]
        reversal = (
            current.bullish and current.close > previous.high
            if direction == "BUY"
            else current.bearish and current.close < previous.low
        )
        fast = fmean(c.close for c in h1_candles[-20:])
        slow = fmean(c.close for c in h1_candles[-50:])
        close = h1_candles[-1].close
        bias = "BUY" if close > fast > slow else "SELL" if close < fast < slow else "NEUTRAL"
        facts.update(
            h1_bias=bias,
            h1_sma20=fast,
            h1_sma50=slow,
            h1_close=close,
            reversal_confirmed=reversal,
            last_bars=[dict(open=c.open, high=c.high, low=c.low, close=c.close) for c in candles[-2:]],
        )
        if positions is None:
            unknown.append("portfolio_snapshot_unavailable")
        else:
            opposite = [p for p in positions if p["symbol"] == symbol and p["direction"] != direction]
            facts["opposing_tickets"] = [p["ticket"] for p in opposite]
            if opposite and not reversal:
                reasons.append("opposing_position_without_confirmed_reversal")
        if bias in ("BUY", "SELL") and bias != direction:
            if strategy in TREND:
                reasons.append("trend_entry_against_H1_alignment")
            elif not reversal:
                reasons.append("countertrend_entry_without_confirmed_reversal")
    technical = "DEFER" if unknown else "BLOCK" if reasons else "PASS"
    calendar = news_review(news, now)
    overall = (
        "BLOCK"
        if technical == "BLOCK" or calendar["status"] == "BLOCK"
        else ("DEFER" if technical == "DEFER" or calendar["status"] == "UNKNOWN" else "PASS")
    )
    identity = f"{POLICY}:{strategy}:{signal_key}"
    return dict(
        review_id=hashlib.sha256(identity.encode()).hexdigest()[:24],
        policy=POLICY,
        mode="observation_only",
        prospective=True,
        reviewed_at=now.isoformat(),
        strategy=strategy,
        direction=direction,
        symbol=symbol,
        signal_key=signal_key,
        decision=overall,
        technical_decision=technical,
        reasons=reasons + unknown + ([calendar["reason"]] if calendar["status"] != "CLEAR" else []),
        technical_reasons=reasons + unknown,
        facts=facts,
        news=calendar,
    )


def position_review(
    *, ticket, direction, entry, stop, mark, initial_risk, floating_gross, locked_gross, prior_peak_gross=0
):
    """Flag giving back >=1R after >=2R sampled profit; never propose an order."""
    values = (entry, stop, mark, initial_risk, floating_gross, locked_gross, prior_peak_gross)
    if not all(math.isfinite(v) for v in values) or initial_risk <= 0:
        raise ValueError("position_risk_evidence_unavailable")
    peak = max(0, prior_peak_gross, floating_gross)
    giveback = max(0, floating_gross - locked_gross)
    alert = peak >= 2 * initial_risk and giveback >= initial_risk
    return dict(
        ticket=ticket,
        direction=direction,
        entry=entry,
        stop=stop,
        mark=mark,
        decision="REVIEW_PROFIT_GIVEBACK" if alert else "OBSERVE",
        reason=(
            "sampled_profit_reached_2R_and_current_stop_allows_at_least_1R_giveback"
            if alert
            else "profit_giveback_alert_threshold_not_met"
        ),
        floating_gross=round(floating_gross, 2),
        locked_gross=round(locked_gross, 2),
        sampled_peak_gross=peak,
        initial_risk=initial_risk,
        potential_giveback_gross=round(giveback, 2),
        giveback_r=giveback / initial_risk,
        action="No order change. Review the profit-protection policy separately.",
    )


def performance_report(reviews, trades):
    """Compare only prospectively reviewed, actually filled, closed trades.

    This is an entry-filter attribution, not a counterfactual portfolio backtest.
    """
    indexed = {r["review_id"]: r for r in reviews if r.get("prospective")}
    evaluated, blocked, unreviewed = [], [], []
    for trade in trades:
        if trade["status"] != "CLOSED":
            continue
        review = indexed.get(trade.get("review_id"))
        if review is None:
            unreviewed.append(trade)
        elif review["technical_decision"] in ("PASS", "BLOCK"):
            evaluated.append(trade)
            if review["technical_decision"] == "BLOCK":
                blocked.append(trade)
    filtered = sum(t["net"] for t in blocked)
    return dict(
        prospectively_reviewed_candidates=len(indexed),
        evaluated_closed_trades=len(evaluated),
        unreviewed_closed_trades=len(unreviewed),
        would_filter_closed_trades=len(blocked),
        would_filter_winners=sum(t["net"] > 0 for t in blocked),
        would_filter_losers=sum(t["net"] < 0 for t in blocked),
        filtered_trade_net=round(filtered, 2),
        reviewed_baseline_net=round(sum(t["net"] for t in evaluated), 2),
        hypothetical_omission_effect=round(-filtered, 2),
        news_unknown_candidates=sum(r["news"]["status"] == "UNKNOWN" for r in indexed.values()),
        limitation="Technical filter attribution only; does not estimate news-filter effects, new opportunities, "
        "sizing changes, and portfolio interactions. Not proof of improvement.",
    )
