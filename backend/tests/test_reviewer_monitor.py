import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

spec = importlib.util.spec_from_file_location("reviewer_monitor", Path(__file__).parents[1] / "reviewer_monitor.py")
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)


def test_partial_append_is_ignored_but_corrupt_middle_is_not(tmp_path):
    path = tmp_path / "journal.jsonl"
    path.write_text('{"event":"SCAN"}\n{"eve')
    assert monitor.rows(path) == [{"event": "SCAN"}]
    path.write_text('{"eve\n{"event":"SCAN"}\n')
    with pytest.raises(json.JSONDecodeError):
        monitor.rows(path)


def test_monitor_is_read_only_preserves_peak_and_excludes_legacy_entries(tmp_path):
    path = tmp_path / "donchian_breakout-demo.jsonl"
    path.write_text(
        json.dumps(
            dict(
                event="FILLED",
                ticket=7,
                timeframe="M15",
                direction="BUY",
                entry=100,
                stop_loss=90,
                take_profit=0,
                volume=0.01,
                planned_risk=10,
                magic=1302020010,
            )
        )
    )
    p = NS(ticket=7, type=0, symbol="GOLD", magic=1302020010, volume=0.01, price_open=100, sl=110)
    tick = NS(bid=125, ask=125.2)
    broker = NS(
        initialize=lambda **kw: True,
        shutdown=lambda: None,
        ACCOUNT_TRADE_MODE_DEMO=1,
        ORDER_TYPE_BUY=0,
        DEAL_ENTRY_OUT=1,
        DEAL_ENTRY_OUT_BY=3,
        TIMEFRAME_M15=15,
        TIMEFRAME_H1=60,
        account_info=lambda: NS(trade_mode=1, equity=10000),
        terminal_info=lambda: NS(connected=True),
        positions_get=lambda: [p],
        history_deals_get=lambda **kw: [NS(entry=0, profit=0, commission=-0.2, swap=0, fee=0)],
        symbol_info_tick=lambda symbol: tick,
        symbol_info=lambda symbol: NS(),
        order_calc_profit=lambda side, symbol, volume, entry, exit: exit - entry,
        copy_rates_from_pos=lambda *args: [dict(open=100, high=101, low=99, close=100)] * 60,
    )
    # No order_send/order_check/modify functions exist on this broker.
    first = monitor.snapshot(tmp_path, broker)
    assert first["positions"][0]["decision"] == "REVIEW_PROFIT_GIVEBACK"
    assert first["positions"][0]["potential_giveback_gross"] == 15
    assert first["metrics"]["evaluated_closed_trades"] == 0
    assert not first["positions"][0]["reviewed_before_entry"]
    tick.bid = 124
    second = monitor.snapshot(tmp_path, broker)
    assert second["positions"][0]["sampled_peak_gross"] == 25
    assert (tmp_path / "reviewer-latest.html").exists()
    assert p.sl == 110
