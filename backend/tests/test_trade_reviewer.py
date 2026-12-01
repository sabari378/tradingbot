from datetime import datetime, timedelta, timezone

import pytest

from nirv.market.candles import Candle
from nirv.services.trade_reviewer import entry_review, news_review, performance_report, position_review

NOW = datetime(2026, 11, 10, 16, 30, tzinfo=timezone.utc)


def bars():
    return [Candle(160 - i, 161 - i, 158 - i, 159 - i) for i in range(60)]


def review(**overrides):
    values = dict(
        strategy="bollinger_reversion",
        direction="BUY",
        symbol="GOLD",
        signal_key="M15:1",
        candles=bars(),
        h1_candles=bars(),
        positions=[],
        bid=99,
        ask=99.2,
        now=NOW,
    )
    return entry_review(**(values | overrides))


def calendar():
    return dict(
        source="test-fixture",
        updated_at=NOW.isoformat(),
        coverage_start=(NOW - timedelta(hours=1)).isoformat(),
        coverage_end=(NOW + timedelta(hours=1)).isoformat(),
        events=[],
    )


def test_opposing_buy_requires_actual_reversal_and_explains_why():
    r = review(positions=[dict(ticket=1, symbol="GOLD", direction="SELL")])
    assert r["technical_decision"] == "BLOCK"
    assert "opposing_position_without_confirmed_reversal" in r["reasons"]
    assert r["facts"]["h1_bias"] == "SELL"
    assert r["mode"] == "observation_only"


def test_confirmed_reversal_can_pass_technical_but_news_is_still_unknown():
    cs = bars()
    cs[-1] = Candle(99, 107, 98, 106)
    r = review(candles=cs, positions=[dict(ticket=1, symbol="GOLD", direction="SELL")])
    assert r["facts"]["reversal_confirmed"]
    assert r["technical_decision"] == "PASS"
    assert r["decision"] == "DEFER"
    assert r["news"]["status"] == "UNKNOWN"


def test_trend_buy_against_h1_is_blocked_even_with_short_term_reversal():
    assert review(strategy="donchian_breakout")["technical_decision"] == "BLOCK"


def test_same_direction_and_unrelated_symbol_are_not_conflicts():
    r = review(direction="SELL", positions=[dict(ticket=1, symbol="OTHER", direction="BUY")], news=calendar())
    assert r["technical_decision"] == "PASS"
    assert r["facts"]["opposing_tickets"] == []
    assert r["decision"] == "PASS"


@pytest.mark.parametrize("field,value", [("h1_candles", []), ("positions", None), ("bid", float("nan"))])
def test_missing_evidence_is_defer_not_pass(field, value):
    assert review(**{field: value})["technical_decision"] == "DEFER"


def test_news_must_be_fresh_sourced_and_cover_now():
    assert news_review(None, NOW)["status"] == "UNKNOWN"
    assert news_review(calendar(), NOW)["status"] == "CLEAR"
    assert (
        news_review(calendar() | {"updated_at": (NOW - timedelta(minutes=16)).isoformat()}, NOW)["status"] == "UNKNOWN"
    )
    assert news_review(calendar() | {"source": ""}, NOW)["status"] == "UNKNOWN"
    assert (
        news_review(calendar() | {"coverage_end": (NOW - timedelta(seconds=1)).isoformat()}, NOW)["status"] == "UNKNOWN"
    )
    assert news_review(calendar() | {"updated_at": "2026-11-10T16:30:00"}, NOW)["status"] == "UNKNOWN"


def test_high_impact_event_blocks_with_source_time_and_name():
    event = dict(name="Fixture CPI", currency="USD", impact="high", at=(NOW + timedelta(minutes=10)).isoformat())
    r = news_review(calendar() | {"events": [event]}, NOW)
    assert r["status"] == "BLOCK"
    assert r["events"][0]["name"] == "Fixture CPI"
    assert r["unscheduled_headlines"] == "UNKNOWN"


def test_sell_profit_giveback_is_quantified_without_modifying_stop():
    r = position_review(
        ticket=1,
        direction="SELL",
        entry=4082.57,
        stop=4050.39,
        mark=4022.25,
        initial_risk=12.92,
        floating_gross=60.32,
        locked_gross=32.18,
    )
    assert r["decision"] == "REVIEW_PROFIT_GIVEBACK"
    assert r["potential_giveback_gross"] == 28.14
    assert r["stop"] == 4050.39


def test_sampled_peak_persists_and_alert_does_not_fire_without_giveback():
    r = position_review(
        ticket=1,
        direction="BUY",
        entry=100,
        stop=110,
        mark=111,
        initial_risk=10,
        floating_gross=11,
        locked_gross=10,
        prior_peak_gross=25,
    )
    assert r["sampled_peak_gross"] == 25
    assert r["decision"] == "OBSERVE"


def test_performance_excludes_hindsight_unfilled_and_unresolved_trades():
    reviews = [review(), review(signal_key="M15:2"), review(signal_key="M15:3")]
    trades = [
        dict(status="CLOSED", review_id=reviews[0]["review_id"], net=-20),
        dict(status="CLOSED", review_id=reviews[1]["review_id"], net=10),
        dict(status="CLOSED", review_id=None, net=-99),
        dict(status="OPEN", review_id=reviews[2]["review_id"], net=0),
    ]
    result = performance_report(reviews, trades)
    assert result["evaluated_closed_trades"] == 2
    assert result["would_filter_winners"] == 1
    assert result["would_filter_losers"] == 1
    assert result["hypothetical_omission_effect"] == 10
    assert result["unreviewed_closed_trades"] == 1


def test_review_identity_is_stable_across_restarts():
    assert review()["review_id"] == review()["review_id"]
    assert review(signal_key="M15:2")["review_id"] != review()["review_id"]
