import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

spec = importlib.util.spec_from_file_location(
    "demo_history_audit", Path(__file__).parents[1] / "analyze_demo_history.py"
)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_metrics_drawdown_breakeven_and_winner_concentration():
    trades = [
        dict(position_id=i, status="CLOSED", net=net, exit_time_msc=i, planned_risk=10)
        for i, net in enumerate((20, -10, -15, 5, 0))
    ]
    result = audit.metrics(trades)
    assert result["net"] == 0
    assert (result["wins"], result["losses"], result["breakeven"]) == (2, 2, 1)
    assert result["profit_factor"] == 1
    assert result["realized_trade_sequence_drawdown"] == 25
    assert result["longest_losing_streak"] == 2
    assert result["net_without_largest_winner"] == -20
    assert result["mean_recorded_R"] == 0


def test_order_ticket_mapping_deduplicates_fills_and_reconciles_balance(tmp_path):
    fill = dict(event="DEMO_ORDER_FILLED", broker_ticket="11", timestamp="2026-08-25T00:00:00+00:00")
    (tmp_path / "gold-demo-m5.jsonl").write_text(json.dumps(fill) + "\n" + json.dumps(fill))

    def deal(**fields):
        return NS(
            **(
                dict(
                    type=0,
                    position_id=99,
                    order=11,
                    entry=0,
                    time=1,
                    time_msc=1000,
                    ticket=1,
                    symbol="GOLD",
                    volume=0.01,
                    profit=0,
                    commission=0,
                    swap=0,
                    fee=0,
                    reason=3,
                )
                | fields
            )
        )

    deals = [
        deal(type=2, position_id=0, profit=10000),
        deal(),
        deal(ticket=2, type=1, entry=1, order=12, time=2, time_msc=2000, profit=20, reason=5),
    ]
    broker = NS(
        initialize=lambda **kw: True,
        shutdown=lambda: None,
        account_info=lambda: NS(trade_mode=1, currency="USD", balance=10020, equity=10020),
        positions_get=lambda: [],
        history_deals_get=lambda *args: deals,
        ACCOUNT_TRADE_MODE_DEMO=1,
        DEAL_TYPE_BUY=0,
        DEAL_TYPE_SELL=1,
        DEAL_ENTRY_IN=0,
        DEAL_ENTRY_OUT=1,
        DEAL_ENTRY_OUT_BY=3,
        DEAL_REASON_TP=5,
    )
    result = audit.audit(tmp_path, broker)
    assert result["fill_rows"] == 2
    assert result["duplicate_fill_rows"] == 1
    assert result["attributed"]["closed"] == 1
    assert result["attributed"]["net"] == 20
    assert result["balance_reconciliation_difference"] == 0
    assert result["trades"][0]["position_id"] == 99
    assert result["trades"][0]["exit_reasons"] == ["TP"]
    assert result["unmatched_journal_tickets"] == []


def test_unavailable_history_is_not_reported_as_zero_trades(tmp_path):
    broker = NS(
        initialize=lambda **kw: True,
        shutdown=lambda: None,
        account_info=lambda: NS(trade_mode=1),
        positions_get=lambda: [],
        history_deals_get=lambda *args: None,
        ACCOUNT_TRADE_MODE_DEMO=1,
    )
    with pytest.raises(RuntimeError, match="history unavailable"):
        audit.audit(tmp_path, broker)
