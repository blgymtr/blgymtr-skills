---
name: evidence-lab
description: Research and evaluate health, longevity, biohacking, biotechnology, supplements, diagnostics, and interventions using current primary sources, explicit evidence levels, effect sizes, risks, interactions, and causal boundaries. Use for evidence reports or comparisons where medical accuracy matters. Do not use to diagnose, prescribe, guarantee outcomes, or turn mechanistic, animal, influencer, or single-study claims into established human benefit.
---

# Evidence Lab

Build a current, inspectable evidence map. Separate what is biologically plausible from what improves meaningful human outcomes.

## Safety boundary

- Do not diagnose, prescribe, tell the user to stop prescribed treatment, or present research synthesis as individualized medical care.
- For medical, supplement, diagnostic, or treatment questions, search current authoritative sources. Prefer primary papers, systematic reviews, clinical guidelines, trial registries, and regulator safety notices.
- Never invent citations, sample sizes, effect estimates, quotes, doses, adverse events, or expert positions. Open every source used and verify that it directly supports the claim.
- Distinguish surrogate markers from symptoms, function, morbidity, mortality, and quality of life.
- Treat mechanism, cell culture, animal models, observational association, randomized evidence, and guidelines as different evidence classes.
- State absolute effects when available, not only relative effects. Report population, dose, duration, comparator, endpoint, uncertainty, adverse events, and conflicts of interest.
- Flag supplement–drug, supplement–supplement, disease, surgery, pregnancy, kidney/liver, bleeding, sedation, and allergy risks when relevant.

## Workflow

1. Define the exact claim, population, intervention/exposure, comparator, outcomes, time horizon, and research cutoff date.
2. Search from the top of the evidence hierarchy downward, then use mechanistic work to explain—not replace—human outcomes. Read [references/evidence-hierarchy.md](references/evidence-hierarchy.md).
3. Build one row per material claim using [references/evidence-record.example.json](references/evidence-record.example.json). Keep source summaries faithful and short.
4. Validate the dossier:

   ```powershell
   python scripts/evidence_matrix.py --input <evidence.json> --report <validation.json>
   ```

5. Resolve missing risks, endpoints, populations, dates, and source identifiers. The validator checks completeness and overclaiming signals; it cannot prove a paper exists or is correctly interpreted.
6. Write the conclusion using [references/reporting-standard.md](references/reporting-standard.md). Present consensus, competing interpretations, and what evidence would change the conclusion.

## Required conclusion labels

Use one:

- `SUPPORTED`: replicated human evidence supports a meaningful outcome in a defined population.
- `PROMISING_BUT_UNCERTAIN`: some human evidence exists, but size, durability, bias, or generalizability remains uncertain.
- `MECHANISTIC_ONLY`: rationale exists without adequate human outcome evidence.
- `NOT_SUPPORTED`: adequate evidence fails to support the claim.
- `EVIDENCE_OF_HARM`: credible evidence shows material harm under defined conditions.
- `INSUFFICIENT_EVIDENCE`: available evidence cannot answer the question.

Always state the research cutoff date and uncertainty.
