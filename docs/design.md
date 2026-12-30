# Strategy Design Doc

**Status:** Final, Milestone 2 (December 30, 2026). Every decision below was
fixed *before* any data was examined or any model was trained. Changes after
this point are logged in the change log at the end, with a reason.

## Design at a glance

| Area | Decision |
|---|---|
| Question | Does ML ranking beat 12-1 momentum and SPY, net of costs, out of sample? |
| Success test | Net Sharpe difference vs baseline, block-bootstrap 95% interval; a null result is valid |
| Universe | Point-in-time S&P 500 members, from free `fja05680/sp500` history (pinned) |
| Data | Alpaca full-market daily bars from 2016; price and volume only |
| Target | Cross-sectional percentile rank of next week's return |
| Features | 12, in six families, rank-normalized weekly |
| Model | LightGBM (primary), ridge (secondary); quarterly retrain, expanding window |
| Leakage control | Purge unrealized labels, one-week gap, truncation test, label assertion |
| Periods | Develop 2019 to 2024; hold-out 2025 to 2026, run once |
| Timing | Signal on Friday close, execute at Monday close (market-on-close) |
| Portfolio | Top 10%, equal weight; grace-buffer variant reported |
| Costs | 10 bps each way; 0 to 30 bps grid; break-even cost |
| Benchmarks | SPY and an equal-weighted eligible universe |
| Live trading | $1M paper account, whole shares, weekly reconciliation on price returns |

---

## 1. Research question and success criteria

**Question.** Does a cross-sectional ML model that ranks S&P 500 stocks,
holding the top decile long-only with weekly rebalancing, deliver better
risk-adjusted returns than a 12-1 momentum baseline and SPY, net of
transaction costs, in walk-forward out-of-sample testing?

**Primary metric.** Out-of-sample net Sharpe ratio of the ML strategy minus
that of the momentum baseline, reported with a bootstrap confidence interval
(method in Section 10).

**Secondary comparisons.** Both strategies vs SPY and vs an equal-weighted
portfolio of the eligible universe (Section 8).

**What counts as a result.** A difference whose confidence interval includes
zero is reported as "no evidence that ML beats the baseline." That is a valid
outcome, not a failure to be tuned away.

**Final hold-out.** The most recent stretch of data is held out from all
development and tuning and is evaluated exactly once, after the design and
all hyperparameters are frozen. Dates are set in Section 6.

## 2. Universe and survivorship bias

**Universe.** Stocks that were S&P 500 members *on each rebalance date*, not
today's members.

**Membership source.** The `fja05680/sp500` historical components (MIT
license), pinned to commit `6dbde3d` so the dataset rebuilds identically. It
records 503 to 507 members per date since 2016 and each ticker as it traded
on that date. Chosen over the `index-constitution` package, which had
cleaner company identities but missing members and dating errors, and over
licensed data (CRSP) so the full pipeline is public and anyone can rerun it.

**Ticker lookup.** A ticker can pass from one company to another, so it does
not identify a stock on its own. Each membership period (one unbroken
stretch of one ticker in the index) is fetched from Alpaca as of a date
inside that period, which returns the company that held the ticker then.
Tested on nine tickers: IR, Q, SNDK, DOC, COR and P resolve correctly this
way, and renames such as FB to META keep their full history.

**Exceptions.** A committed reference file (`ticker_reviews.csv`) lists every
reviewed ticker with its reason. Two kinds need action:
- *Split:* IR is one period in the source but two companies, divided at
  2020-03-02.
- *Cut:* FOX, FOXA, DOW, DD, UA and UAA return one series covering two
  securities, so prices are not allowed to cross the listed date. A position
  held at a cut exits at the last price before it.

DowDuPont (DWDP) is treated as a continuation of Dow Chemical, as Alpaca
does; a cut there would exclude it for its first year.

**Stock identity.** Periods whose raw closing prices match on every shared day
are the same stock and share one `security_id`, named after the ticker and
start date of the earliest period. Features, holdings and turnover use this
ID, so a rename is not counted as a trade. At a cut the ID changes, which can
add one extra sell and buy.

