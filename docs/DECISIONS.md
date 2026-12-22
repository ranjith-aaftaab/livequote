# Decisions

Format: decision, alternatives, reason.

1. **Original repository not readable.** The build sandbox blocks GitHub (HTTP 403). UI_INVENTORY.md is derived from section 8 of the brief. Alternatives: guess the code. Reason: section 8 is the stated fallback. A teammate must diff it against InnoHack.
2. **Money.** `Decimal`, round half up. Quantities to 0.001, unit costs to 0.0001, unit prices and line totals to cents; line total = qty x unit price rounded once. Alternatives: integer cents, floats. Reason: every line can be checked with a calculator.
3. **Surcharges.** One markup `(1 + overhead 15 %) x (1 + risk and profit 15 %) = 1.3225` on direct cost, giving 24.4 % gross margin, close to the case's 25 %. Alternatives: visible surcharge lines. Reason: customers see unit prices; margin stays computable.
4. **Unit cost** = pack price / pack size; sheets priced per m2.
5. **Waste** by material class from settings; piece quantities rounded up after waste.
6. **Template rules** are arithmetic expressions in YAML, evaluated by an AST whitelist in Decimal. Alternatives: Python per template, `eval`. Reason: rules stay readable data; no code execution.
7. **Confidence threshold 0.80.** Below it an item is YELLOW (LOW_CONFIDENCE). Reason: a false green is the critical failure.
8. **mypy --strict gates `backend/app`;** tests are ruff-linted, not type-gated. Reason: fixtures and hypothesis strategies need casts that add noise.
9. **Rough range** = price per m2 of the 5 most similar past jobs (TF-IDF), P20/median/P80, scaled by area. Measured: leave-one-out coverage of P20-P80 was 7 of 15 jobs. Shown only until a precise price exists.
10. **Seed labour** for counters was raised after a 2.8 m desk priced at 1,700 EUR. All formulas are indicative until calibrated.
11. **Extractor.** Without `ANTHROPIC_API_KEY` and `CLAUDE_MODEL`, a deterministic rule extractor (`app/domain/rule_extract.py`) produces the same schemas the LLM would. Alternatives: require an API key for the demo. Reason: the demo must run offline and reproducibly; the LLM path keeps the same guards (redaction, schema, retry, fixtures) and is selected in `app/domain/llm_select.py`.
12. **Revision review** compares cumulative absolute change volume (credits count) against 10 % of baseline, measured from the last acknowledgement. Reason: a credit is also a revision that disturbs the build.
13. **Capacity buffer.** Aggressive duration = 50 % of safe duration; project buffer = 50 % of the removed safety on the chain (Goldratt cut-and-paste). Root-square-error is the alternative setting. Load ceiling for staggered starts 85 %. Reason: simplest documented critical-chain variant; the page labels it a model.
14. **Impact model.** Gross margin, leak and a fixed overhead of 22,500 EUR are separate steps; the overhead is calibrated so the baseline reproduces the deck's 3 % / 15 k EUR. Reason: 25 % gross minus a 17.5 point leak leaves 7.5 %, so a 3 % net needs an explicit overhead.
15. **Monte Carlo**: numpy, seed 42, 10,000 runs, triangular distributions.
16. **History** is append-only through SQLite triggers on versions, overrides, events and price history, so even raw SQL cannot edit it.
