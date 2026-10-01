# Interpretation standard

## Descriptive metrics

- Win rate without payoff ratio is incomplete.
- Profit factor without trade count and drawdown is incomplete.
- Expectancy should be shown in account currency and R.
- Drawdown is path-dependent; sort by actual close time and flag overlapping/correlated exposure separately when data permits.
- Segment results must include sample size. Do not rank tiny segments as established edges.

## Evidence cautions

- Fewer than 30 trades: exploratory only.
- 30–99 trades: descriptive, high uncertainty.
- 100+ trades: more stable description, still not future proof.

These are reporting bands, not statistical guarantees. Dependence between trades reduces effective sample size.

## Process findings

Useful process questions include:

- Is realized risk consistently above the intended percentage?
- Do losses cluster by session, setup, symbol, or time period?
- Does performance deteriorate after a losing streak?
- Are fees/swaps turning gross-positive behavior net-negative?
- Did strategy rules, sizing, broker, spread, or market regime change during the sample?

Do not convert these observations into automated trading instructions without a separately validated strategy, risk policy, and execution system.
