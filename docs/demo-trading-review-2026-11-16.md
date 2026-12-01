# Complete demo-trading review ? November 16, 2026

## Conclusion

The recorded bot tests are slightly profitable overall, but the combined edge is weak and inconsistent. The evidence supports more controlled demo validation, not larger risk or live deployment. The recent profitable period does not represent the entire history.

## Scope and reconciliation

- First timestamped logged bot fill: August 25, 2026. Latest logged fill: November 13, 2026. Reviewed through November 16, 2026 at 2026-11-16T11:34:09.057557+00:00.
- Reviewed 116 demo-source journals, including zero-fill trials. Paper trading and offline experiment files are excluded.
- All 320 unique logged fill tickets matched broker positions or their entry order IDs. No unmatched tickets, ambiguous strategy attributions, malformed source rows, or closed-volume mismatches were found.
- The connected USD demo account has 321 completed positions. One unlogged BTC position (+$6.16) is separated from the bot results.
- $10,000.00 of non-trading funding plus $203.69 net position P/L equals the $10,203.69 current balance exactly. Current equity equals balance; no positions are open.
- All profits below sum broker deal profit, commission, swap and fee. Win/loss classification is by complete position, not by individual fill/deal. Resumed-position and CLOSED notifications are not counted as additional trades.
- Full normalized evidence is saved locally in `.run/demo-audit-20261116.json`. Reproduce with `python backend/analyze_demo_history.py --output .run/demo-audit-20261116.json`. This tool only reads MT5.

## Overall results

| Measure | Journal-attributed bot trades | Entire demo account |
|---|---:|---:|
| Completed positions | 320 | 321 |
| Winners | 121 | 122 |
| Losers | 198 | 198 |
| Breakeven | 1 | 1 |
| Net USD | 197.53 | 203.69 |
| Win rate % | 37.81 | 38.01 |
| Profit factor | 1.053 | 1.054 |
| Average winner USD | 32.68 | 32.46 |
| Average loser USD | -18.97 | -18.97 |
| Average position USD | 0.62 | 0.63 |
| Realized trade-sequence drawdown USD | 902.85 | 902.85 |
| Longest consecutive losses | 21 | 21 |

Profit factor is total positive net position outcomes divided by the absolute sum of negative outcomes. At 1.05 overall, the margin above break-even is small. The account gain is 2.04% of its $10,000 funding, not an annualized return.

**Drawdown limitation:** $902.85 is the largest decline in a cumulative sequence of closed-position P/L. It excludes unrealized losses and is not a verified maximum intraday equity drawdown. Positions from multiple strategies overlap, so actual mark-to-market drawdown can be larger. Older unguarded versions contribute to this history; this does not demonstrate failure of the later 1% guard.

The entire account would show -$77.92 if its three largest positive position outcomes were simply omitted. This is a concentration diagnostic, not a recommendation to remove winners and not a strategy backtest.

## Results before and during Pluto

| Family | Trades | Wins | Losses | Net USD | Profit factor |
|---|---:|---:|---:|---:|---:|
| Double Top standalone | 1 | 0 | 1 | -14.99 | 0.0 |
| Early demo confluence | 2 | 0 | 2 | -95.50 | 0.0 |
| Hierarchical | 5 | 3 | 2 | 1.78 | 1.06 |
| Pluto/catalog | 294 | 112 | 181 | 388.97 | 1.115 |
| Structure confluence | 13 | 5 | 8 | -45.75 | 0.75 |
| Unattributed broker trades | 1 | 1 | 0 | 6.16 | N/A |
| Venus v2 | 5 | 1 | 4 | -36.98 | 0.29 |

Earlier confluence, structure, Venus and standalone Double Top trials collectively reduced the net result. Hierarchical tests were approximately flat. Pluto/catalog is +$388.97 across 294 positions; earlier journaled families total -$191.44.

## Pluto chronology

| Session / version | Trades | Win rate | Net USD | Profit factor |
|---|---:|---:|---:|---:|
| Sep 10 initial catalog | 50 | 58.00% | 541.48 | 2.764 |
| Sep 10?11 repeat | 65 | 21.54% | -401.68 | 0.587 |
| Sep 15 repeat | 25 | 28.00% | -18.32 | 0.939 |
| Sep 16 repeat | 23 | 34.78% | -7.30 | 0.978 |
| Sep 17 Pluto 3 | 44 | 25.00% | -242.41 | 0.628 |
| Sep 18 Pluto 4 | 35 | 48.57% | 303.04 | 1.932 |
| Oct 20 Pluto 4, exits changed mid-session | 20 | 60.00% | -35.29 | 0.769 |
| Oct 20?21 guarded trial | 10 | 40.00% | 7.23 | 1.064 |
| Nov 10?13 guarded, resumed multiple times | 22 | 45.45% | 242.22 | 2.047 |