**Build checks.** The build stops if any of these fail:
- Every ticker that may have changed hands is in the reference file. These
  are tickers the second source dates much later, and tickers that left the
  index and came back.
- Each week has 495 to 510 members, with no ticker listed twice.
- The source's two files give the same members on every signal date.
- Old and new tickers show the same price just before a rename, and no two
  stocks in one week share a price series (added with the price step).

**Residual survivorship bias.** Correct membership does not help if price
data is missing for stocks that later left the index. Tests show Alpaca
keeps delisted histories (Twitter to its last trading day in October 2022,
Silicon Valley Bank to March 9, 2023). Milestone 3 measures price coverage
across the full universe and reports the share of member-weeks with usable
prices.

**Delisting during a holding period.** Acquisitions and buyouts exit at the
last available price. Failures (bankruptcy, seizure, collapse), identified
from a deletion log that records why each company left, exit at -100%. The
number of each kind of event is counted and reported.

## 3. Data

**Source.** Alpaca Market Data API, free plan: full-market (SIP) daily bars
from 2016 onward. The free plan's 15-minute delay on recent data does not
affect a weekly strategy built on daily bars.

**Adjustments.** Return-based features and research results use prices
adjusted for splits and dividends (total returns). Liquidity features use
raw prices and volume (Section 7). Live comparisons use split-only adjusted
prices (below).

**Data-handling notes, from the access test.** A request's end date is
exclusive, so the last day must be included explicitly. Daily bar
timestamps are midnight New York time stored in UTC, so dates are converted
to New York time before the trading day is extracted.

**Price and volume only.** Free fundamentals as they were known at each date
are not available, and current fundamentals include later restatements,
which would leak future information. Excluding fundamentals is a deliberate
choice to avoid look-ahead bias.

**One source for backtest and live.** Using Alpaca for both removes
mismatches between historical and live prices.

**Data access, verified.** A test request returned full-market daily bars
for January 2016 on this account, so the feed and history this design
relies on are available.

**Dividends in live trading.** Alpaca's paper account does not simulate
dividends: prices drop on ex-dividend dates but no cash is credited.
Research results use total returns (`all`-adjusted prices). Live results
are compared on price returns: against SPY's price return, and against the
backtest engine run on the same weeks with split-only adjusted prices. The
pipeline therefore also fetches split-only adjusted prices. With dividends
excluded on both sides, any remaining gap between live and model comes from
execution: fill prices, whole-share rounding and timing.

**Implication.** About 10 years of data. After the feature lookback and the
minimum training window, out-of-sample testing starts around 2019. The
sample covers COVID, the 2022 bear market and the 2023 to 2024 mega-cap
rally, but statistical power is limited, which is why Section 1 treats a
non-significant result as a valid outcome.

## 4. Prediction target

**Target.** Each stock's cross-sectional percentile rank (0 to 1) of its
forward one-week return, measured from one rebalance's execution price to
the next (execution timing in Section 7).

**Why a rank.** The strategy only uses the *order* of stocks, so the target
is order too. Ranks remove the common market move, are robust to
earnings-day outliers, and keep the same scale in calm and volatile years.
The cost is that magnitude is discarded.

**Why one week.** It matches the rebalance frequency, and consecutive weekly
labels do not overlap, which keeps leakage control simple (Section 6).

**Model quality metric.** Weekly rank IC: the Spearman correlation between
predicted and realized ranks.

## 5. Features

Twelve features, price and volume only, each with an economic rationale.
All are computed from data available at signal time.

| Family | Features | Rationale |
|---|---|---|
| Momentum | 12-1 month, 6-month, 3-month return | Medium-term winners persist |
| Short-term reversal | 1-week, 1-month return | Recent winners partially revert |
| Risk | 20-day and 60-day volatility, 252-day beta to SPY | Low-volatility anomaly, risk exposure |
| Lottery | Max single-day return, past month | Lottery-like stocks underperform |
| Price level | Distance from 52-week high | Anchoring near highs |
| Liquidity | Log 20-day average dollar volume, Amihud illiquidity, 20-day vs 120-day volume trend | Liquidity premium; dollar volume proxies for size |

