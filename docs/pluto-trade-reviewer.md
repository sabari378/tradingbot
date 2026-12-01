# Pluto “why” reviewer — observation trial

The reviewer is deterministic, read-only, and separate from strategy votes. It does not predict a winning trade or authorize execution. Entry reviews run before the existing execution checks when the catalog runner has `--reviewer`. The existing strategy, sizing, risk controls, and exit rules remain authoritative during this observation trial. Even BLOCK and DEFER reviews do not prevent orders.

## First policy: why_review_v1

- A trade opposing an existing same-symbol position must have a completed directional candle closing above the preceding candle's high for BUY, or below its low for SELL. A band break alone is not reversal confirmation.
- H1 alignment uses completed-bar close and SMA20/SMA50: close > SMA20 > SMA50 is BUY alignment; the inverse is SELL alignment; otherwise NEUTRAL. This is a proposed filter, not proof of market direction.
- Trend entries against directional H1 alignment receive a technical BLOCK. Other entries against H1 need the reversal confirmation above. Missing bar/portfolio/quote evidence produces DEFER.
- Every review includes facts, reason codes, version, source bar cutoff, H1 closes, portfolio ticket conflicts and timestamp. Review IDs link actual FILLED records to their prospective review. REVIEW_ERROR is recorded separately; observer failure does not change baseline eligibility.
- Scheduled-news status is UNKNOWN by default. No live news provider is connected, and there is no headline sentiment model. UNKNOWN is never presented as a clear calendar. It makes the overall recommendation DEFER unless another check already blocks the candidate.
- Optional `--news-calendar PATH` accepts a sourced JSON snapshot refreshed within 15 minutes and covering the review time. High-impact USD events within 15 minutes before/after the event receive BLOCK. Windows and freshness thresholds are fixed trial assumptions. Unscheduled news remains UNKNOWN even with a clear scheduled calendar.

Calendar schema (fixture only, not an actual release calendar):

```json
{
  "source": "name or URL of maintained calendar provider",
  "updated_at": "2026-11-10T16:30:00+00:00",
  "coverage_start": "2026-11-10T00:00:00+00:00",
  "coverage_end": "2026-11-11T00:00:00+00:00",
  "events": [
    {"name": "Example event only", "currency": "USD", "impact": "high", "at": "2026-11-10T16:40:00+00:00"}
  ]
}
```

## Open-position review

`backend/reviewer_monitor.py` only reads the demo account and the selected session's tickets. It reports original entry reasons, current-context conflicts, floating gross P/L, gross P/L at the existing stop, and potential profit giveback. It flags a review when sampled peak profit reaches 2 initial R and the current stop permits at least 1R of giveback. It does not submit any order or modify any stop. Fees, gaps and slippage can change actual exit proceeds.

Peaks start at reviewer activation and are polled every 30 seconds. They are lower bounds, not complete tick-level maximum favourable excursion. Current-context assessments of existing positions are explicitly not entry-time reviews.

## Viewing and running

The local report is at `http://127.0.0.1:8200/`; JSON is at `/api/status`. It refreshes every 15 seconds and exposes no order endpoints. Snapshot failures are displayed as unavailable, rather than preserving an apparently live old snapshot.

```powershell
.venv\Scripts\python.exe backend/reviewer_monitor.py --folder backend/data/SESSION --end-at 2026-11-10T17:00:00-05:00 --port 8200
```

Use the same folder and cutoff as the trading runner. Stop this report service at cutoff; stored JSON/Markdown/HTML remain in the session folder. Add `--reviewer` to the normal guarded runner arguments. On restart preserve the same risk-state file and consumed-signal journals.

## Performance measurement

Only trades that received a review before execution enter performance attribution. Earlier trades are labelled unreviewed; unfilled candidates and unresolved broker history do not get invented outcomes. For prospectively reviewed closed trades, report technical-filter wins missed, losses filtered, and the net sum of actual outcomes that would have been omitted. Show the effect with its sign; a positive value is not assumed.

This is conditional entry-filter attribution, not a portfolio backtest: it ignores changed sizing, later entry opportunities, portfolio interactions, and news-filter effects. Profit-giveback flags are diagnostic only; no tighter-stop return simulation is claimed. Observation mode itself cannot improve the account's P/L. Collect later outcomes before deciding whether to enable specific blocking or exit rules.

The running session's journal records the activation time. At first activation, the existing Donchian SELL and Bollinger BUY were already open and are excluded from prospective entry-filter performance.

Validation covers opposing trades, reversal evidence, missing context, stale/malformed calendar data, news windows, giveback math, persistent sampled peaks, partial journal appends, and unchanged order counts despite DEFER reviews. Backend/gateway suite: 147 passed; one known existing `/api/v1/strategy-tests` endpoint test fails with 404.
