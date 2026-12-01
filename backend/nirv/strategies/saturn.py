"""Saturn RSI trial: technical confirmation and a broker-calculated cash target.

A $10 target is not a guarantee of a winning trade or of net proceeds after costs.
"""

import math

from nirv.strategies.adaptive_exits import valid_levels

MAGIC_BASE = 1302030000
POLICY = "saturn_rsi_cash10_v1"


def confirmation_failures(review, direction):
    if not review:
        return ["confirmation_unavailable"]
    reasons = []
    if review["technical_decision"] != "PASS":
        reasons.extend(review.get("technical_reasons", []) or ["technical_review_not_passed"])
    facts = review["facts"]
    if facts.get("h1_bias") != direction:
        reasons.append("H1_alignment_required")
    if facts.get("reversal_confirmed") is not True:
        reasons.append("completed_bar_reversal_required")
    if facts.get("opposing_tickets"):
        reasons.append("opposing_GOLD_position")
    if review["news"]["status"] == "BLOCK":
        reasons.append("scheduled_news_blackout")
    return list(dict.fromkeys(reasons))


def check_positions(positions, symbol, side):
    if any(MAGIC_BASE <= p.magic < MAGIC_BASE + 100 for p in positions):
        raise ValueError("saturn_one_position_limit")
    if any(p.symbol == symbol and p.type != side for p in positions):
        raise ValueError("saturn_opposing_account_position")


def cash_target_price(mt5, symbol, side, volume, entry, info, target=10):
    """Find nearest profitable tick yielding at least target account-currency gross."""
    step = info.trade_tick_size
    if not all(math.isfinite(x) and x > 0 for x in (volume, entry, step, target)):
        raise ValueError("saturn_invalid_target_inputs")
    sign = 1 if side == mt5.ORDER_TYPE_BUY else -1

    def price(ticks):
        return round(entry + sign * ticks * step, info.digits)

    def profit(ticks):
        at = price(ticks)
        if at <= 0:
            raise ValueError("saturn_target_outside_price_range")
        value = mt5.order_calc_profit(side, symbol, volume, entry, at)
        if value is None or not math.isfinite(value):
            raise ValueError("saturn_target_calculation_unavailable")
        return value

    low, high = 0, 1
    for _ in range(40):
        if profit(high) >= target:
            break
        high *= 2
    else:
        raise ValueError("saturn_target_not_reachable")
    while low + 1 < high:
        middle = (low + high) // 2
        if profit(middle) >= target:
            high = middle
        else:
            low = middle
    return price(high)


def maintain_target(mt5, positions, known_tickets, emit, journal, authorize, halt_file, target=10):
    """Reconcile actual fills/partial volumes and exit at an observed gross target.

    Only Saturn tickets from this session are touched; protective stops never move.
    Broker TP remains effective if this process stops or disconnects.
    """
    for p in positions:
        if p.ticket not in known_tickets or not MAGIC_BASE <= p.magic < MAGIC_BASE + 100:
            continue
        info, tick = mt5.symbol_info(p.symbol), mt5.symbol_info_tick(p.symbol)
        if info is None or tick is None or not p.sl:
            emit(journal, "TARGET_DEFERRED", ticket=p.ticket, reason="symbol_quote_or_stop_unavailable")
            continue
        direction = "BUY" if p.type == mt5.ORDER_TYPE_BUY else "SELL"
        mark = tick.bid if direction == "BUY" else tick.ask
        profit = mt5.order_calc_profit(p.type, p.symbol, p.volume, p.price_open, mark)
        wanted = cash_target_price(mt5, p.symbol, p.type, p.volume, p.price_open, info, target)
        if profit is not None and profit >= target:
            request = dict(
                action=mt5.TRADE_ACTION_DEAL,
                position=p.ticket,
                symbol=p.symbol,
                type=mt5.ORDER_TYPE_SELL if direction == "BUY" else mt5.ORDER_TYPE_BUY,
                volume=p.volume,
                price=mark,
                deviation=20,
                magic=p.magic,
                comment="saturn:cash_exit",
                type_time=mt5.ORDER_TIME_GTC,
                type_filling=mt5.ORDER_FILLING_IOC,
            )
            event = "CASH_EXIT"
        elif abs(p.tp - wanted) >= info.trade_tick_size / 2 and valid_levels(direction, p.sl, wanted, tick, info):
            request = dict(action=mt5.TRADE_ACTION_SLTP, position=p.ticket, symbol=p.symbol, sl=p.sl, tp=wanted)
            event = "TARGET_ADJUST"
        else:
            continue
        if not authorize():
            continue
        current = mt5.positions_get(ticket=p.ticket)
        if not current or current[0].magic != p.magic or current[0].symbol != p.symbol:
            continue
        current = current[0]
        if event == "TARGET_ADJUST":
            if not current.sl:
                continue
            request["sl"] = current.sl  # Never undo a tighter stop placed after the first snapshot.
        else:
            latest = mt5.symbol_info_tick(p.symbol)
            if latest is None:
                continue
            request["price"] = latest.bid if direction == "BUY" else latest.ask
            request["volume"] = current.volume
            gain = mt5.order_calc_profit(current.type, p.symbol, current.volume, current.price_open, request["price"])
            if gain is None or gain < target:
                continue
        checked = mt5.order_check(request)
        if checked is None or checked.retcode != 0:
            emit(journal, "TARGET_DEFERRED", ticket=p.ticket, reason="broker_check_failed")
            continue
        emit(journal, event + "_INTENT", ticket=p.ticket, request=request, observed_gross_profit=profit)
        result = mt5.order_send(request)
        if result is None or result.retcode in (mt5.TRADE_RETCODE_TIMEOUT, mt5.TRADE_RETCODE_CONNECTION):
            halt_file.write_text("Uncertain Saturn exit/amendment; reconcile broker before new entries.")
            emit(journal, event + "_UNCERTAIN", ticket=p.ticket)
            return
        emit(
            journal,
            event + "_RESULT",
            ticket=p.ticket,
            retcode=result.retcode,
            comment=result.comment,
            target_gross=target,
        )