Four of nine populated Pluto/catalog sessions were positive. The first strong day was followed by a -$401.68 repeat and a -$242.41 Pluto 3 session. Different market conditions, entry rules, exits, position overlap and sizing prevent a causal version-versus-version conclusion.

The original September 10 summary excluded eight positions that were open at its snapshot. This review includes their completed outcomes: all 50 positions net +$541.48, versus the earlier 42-position closed subset of +$536.30. These are different scopes, not competing totals.

## Pluto strategy results across all versions

| Strategy | Trades | Win rate | Net USD | Profit factor | Mean recorded R |
|---|---:|---:|---:|---:|---:|
| rsi_countertrend | 22 | 63.64% | 328.65 | 3.214 | 0.748 |
| bollinger_reversion | 29 | 51.72% | 234.62 | 1.873 | 0.421 |
| fair_value_gap | 26 | 53.85% | 227.59 | 1.951 | 0.480 |
| engulfing_reversal | 24 | 37.50% | 33.55 | 1.121 | 0.098 |
| liquidity_sweep | 35 | 28.57% | -32.00 | 0.934 | -0.063 |
| volatility_breakout | 20 | 30.00% | -39.81 | 0.831 | -0.142 |
| donchian_breakout | 48 | 29.17% | -89.10 | 0.851 | -0.019 |
| sma_crossover | 10 | 20.00% | -96.61 | 0.406 | -0.413 |
| market_structure | 80 | 35.00% | -177.92 | 0.816 | -0.114 |
| double_top (catalog) | 0 | N/A | 0.00 | N/A | N/A |

RSI Countertrend, Bollinger Reversion and FVG are the strongest historical research candidates. Their combined historical profit is +$790.86. The remaining catalog strategies sum to -$401.89. Selecting that subset after seeing its results is hindsight; it must now face untouched forward data.

Donchian is the clearest warning against judging a strategy by its latest win: it earned +$133.04 in November but is -$89.10 over all 48 catalog positions. Market Structure has the largest observed aggregate loss, -$177.92 over 80 positions. SMA lost $96.61 on only ten trades. These are observed weaknesses, not statistical proof that each strategy has no edge.

Definitions changed over time: Market Structure gained fresh-cross rules, Liquidity/Engulfing gained filters, and exits changed. These pooled strategy totals are descriptive. They do not estimate the expectancy of a single frozen current implementation. Dollar totals also reflect different sizes; mean recorded R uses each original journal planned-risk amount and is not a standardized portfolio return.

## Latest guarded session: final November outcome

| Strategy | Trades | Net USD |
|---|---:|---:|
| bollinger_reversion | 7 | 27.29 |
| donchian_breakout | 5 | 133.04 |
| fair_value_gap | 3 | 67.23 |
| liquidity_sweep | 4 | 29.82 |
| market_structure | 1 | -17.96 |
| rsi_countertrend | 2 | 2.80 |

**Final result: +$242.22; 22 trades, 10 wins, 11 losses and one breakeven; profit factor 2.05. All positions are now closed.** Earlier chat updates were interim snapshots with floating profit, so they differ from this final result.

The largest three winners exceeded this session?s net profit: omitting them mechanically leaves -$35.58. One $131.03 Donchian winner accounts for almost all of that strategy?s $133.04 November net. Profit concentration and the small sample make extrapolation unsafe.

## Exit provenance and human intervention

Broker exit reason codes show 22 positions with a desktop CLIENT exit, two with MOBILE exits, 98 with TP, 198 with SL, and one with mixed EXPERT/SL exits. These describe recorded execution channels; they do not prove who initiated every desktop action.

The latest guarded session includes a +$131.03 Donchian CLIENT close, a +$45.31 Bollinger MOBILE close and a $0.00 FVG MOBILE close. These are genuine account outcomes, but their exits cannot be credited entirely to the programmed trailing/target policy. Do not interpret the $131.03 result as proof that the bot autonomously managed that winner to this exit.