**Normalization.** Every feature is rank-transformed across stocks each week
to [0, 1].

**Minimum history.** A stock needs 252 trading days of prices to enter the
sample that week. This slightly underweights recent IPOs; disclosed in
Section 11.

**Excluded on purpose.** Market cap (Alpaca provides no shares outstanding)
and sector labels (free sources give today's classification, and GICS was
reshuffled in 2018, so historical use would leak). Both are listed as
limitations.

**The baseline is an input.** 12-1 momentum is one of the model's features,
so the test is whether ML adds anything beyond momentum.

**Frozen list.** Adding or removing a feature after results are seen
requires a change-log entry with a reason.

## 6. Model and validation

**Models.** LightGBM is the primary model. Ridge regression is a
pre-committed secondary model. Naming the primary model in advance avoids
reporting whichever looks better. If ridge matches LightGBM, nonlinearity
adds nothing, which is itself a finding.

**Training scheme.** One pooled panel (each row is one stock in one week),
an expanding training window, and retraining every 13 weeks. Expanding,
because about 10 years of data is too scarce to discard.

**Purging.** A training sample is used only if its label is fully realized
before the training time. With the signal at week T's decision time and
execution afterward, week T-1's label is not yet known, so the most recent
usable sample is week T-2.

**Safety gap.** One additional week is dropped between training and test
data. Embargo matters mainly in k-fold, where training data can follow test
data; in walk-forward it is a buffer against off-by-one errors in date
handling.

**Tuning.** A small fixed grid (about 12 LightGBM configurations and a few
ridge penalties). The last 52 weeks of each training window, purged in the
same way, serve as validation. Selection criterion: mean weekly rank IC. The
exact grid lives in the code config from Milestone 4.

**Periods.** Data from January 2016 is verified available (Section 3).

| Period | Dates | Purpose |
|---|---|---|
| Feature warm-up | 2016 | 252-day lookback |
| Initial training | 2017 to 2018 | About 104 weeks |
| Development (out-of-sample) | 2019 to 2024 | All comparison and debugging |
| Final hold-out | 2025 to 2026 | Evaluated once |

**Hold-out rule.** The *procedure* is frozen before the hold-out is run
(features, grid, retrain schedule, portfolio rules), not the weights. The
model keeps retraining quarterly through the hold-out, as it would live.

**Reproducibility.** Fixed random seeds.

## 7. Rebalance timing and look-ahead bias

**Core rule.** Every input used at decision time must have been knowable at
decision time, and the trade price must come after the decision.

**Timing.**

| Step | When |
|---|---|
| Data cutoff | Friday close |
| Signal computed, orders submitted | Monday morning (scheduled job) |
| Execution | Monday close, market-on-close (`cls`) orders |
| Target return | This Monday's close to next Monday's close |

Executing at the signal's own Friday close would be look-ahead. Monday close
is chosen over Monday open because the closing auction has the deepest
liquidity and close prices are the most reliable field in daily bars. The
cost is one trading day of signal decay. This timing matches the purging
rule in Section 6.

**Robustness checks** (reported in Section 10):
- Execution at Monday open instead of Monday close. A conclusion that flips
  with execution timing marks a fragile edge.
- Signal decay: rank IC of the Friday signal against returns starting at
  Friday close, Monday close and Tuesday close. Significant decay would
  justify a fresher intraday signal as a future extension.

**Holidays.** The signal uses the last trading day of the week; execution
is the first trading day after it. The calendar comes from Alpaca, not a
hand-made list.

**Price adjustments.**

| Used for | Adjustment |
|---|---|
| Returns, momentum, volatility, beta, 52-week high, max daily return | `all` (splits and dividends): only ratios are used |
| Dollar volume, Amihud illiquidity | `raw` price and `raw` volume: depend on price level |

