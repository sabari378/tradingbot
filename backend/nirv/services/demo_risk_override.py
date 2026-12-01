"""Explicit, expiring demo overrides. Never changes account eligibility."""

import math
from datetime import datetime, timezone


def validate_expiry(args, cutoff, end, now):
    if cutoff.tzinfo is None or end.tzinfo is None:
        raise ValueError("override expiry requires a timezone")
    today = datetime.fromtimestamp(now, timezone.utc).astimezone(cutoff.tzinfo).date()
    overnight = getattr(args, "allow_overnight_demo_override", False)
    if cutoff.timestamp() <= now or end > cutoff:
        raise ValueError("override must expire in the future, at or after session end")
    if overnight:
        if cutoff.timestamp() - now > 86400:
            raise ValueError("overnight demo override cannot exceed 24 hours")
    elif cutoff.date() != today:
        raise ValueError("override must expire today unless overnight demo override is explicit")


def override_active(args, now):
    until = getattr(args, "demo_risk_override_until", None)
    return bool(until and getattr(args, "fixed_volume", None) and now < datetime.fromisoformat(until).timestamp())


def validate_override(args, now):
    until_drawdown = getattr(args, "ignore_session_drawdown_until", None)
    if until_drawdown:
        cutoff = datetime.fromisoformat(until_drawdown)
        end = datetime.fromisoformat(args.end_at)
        if getattr(args, "profile", None) != "saturn" or not getattr(args, "guarded", False):
            raise ValueError("drawdown override requires guarded Saturn demo")
        validate_expiry(args, cutoff, end, now)
    volume = getattr(args, "fixed_volume", None)
    until = getattr(args, "demo_risk_override_until", None)
    if volume is None and until is None:
        return
    if volume is None or until is None:
        raise ValueError("fixed volume and explicit demo risk override expiry are both required")
    if getattr(args, "profile", "pluto") != "pluto" or not getattr(args, "guarded", False):
        raise ValueError("fixed-volume override is restricted to guarded Pluto demo sessions")
    if not math.isfinite(volume) or not 0 < volume <= min(getattr(args, "max_volume", 1), 1):
        raise ValueError("fixed demo volume must be positive and no greater than one lot or max-volume")
    cutoff = datetime.fromisoformat(until)
    end = datetime.fromisoformat(args.end_at)
    validate_expiry(args, cutoff, end, now)


def drawdown_override_active(args, now):
    until = getattr(args, "ignore_session_drawdown_until", None)
    return bool(getattr(args, "profile", None) == "saturn" and until
                and now < datetime.fromisoformat(until).timestamp())


def fixed_volume_risk(mt5, symbol, side, entry, stop, info, volume):
    steps = (volume - info.volume_min) / info.volume_step
    if not info.volume_min <= volume <= info.volume_max or abs(steps - round(steps)) > 1e-7:
        raise ValueError("fixed_volume_invalid_for_broker")
    pnl = mt5.order_calc_profit(side, symbol, volume, entry, stop)
    if pnl is None or not math.isfinite(pnl) or pnl >= 0:
        raise ValueError("fixed_volume_stop_risk_unavailable")
    return volume, abs(pnl)
