import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from nirv.strategies.saturn import (
    MAGIC_BASE,
    cash_target_price,
    check_positions,
    confirmation_failures,
    maintain_target,
)

spec = importlib.util.spec_from_file_location("saturn_runner", Path(__file__).parents[1] / "demo_catalog_session.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def info():
    return NS(
        volume_min=0.01,
        volume_max=50,
        volume_step=0.01,
        trade_tick_size=0.01,
        digits=2,
        trade_stops_level=0,
        trade_freeze_level=0,
        point=0.01,
        visible=True,
    )


def profit(side, symbol, volume, entry, exit):
    return (exit - entry if side == 0 else entry - exit) * volume * 100


@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("volume", [0.01, 0.02, 0.05])
def test_cash_target_is_nearest_tick_at_or_above_ten_dollars(side, volume):
    broker = NS(ORDER_TYPE_BUY=0, order_calc_profit=profit)
    target = cash_target_price(broker, "GOLD", side, volume, 4000, info())
    assert profit(side, "GOLD", volume, 4000, target) >= 10
    closer = target - 0.01 if side == 0 else target + 0.01
    assert profit(side, "GOLD", volume, 4000, closer) < 10 + 1e-9


def test_unavailable_broker_calculation_never_creates_target():
    broker = NS(ORDER_TYPE_BUY=0, order_calc_profit=lambda *args: None)
    with pytest.raises(ValueError, match="unavailable"):
        cash_target_price(broker, "GOLD", 0, 0.01, 4000, info())


def test_confirmation_requires_all_independent_technical_conditions():
    review = dict(
        technical_decision="PASS",
        facts=dict(h1_bias="BUY", reversal_confirmed=True, opposing_tickets=[]),
        news=dict(status="UNKNOWN"),
    )
    assert confirmation_failures(review, "BUY") == []  # UNKNOWN is disclosed, not described as validated news.
    review["facts"]["opposing_tickets"] = [1]
    assert "opposing_GOLD_position" in confirmation_failures(review, "BUY")
    review["facts"].update(h1_bias="NEUTRAL", reversal_confirmed=False)
    assert "H1_alignment_required" in confirmation_failures(review, "BUY")
    assert "completed_bar_reversal_required" in confirmation_failures(review, "BUY")
    review["news"]["status"] = "BLOCK"
    assert "scheduled_news_blackout" in confirmation_failures(review, "BUY")
    assert confirmation_failures(None, "BUY") == ["confirmation_unavailable"]


def test_saturn_one_position_and_cross_session_opposite_guard():
    with pytest.raises(ValueError, match="one_position"):
        check_positions([NS(magic=MAGIC_BASE, symbol="GOLD", type=0)], "GOLD", 0)
    with pytest.raises(ValueError, match="opposing"):
        check_positions([NS(magic=1302020010, symbol="GOLD", type=1)], "GOLD", 0)


def test_pluto_one_lot_is_a_ceiling_not_a_forced_size():
    broker = NS(order_calc_profit=profit)
    volume, risk = runner.select_volume(broker, "GOLD", 0, 100, 99, info(), 25, max_volume=1)
    assert volume == 0.25 and risk == 25
    volume, risk = runner.select_volume(broker, "GOLD", 0, 100, 99, info(), 1000, max_volume=1)
    assert volume == 1 and risk == 100


@pytest.mark.parametrize("offset", [0, 92])
def test_target_reconciliation_preserves_a_newly_tightened_stop(tmp_path, offset):
    original = NS(ticket=1, magic=MAGIC_BASE+offset, symbol="GOLD", type=0, volume=0.01, price_open=100, sl=95, tp=0)
    current = NS(**(vars(original) | dict(sl=99)))
    sent = []
    broker = NS(
        ORDER_TYPE_BUY=0,
        TRADE_ACTION_SLTP=6,
        TRADE_RETCODE_TIMEOUT=10,
        TRADE_RETCODE_CONNECTION=11,
        positions_get=lambda **kw: [current],
        symbol_info=lambda s: info(),
        symbol_info_tick=lambda s: NS(bid=101, ask=101.2),
        order_calc_profit=profit,
        order_check=lambda req: NS(retcode=0),
        order_send=lambda req: sent.append(req) or NS(retcode=10009, comment="done"),
    )
    maintain_target(broker, [original], {1}, lambda *a, **k: None, tmp_path / "j", lambda: True, tmp_path / "halt")
    assert sent[0]["sl"] == 99 and sent[0]["tp"] == 110


def test_catalog_cash_exit_closes_only_the_qualifying_owned_trade(tmp_path):
    owned = NS(ticket=1, magic=MAGIC_BASE+92, symbol="GOLD", type=0,
               volume=.05, price_open=100, sl=98, tp=102)
    foreign = NS(ticket=2, magic=1302020000)
    sent=[]
    broker = NS(ORDER_TYPE_BUY=0, ORDER_TYPE_SELL=1, TRADE_ACTION_DEAL=1,
                ORDER_TIME_GTC=0, ORDER_FILLING_IOC=1, TRADE_RETCODE_TIMEOUT=10,
                TRADE_RETCODE_CONNECTION=11, positions_get=lambda **kw: [owned],
                symbol_info=lambda s: info(), symbol_info_tick=lambda s: NS(bid=102.1, ask=102.3),
                order_calc_profit=profit, order_check=lambda req: NS(retcode=0),
                order_send=lambda req: sent.append(req) or NS(retcode=10009, comment="done"))
    maintain_target(broker, [owned,foreign], {1,2}, lambda *a, **kw: None,
                    tmp_path/'journal', lambda: True, tmp_path/'halt')
    assert len(sent)==1 and sent[0]['position']==1 and sent[0]['volume']==.05
    assert sent[0]['type']==1


def test_foreign_positions_cannot_be_closed_or_modified(tmp_path):
    p = NS(ticket=1, magic=1302020010)
    maintain_target(NS(), [p], {1}, lambda *a, **k: None, tmp_path / "j", lambda: True, tmp_path / "halt")


@pytest.mark.parametrize("confirmed", [True, False])
@pytest.mark.parametrize("catalog", [False, True])
def test_saturn_runner_confirmation_or_catalog_mode(tmp_path, monkeypatch, confirmed, catalog):
    clock = [1800.0]
    orders = []

    class Broker:
        ACCOUNT_TRADE_MODE_DEMO = 1
        ACCOUNT_MARGIN_MODE_RETAIL_HEDGING = 2
        TIMEFRAME_M15 = 15
        TIMEFRAME_M30 = 30
        TIMEFRAME_H1 = 60
        ORDER_TYPE_BUY = 0
        ORDER_TYPE_SELL = 1
        TRADE_ACTION_DEAL = 1
        ORDER_TIME_GTC = 0
        ORDER_FILLING_IOC = 1
        TRADE_RETCODE_TIMEOUT = 10
        TRADE_RETCODE_CONNECTION = 11
        TRADE_RETCODE_DONE = 12
        TRADE_RETCODE_DONE_PARTIAL = 13

        def initialize(self, **kw):
            return True

        def shutdown(self):
            pass

        def account_info(self):
            return NS(
                trade_mode=1,
                currency="USD",
                margin_mode=2,
                trade_allowed=True,
                trade_expert=True,
                equity=10000,
                login=1,
                server="test",
            )

        def terminal_info(self):
            return NS(connected=True, trade_allowed=True, tradeapi_disabled=False)

        def positions_get(self, **kw):
            own = [
                NS(
                    ticket=i + 1,
                    sl=o["sl"],
                    tp=o["tp"],
                    type=o["type"],
                    symbol=o["symbol"],
                    volume=o["volume"],
                    price_open=o["price"],
                    price_current=99.8,
                    magic=o["magic"],
                )
                for i, o in enumerate(orders)
            ]
            if catalog:
                own.append(NS(ticket=999, magic=1302020000, symbol="GOLD", type=1,
                              volume=1, sl=120, price_open=100, price_current=100, tp=0))
            return own

        def symbol_info(self, s):
            return info()

        def symbol_info_tick(self, s):
            return NS(bid=99.8, ask=100, time=1800)

        def copy_rates_from_pos(self, s, tf, start, count):
            assert tf in ((15, 30, 60) if catalog else (15,))
            return [dict(open=99, high=101, low=95, close=100, tick_volume=10, time=900)] * 200

        def order_calc_profit(self, *args):
            return profit(*args)

        def order_check(self, req):
            return NS(retcode=0)

        def last_error(self):
            return "none"

        def order_send(self, req):
            assert MAGIC_BASE <= req["magic"] < MAGIC_BASE+100 and req["volume"] <= 0.05
            assert abs(profit(req["type"], req["symbol"], req["volume"], req["price"], req["sl"])) <= 10
            assert profit(req["type"], req["symbol"], req["volume"], req["price"], req["tp"]) >= 10
            orders.append(req)
            return NS(retcode=12, order=len(orders), price=req["price"], volume=req["volume"])

    class Client:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, path):
            return NS(raise_for_status=lambda: None, json=lambda: dict(active=False))

    monkeypatch.setattr(runner.httpx, "Client", Client)
    monkeypatch.setattr(runner.time, "time", lambda: clock[0])
    monkeypatch.setattr(runner.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(runner, "strategy_enabled", lambda s: True)
    def setup(*args, **kwargs):
        return NS(confluence=NS(direction="BUY", confluences=["rsi_countertrend"]), stop_loss=95)
    monkeypatch.setattr(runner, "evaluate_catalog_strategy", setup)
    monkeypatch.setattr(runner, "evaluate_pluto4_strategy", setup)
    monkeypatch.setattr(
        runner,
        "record_shadow_review",
        lambda *a, **kw: "observation" if catalog else dict(
            review_id="test",
            technical_decision="PASS",
            facts=dict(h1_bias="BUY", reversal_confirmed=confirmed, opposing_tickets=[]),
            news=dict(status="UNKNOWN"),
        ),
    )
    args = NS(
        profile="saturn",
        saturn_catalog=catalog,
        max_volume=0.05,
        guarded=True,
        adaptive_exits=False,
        reviewer=True,
        variant="pluto4",
        end_at=datetime.fromtimestamp(1860, timezone.utc).isoformat(),
        output_dir=str(tmp_path),
        symbol="GOLD",
        risk_dollars=0,
        total_risk_dollars=0,
        backend="http://test",
        interval=30,
        max_spread=0.5,
    )
    runner.run(args, Broker())
    assert len(orders) == (30 if catalog else 1 if confirmed else 0)
    assert len(list(tmp_path.glob("*-demo.jsonl"))) == (10 if catalog else 1)
    if catalog:
        assert len({o['magic'] for o in orders}) == 30
        assert sum(abs(profit(o['type'],o['symbol'],o['volume'],o['price'],o['sl'])) for o in orders) > 100
    started = json.loads((tmp_path / "rsi_countertrend-demo.jsonl").read_text().splitlines()[0])
    assert started["profile"] == "saturn" and started["cash_target_gross"] == 10
