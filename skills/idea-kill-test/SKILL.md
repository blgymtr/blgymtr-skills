---
name: idea-kill-test
description: Stress-test an App Store, Etsy, SaaS, or digital-product idea against current customer evidence, willingness to pay, distribution access, competition, platform rules, data/licensing constraints, build cost, retention, and founder advantage. Use before committing substantial development time or marketing spend. Do not use to invent market size, reviews, demand, revenue, customer quotes, or certainty from search volume alone.
---

# Idea Kill Test

Try to disprove the opportunity cheaply before building it expensively.

## Rules

- Research current platform rules, competitors, pricing, reviews, and distribution conditions. Link every material external claim.
- Never fabricate customer quotes, downloads, rankings, revenue, conversion, market size, search volume, profitability, or expert endorsement.
- Separate observed facts, sourced estimates, user-provided facts, and assumptions.
- An attractive product without reachable distribution is not validated.
- A large market does not prove a specific customer will pay for this product.
- Treat APIs, datasets, trademarks, health claims, financial claims, scraping, copyrighted assets, and store policies as gating constraints.

## Workflow

1. Define one customer, one painful job, one paid outcome, one initial channel, and the smallest falsifiable offer.
2. Gather current evidence using [references/research-standard.md](references/research-standard.md).
3. Create a scorecard from [references/scorecard.example.json](references/scorecard.example.json). Scores require evidence references; unsupported confidence is a warning.
4. Validate and calculate:

   ```powershell
   python scripts/opportunity_score.py --input <scorecard.json> --report <decision.json>
   ```

5. Report one decision: `KILL`, `TEST_CHEAPLY`, `BUILD_NARROW_MVP`, or `EVIDENCE_BLOCKED`. Include the cheapest next experiment and a precommitted stopping rule.

The script checks evidence coverage and arithmetic. The agent must verify sources, assess qualitative evidence, and make the final recommendation.