Adjusted prices are rewritten backward after each split or dividend, so they
are safe for ratios but leak into anything that depends on the price level.

**Universe timing.** Membership as of the Friday signal date.

**Leakage tests.**
- *Truncation test (Milestone 3):* rebuild features with all data after a
  cutoff date deleted; features on or before the cutoff must match the full
  build exactly. Run for several cutoffs. It does not catch adjustment
  leakage, which the rule above handles.
- *Label assertion (Milestone 4):* at every retrain, assert that every
  training label ends before the training date.

**Live data vintage.** The backtest uses final, corrected bars; live trading
uses bars as they stood when the job ran. Running the job Monday morning
gives Friday's corrections time to land. Each live signal saves a snapshot
of its input data so the effect of later corrections can be measured.

## 8. Portfolio construction and sizing

**Primary portfolio.** Exactly the top 10% of eligible stocks by model
score (about 48 names), rebuilt every week. Holdings always match the
model's current best picks, with no extra parameters, so the headline result
tests what the model was trained to predict.

**Reported variant: grace buffer.** Hold the top 10%. A holding that slips
into the next 5% (ranks 49 to 72 with about 480 eligible stocks) gets one
week of grace: if it returns to the top 10% at the next check it stays;
otherwise it is sold and the slot goes to the best-ranked stock not held. A
holding that falls outside the top 15% is sold at once. The grace resets when a stock returns to the top 10%. The
check runs in the Monday job on the same Friday-close ranks as the signal.
Purpose: avoid paying a round trip to swap boundary stocks whose rank
differences are within model noise.

**Diagnostics, weekly.** Share of holdings in the current top 10%; number
of grace-period exits.

**Weighting.** Equal weight. SPY is cap-weighted, so equal weighting tilts
toward the smaller stocks in the index. An equal-weighted portfolio of the
whole eligible universe is reported alongside SPY to separate that tilt from
the model's skill.

**Sizing.** Positions are sized on account equity, never buying power, with
a 2% cash buffer for price moves between order sizing (Monday morning) and
fill (Monday close).

**Share granularity.** Alpaca supports fractional shares only on orders
with a time in force of Day, so fractional market-on-close orders are not
possible. Live trading therefore uses whole shares with market-on-close
orders, in a new $1M paper account (about $20,000 per position) created
before Milestone 5. The backtest keeps exact fractional weights as the clean
research result. A weekly rounding diagnostic reports how far each live
position ended up from its target weight.

**Broker-level guards.** The paper account's margin multiplier is set to
1x, so buying power equals cash and leverage is impossible. Shorting is
disabled, so a bug that sells more shares than held is rejected rather than
opening a short. Both back up the sizing rule in code.

**Rebalancing.** Full weekly rebalance to equal weights; no drift bands.

## 9. Transaction cost assumptions

**Model.** A fixed cost in basis points of traded value, applied to every
buy and sell, identically for every strategy and benchmark that trades.
Commissions are $0; the cost stands for spread, slippage and small
regulatory fees.

**Base case.** 10 bps per trade, each way: conservative for large-cap
stocks trading in the closing auction.

**Sensitivity.** Results reported at 0, 5, 10, 20 and 30 bps.

**Break-even cost.** The cost per trade at which ML's advantage over the
baseline disappears, reported as a single number.

**Not modeled.** Market impact, negligible at this account size but not at
institutional scale (Section 11).

## 10. Evaluation and reporting

**Metrics.** Reported for every strategy and benchmark, whatever the
results show.

| Category | Metrics |
|---|---|
| Returns and risk | Annual return, volatility, Sharpe (net and gross of costs), max drawdown, beta to SPY |
| Relative to benchmarks | Excess return and information ratio vs SPY and vs the equal-weighted universe |
| Trading | Annual turnover, total costs paid |
| Signal quality | Mean weekly rank IC, its t-statistic, IC by year |