## Reviewer assessment

- 158 prospective candidate reviews; all had news UNKNOWN because no calendar feed was connected.
- 15 reviewed filled trades are now closed. Ten would have been filtered by the technical rules: five winners, four losers and one breakeven.
- Those ten actual outcomes sum to +$125.66. Omitting them would reduce the reviewed subset from +$270.18 to +$144.52: a negative $125.66 omission effect.
- Keep the reviewer observation-only. Its current conflict/H1/reversal rule is not supported as a profitable veto by this sample.
- This is conditional omission attribution, not a portfolio replay: later trade opportunities, risk capacity, sizing and interactions would change after blocking orders. It does not assess the impact of a functioning news filter.

## Timeframes and operational findings

| Timeframe | Trades | Net USD | Profit factor |
|---|---:|---:|---:|
| H1 | 16 | 98.15 | 1.580 |
| M15 | 199 | 153.50 | 1.067 |
| M30 | 79 | 137.32 | 1.147 |

- H1 has only 16 trades. Its higher observed profit factor is insufficient grounds to switch all trading to H1.
- Trading was intermittent: restarts, connection failures, Algo Trading disabled and cutoffs mean these are not continuous daily tests.
- Entry cutoff also stops trailing management. Positions have remained open overnight with their last broker stop; autonomous exit management therefore differs from an always-on bot.
- The 1% loss pause is tied to persisted session starting equity, not each calendar day or the latest equity peak. The November session was repeatedly extended. A separate cashflow-adjusted daily limit is needed if the intended rule is maximum loss per day.
- Exit journal rows currently label adaptive_v1 even when the caller selects adaptive_v2_guarded. This is a provenance-label defect, not by itself evidence the stops were calculated incorrectly; repair it before drawing policy comparisons.
- 157 candidates were rejected because minimum lot size exceeded the risk budget. Do not bypass that control to force trades. Other common rejections were overlapping trend exposure (84) and target below 1R (65). Zero trades can reflect controls or missing setups, not poor profitability.

## Recommended next experiment

1. **Remain on demo; do not raise risk.** Profit factor 1.05 and substantial realized drawdown do not establish a robust unattended edge.
2. **Fix the experiment infrastructure first:** unique immutable configuration/version per trial, distinguish automated from desktop/mobile exits, continue protective management after entry cutoff, true daily-loss accounting, reliable service restart and data/health alerts.
3. **Keep one frozen guarded Pluto baseline.** Run a focused RSI/FVG/Bollinger portfolio in shadow alongside it on identical newly arriving data. Separately report strategy/timeframe and market condition; do not silently replace the baseline with historical winners.
4. **Keep Donchian as a research branch.** Its recent large winner contrasts with its negative all-history result. Test one predeclared entry-context change at a time rather than tightening all trend exits.
5. **Leave the reviewer advisory.** Analyse its false rejections per reason and strategy. Test a revised rule independently, without tuning thresholds to rescue these same 15 outcomes.
6. **Connect a timestamped news calendar before claiming news validation.** Evaluate scheduled-event filters separately; calendar outages must remain UNKNOWN. Unscheduled headlines require a separate verified feed.
7. **Use a predefined forward collection window**, such as the next 20 trading days, with fixed rules and costs included. Twenty days is a planning window, not proof of profitability. Look for positive net R that is not confined to one day or a few trades, acceptable mark-to-market drawdown, and tolerable results under worse execution costs before considering expansion.

No trading rules, toggles, positions or services were changed by this analysis.

## Method and limits

Broker history was grouped by position ID and entry order IDs; each journaled fill is counted once. All current account positions are flat and every logged ticket matched. The $6.16 unlogged BTC outcome is account-level only. The analysis does not cover any other brokerage account, missing off-disk sessions, or live-money results.

Calendar labels use session/journal timestamps. Broker-server timestamps may differ from UTC, so this report avoids presenting broker deal timestamps as exact Indianapolis event times. Realized drawdown orders broker exits but is not tick-equity drawdown. No Sharpe ratio, calibrated confidence percentage, or guaranteed success rate is inferred from these mixed, overlapping trials.

Relevant background: [Bailey et al., Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) explains the danger of choosing historical winners after trying many alternatives. [CME risk-plan guidance](https://www.cmegroup.com/education/courses/building-a-trade-plan/risk-management-and-your-trade-plan) distinguishes per-trade and maximum daily loss planning.
