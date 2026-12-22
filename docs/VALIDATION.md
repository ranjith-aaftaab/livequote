# Validation protocol (Phase A and B)

Research question: can a human-in-the-loop AI quoting workflow break ShopfitCo's quoting and change-control bottleneck? This protocol produces the [P] values on the Impact page. Until it has been run, every time-saving figure stays [A].

## 1. Timing study (at least 10 enquiries)

| Step | What | Who |
|---|---|---|
| 1 | Pick 10 enquiries from `data/seed/enquiries.json` or real ShopfitCo enquiries (mix: 4 small standard, 4 medium, 2 with custom items). | Team |
| 2 | Expert reference quote for each, built by the founder or an experienced estimator. This is the ground truth. | Founder |
| 3 | Manual arm: a team member quotes with a spreadsheet and the old process. Stopwatch from reading the enquiry to a sendable total. | Member A |
| 4 | LiveQuote arm: a different member quotes the same enquiry in the app, including resolving yellow items. Stopwatch the same span. | Member B |
| 5 | Swap A and B for half the enquiries to control for skill and learning effects. | Team |
| 6 | Log each pair in the app: Impact page, Benchmark card (`POST /benchmark`). | Team |

Record per enquiry: minutes manual, minutes LiveQuote, deviation of each net total from the reference (percent), number of human corrections in the editor (taken from the audit log), number of yellow items.

## 2. Analysis

- Time saved per quote = median of paired differences; report the range, not only the mean.
- Founder hours saved per week = time saved per quote x quotes per week (Impact input). The app computes this only from logged benchmark rows.
- Accuracy: mean absolute percentage deviation from the reference, per arm.
- Stop rule: if LiveQuote's deviation is worse than the manual arm on more than 3 of 10 enquiries, recalibrate templates (CALIBRATION.md) before claiming savings.

## 3. Founder interview (30 minutes, validates rules and thresholds)

1. How many hours did your last three quotes take, from enquiry to sending?
2. Which costs do you most often forget to price (setup, waste, finishing, transport)?
3. On your last three projects, which client changes were not billed, and roughly what were they worth?
4. Is 35,000 EUR the right minimum? Which small clients came back with larger jobs?
5. Would a customer accept a separate "Workshop setup" line? Would you show it or fold it into unit prices?
6. At what share of revisions do you stop and renegotiate? Is 10 percent realistic?
7. What deposit do you ask for today?
8. Which waste percentages do you see per material class?
9. Which items would you never let a system price without looking (glass, curved work, electrics)?
10. Does a 15 to 20 point margin leak match your accounts? Which months show it?

Write answers to `data/intake/` and record changed thresholds in `docs/DECISIONS.md`.
