from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

from nirv.services.demo_risk_override import fixed_volume_risk, override_active, validate_override
from nirv.services.demo_risk_override import drawdown_override_active


def config(**kwargs):
    return NS(
        **(
            dict(
                profile="pluto",
                guarded=True,
                fixed_volume=1,
                max_volume=1,
                demo_risk_override_until="2026-11-16T17:00:00-05:00",
                end_at="2026-11-16T17:00:00-05:00",
            )
            | kwargs
        )
    )


NOW = datetime(2026, 11, 16, 15, tzinfo=timezone.utc).timestamp()


def test_saturn_drawdown_override_is_scoped_and_expires():
    args = config(profile="saturn", fixed_volume=None, demo_risk_override_until=None,
                  ignore_session_drawdown_until="2026-11-16T17:00:00-05:00")
    validate_override(args, NOW)
    assert drawdown_override_active(args, NOW)
    assert not override_active(args, NOW)
    assert not drawdown_override_active(args, NOW + 86400)
    args.profile = "pluto"
    with pytest.raises(ValueError, match="guarded Saturn"):
        validate_override(args, NOW)
    args.profile = "saturn"
    args.ignore_session_drawdown_until = "2026-11-17T17:00:00-05:00"
    with pytest.raises(ValueError, match="expire today"):
        validate_override(args, NOW)


def test_override_is_active_only_until_its_explicit_expiry():
    args = config()
    validate_override(args, NOW)
    assert override_active(args, NOW)
    assert not override_active(args, datetime(2026, 11, 16, 22, tzinfo=timezone.utc).timestamp())
    assert not override_active(NS(), NOW)


@pytest.mark.parametrize("profile", ["pluto", "saturn"])
def test_explicit_overnight_override_is_bounded_and_expires(profile):
    now = datetime(2026, 11, 16, 23, 10, tzinfo=timezone.utc).timestamp()
    until = "2026-11-17T17:00:00-05:00"
    args = config(profile=profile, allow_overnight_demo_override=True, end_at=until,
                  demo_risk_override_until=until if profile == "pluto" else None,
                  fixed_volume=1 if profile == "pluto" else None,
                  ignore_session_drawdown_until=until if profile == "saturn" else None)
    validate_override(args, now)
    active = override_active if profile == "pluto" else drawdown_override_active
    assert active(args, now)
    assert not active(args, datetime.fromisoformat(until).timestamp())
    with pytest.raises(ValueError, match="24 hours"):
        validate_override(args, now - 7200)
    args.allow_overnight_demo_override = False
    with pytest.raises(ValueError, match="expire today"):
        validate_override(args, now)


@pytest.mark.parametrize(
    "changes",
    [
        dict(profile="saturn"),
        dict(fixed_volume=2),
        dict(demo_risk_override_until="2026-11-17T17:00:00-05:00"),
        dict(end_at="2026-11-17T17:00:00-05:00"),
        dict(guarded=False),
        dict(demo_risk_override_until=None),
    ],
)
def test_override_rejects_other_profiles_unbounded_or_future_requests(changes):
    with pytest.raises(ValueError):
        validate_override(config(**changes), NOW)


def test_fixed_volume_is_not_shrunk_to_the_normal_money_budget():
    broker = NS(order_calc_profit=lambda *args: -1500)
    info = NS(volume_min=0.01, volume_max=50, volume_step=0.01)
    assert fixed_volume_risk(broker, "GOLD", 0, 4000, 3985, info, 1) == (1, 1500)
    with pytest.raises(ValueError, match="invalid_for_broker"):
        fixed_volume_risk(broker, "GOLD", 0, 4000, 3985, info, 1.005)