**Confidence interval.** Block bootstrap of the weekly return difference
(ML minus baseline): 4-week average block length, 10,000 resamples, fixed
seed, 95% interval. A standard bootstrap would treat weeks as independent
and understate uncertainty, because volatility clusters.

**Deflated Sharpe.** Reported for context, with a count of every
configuration tried (tuning grid and variants). Not the pass/fail bar
(Section 1).

**By period.** Results are reported by calendar year as well as in total.

**Reporting rules.**
- Every pre-committed result is reported: the primary result, the grace
  buffer variant, Monday-open execution, signal decay, the cost grid and the
  break-even cost.
- The hold-out has its own section, is run once, and the date it was run is
  recorded.
- Live trading is reported separately: the weekly reconciliation against the
  model on price returns (Section 3), the rounding diagnostic (Section 8),
  and an explicit statement that a few weeks of live returns are not
  evidence of an edge.

## 11. Known limitations

| # | Limitation | Section |
|---|---|---|
| 1 | Free membership data is not verified against a licensed source | 2 |
| 2 | Some removed or delisted stocks may lack prices; coverage is measured | 2 |
| 3 | Delisted acquisitions exit at the last price, failures at -100%; neither is the exact delisting return | 2 |
| 4 | About 10 years of data, US large caps only: limited statistical power | 3 |
| 5 | Price and volume only; no fundamentals | 3 |
| 6 | No size or sector controls; dollar volume stands in for size | 5 |
| 7 | Recent IPOs are underweighted by the 252-day history rule | 5 |
| 8 | Fixed cost per trade: no spread variation, no market impact | 9 |
| 9 | Paper fills are simulated, especially in the closing auction; live trading uses whole shares (rounding measured) | 7, 8 |
| 10 | The backtest uses final corrected data; live trading uses data as of the run | 7 |
| 11 | The paper account does not simulate dividends; live results are compared on price returns, research results use total returns | 3 |
| 12 | The live record will be a few weeks long: it shows the system works, not that the strategy has an edge | 10 |
| 13 | Design and grid choices involve researcher judgment, so some hidden multiple testing remains | 6, 10 |

---

## Possible extensions

**CRSP validation layer.** If the data license permits, an optional script
could compare the free membership data and price coverage against CRSP and
publish only aggregate statistics.

**Fresher signal.** If the signal decay test (Section 7) shows meaningful
decay, a Monday-intraday signal computed before the closing-order cutoff.

**Cost-aware trading rule.** Replace the fixed grace buffer with a rule
that swaps a holding only when the expected gain exceeds the round-trip
cost. Any rule derived from observed behavior (for example, stocks that
often bounce around the cutoff) is a new parameter and must be tested on
data it was not built from.

## Change log

| Date | Section | Change | Reason |
|---|---|---|---|
| 2026-12-30 | 2 | Failed companies exit at -100% instead of the last available price | The symbol-history test showed Silicon Valley Bank's last price (about $106) before a near-total loss; the last-price rule would overstate returns |
| 2026-12-30 | 2 | Membership source fixed as `fja05680/sp500` at commit `6dbde3d` | The doc left the source open for Milestone 3; chosen after comparing two free sources against known index history |
| 2026-12-30 | 2 | Reused tickers cut at a listed break date, with a cross-check test | The symbol-history test showed Alpaca stitches a reused ticker (FOXA) into one series across two companies |
| 2026-12-30 | 2 | Tickers looked up as of their membership date; cuts kept only for six tickers (replaces the previous entry's rule) | A price comparison showed the lookup separates most companies correctly, and that cutting IR would have deleted almost three years of valid Gardner Denver prices |
| 2026-12-30 | 2 | Stocks tracked by a `security_id` built from matching price series | Without it, a rename such as FB to META would count as a sell and a buy, with costs |
| 2026-12-30 | 2 | Cross-check also flags tickers that left the index and came back | The first version missed DD, which passed from old DuPont to the former DowDuPont |
