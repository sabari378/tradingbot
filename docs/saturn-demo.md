# Saturn cash-target trial and parallel Pluto — November 16, 2026

## Active revision — November 17, 2026

The user requested the full Pluto strategy set without Saturn's additional confirmation filters.
`--saturn-catalog` selects `saturn_catalog_cash10_v2`: all ten Pluto 4 strategies on
M15/M30/H1, observation-only reviews, no H1/reversal/opposing-position confirmation,
no 90-second freshness gate, and no position-count, correlated-position, or aggregate
account-risk cap. Each strategy/timeframe may enter once per qualifying closed candle;
restart retains consumed signals. Entries still require an actual strategy signal.

Each position has its own $10 gross target, an initial protective SL, maximum volume
0.05 and maximum planned loss min($10, 0.25% equity). Minimum lot, broker stops/margin,
spread, strategy toggles, demo-account eligibility, emergency stop and uncertain-order
halts still apply. No overall basket-profit exit or guaranteed net profit is implied.
Multiple trades can collectively lose more than $10. Saturn magic numbers now use
1302030000 + strategy_index * 10 + timeframe_index; exits route to the owning journal
and cannot touch Pluto positions. The existing session-loss override expires at
5 PM America/Indianapolis on November 17, as does this testing session.

The RSI-only policy below documents the earlier version; its confirmation and
single-position restrictions remain available when `--saturn-catalog` is omitted.

Saturn is a new demo-only profile in `backend/demo_catalog_session.py`. Its purpose is to test technically confirmed RSI entries with a $10 gross-profit target per trade. Neither the strategy nor its confirming reviewer guarantees a profit. A losing trade exits at its protective stop; gaps, fees, swap and execution differences can change the realized amount.

## Saturn policy: saturn_rsi_cash10_v1

- GOLD.i#, M15 entries only; the existing RSI(14) recovery rule crosses above 30 for BUY or below 70 for SELL.
- Independent technical review must PASS, a completed directional candle must close beyond the previous candle's high/low, and H1 close/SMA20/SMA50 alignment must agree with the entry.
- No existing opposite-direction GOLD position anywhere on the account; at most one Saturn position. This does not stop Pluto from subsequently proposing its own opposite trade.
- Only signals within 90 seconds of the signal bar's scheduled close are eligible. Previously consumed/stale candles are not retried.
- Maximum volume 0.05 lots, never forced. Initial stop uses the existing strategy-derived 1.5 ATR stop. Maximum planned risk is the smaller of $10, 0.25% equity, and remaining account/session risk capacity. If the minimum lot cannot fit, skip the trade rather than widen risk.
- Solve for the nearest broker price tick at which `order_calc_profit` reaches at least $10 gross at the chosen volume. The TP is sent with entry, then reconciled against actual entry price/volume. The runner can request a market exit if an executable quote already shows at least $10 gross. No claim of exact net $10 proceeds is made.
- Stops never widen during TP reconciliation. Broker TP/SL remain after cutoff or disconnection. Uncertain submission/exit outcomes halt new entries for reconciliation.
- A supplied fresh news calendar can veto an event window. There is no connected live calendar/headline provider today. UNKNOWN news is disclosed and is not a news validation pass; this is a technical-confirmation trial.

## Parallel Pluto

Pluto keeps all ten existing strategy toggles, M15/M30/H1, Pluto 4 signals and guarded adaptive exits. Its maximum-volume argument is now 1.0, as requested. Planned per-trade risk remains capped at 0.25% equity, so actual lot sizes can remain much smaller than one lot. This is a changed maximum-size experiment and should not be silently pooled with the earlier 0.05-cap trial as an identical configuration.

Both cooperating runners hold a shared OS file lock over each account-check / scan / submission / amendment cycle. Their account-wide 1% marked-price-to-stop budget includes every open position from both sessions and other strategies. This coordinates these two runners, not unrelated EAs or manual orders. Each session persists its starting equity and 1% entry-pause threshold and binds to the demo account. This is a session loss limit, not a new calendar-day risk implementation.

## Run commands

```powershell
.venv\Scripts\python.exe backend/demo_catalog_session.py --profile pluto --variant pluto4 --adaptive-exits --guarded --reviewer --max-volume 1 --end-at 2026-11-16T17:00:00-05:00 --output-dir backend/data/pluto4-guarded-SESSION
.venv\Scripts\python.exe backend/demo_catalog_session.py --profile saturn --variant pluto4 --guarded --reviewer --max-volume 0.05 --end-at 2026-11-16T17:00:00-05:00 --output-dir backend/data/saturn-SESSION
```

Use distinct folders and magic numbers. Pluto retains magic base 1302020000; Saturn uses 1302030000. Keep separate immutable experiment manifests, journals and broker-position reconciliation. The Pluto reviewer remains observation-only; Saturn enforces the stricter technical confirmation in its runner.

The regular strategy dashboard labels Saturn separately. Read-only reviewer reports can run on port 8200 for Pluto and 8300 for Saturn. Both monitors stop at their specified cutoff; broker SL/TP remain.

## Evaluation

Track every candidate rejection, fill, actual net outcome, target achievement, drawdown and risk. Report lots actually used, rather than claiming the configured cap was used. A $10 target changes the payoff distribution and can still lose money over a sequence of trades. Compare separate session outcomes with account-wide risk interactions disclosed; these are not two isolated brokerage accounts.

Validation: 165 tests passed, including cash-target rounding for both directions and volumes, risk-limited sizing under the one-lot ceiling, confirmation gating, cross-session opposite-position checks, one-position enforcement, stop preservation, and two-process lock serialization. The known unrelated `/api/v1/strategy-tests` endpoint test still fails with 404. New modules pass Ruff.
