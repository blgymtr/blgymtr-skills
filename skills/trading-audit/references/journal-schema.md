# Journal schema

Provide a UTF-8 CSV with one closed trade per row.

## Required columns

| Column | Meaning |
| --- | --- |
| `trade_id` | Unique stable identifier |
| `closed_at` | ISO 8601 timestamp with timezone |
| `symbol` | Instrument, for example `EURUSD` |
| `side` | `long` or `short` |
| `pnl` | Gross realized P&L in one consistent account currency |
| `fees` | Commission, swap, and other realized costs; use `0` only when confirmed |
| `risk_amount` | Currency amount genuinely at risk when the trade opened |
| `equity_before` | Account equity immediately before the trade |
| `journal_type` | `backtest`, `forward`, `paper`, or `live` |

## Optional columns

- `setup`
- `session`
- `opened_at`
- `notes` — keep free text out unless needed; it may contain personal data.

Do not include broker credentials, account numbers, email, address, identity documents, payment details, or API tokens.

## Semantics

`net_pnl = pnl - fees`

`R = net_pnl / risk_amount`

Use the initial planned monetary risk, not margin used or position notional. If risk changes after entry, record that separately in a future schema rather than silently redefining R.
