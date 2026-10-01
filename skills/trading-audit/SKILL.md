---
name: trading-audit
description: Audit a local Forex or trading journal for data quality, net expectancy, R-multiples, payoff, profit factor, drawdown, risk concentration, streaks, and segment behavior without generating trade signals or profitability guarantees. Use for reviewing completed trades, comparing setups, or diagnosing risk discipline. Do not use for personalized buy/sell instructions, automated execution, broker credentials, or claims that backtests guarantee future returns.
---

# Trading Audit

Turn a completed-trade journal into a descriptive risk and process report. Keep raw trading data local.

## Safety boundary

- Do not request broker passwords, API keys, account numbers, identity documents, or full account exports containing unnecessary personal data.
- Do not place trades, connect to a broker, recommend leverage, or issue buy/sell signals.
- Separate backtest, forward-test, paper, and live trades. Never merge them into one profitability claim.
- Account for fees and swaps where available. State missing costs.
- Small samples, selection bias, strategy changes, correlated positions, survivorship bias, and regime dependence limit inference.
- Past expectancy is descriptive and does not establish future profitability.

## Workflow

1. Read [references/journal-schema.md](references/journal-schema.md). Ask for a redacted local CSV containing only the required analytical fields.
2. Run the audit locally:

   ```powershell
   python scripts/trading_audit.py --input <trades.csv> --report <audit.json>
   ```

3. Stop if duplicate trade IDs, invalid timestamps, non-positive risk, or impossible equity values make the calculations unreliable.
4. Read [references/interpretation.md](references/interpretation.md). Discuss results by evidence strength: whole sample first, then segments with their sample sizes.
5. Distinguish process findings from market-edge claims. A setup with a high historical mean but few trades is a hypothesis, not a validated edge.

## Required output

Report journal type, date range, trade count, missing costs, win rate, average win/loss, payoff ratio, profit factor, net expectancy, expectancy in R, maximum drawdown, maximum risk percentage, longest win/loss streak, and segment statistics. State limitations and the minimum next evidence needed.
