# Gandhidham MTF source review and activation boundaries

Source: user supplied `MTF 240425_261203_152440 (1).pdf`, 84 pages, SHA-256 `a3c8b443a9fbb6f48221ea06bf5349d64b2c0407173356bfbbdaa5aaf027c050`. Tender RO GJ-26.0037.0/13/2025-Cont-RO GJ, dated 24 April 2025. PDF page numbers below are the printed page numbers. This is a tender schedule. The executed award, accepted percentage, route approvals, amendments and signed work directions were not supplied. Do not use tender base rates as payable effective rates until those documents are configured and approved.

The companion [MTF compliance matrix](MTF_2025_COMPLIANCE_MATRIX.csv) records every numbered Price Bid item (1–31), its important variants, the source page, rate state, evidence, included work, known exclusions, existing software mapping and test status. A blank printed rate is recorded as **authorized configuration required**. Rows that cite a base SOR are source verified but remain inactive for contract billing. The matrix is a traceability starting point, not a certificate of contractual acceptance or of implemented ERP coverage.

## Source sections reviewed

| Pages | Source material | Controls relevant to the application |
|---|---|---|
| 1–3 | Tender notice | Tender identity, tender conditions and eligibility. |
| 4–17 | Technical bid, general information and instructions | Place of operation, mechanization obligations, security and tender process. |
| 18–32 | Annexure I, clauses I–XIX(A) | Contract definition, labour obligations, security, liabilities, payment, volume, set-off and included activities. |
| 33–36 | Clause XIX Part I | Receipt, dispatch, transport, stacking and weighment service definitions. |
| 37–40 | Clause XIX Part II | Physical verification, standardization, cleaning, rebaging, wagon extras and other service definitions. |
| 40–45 | Contractor responsibilities | Truck, stock, loss and operating duties. |
| 46–61 | Tender undertakings and Appendices I–VI | Bidder declarations, labour records and bank guarantee forms. |
| 62–80 | Part B Price Bid | Service items 1–31 and base SOR cells. |
| 81–82 | Price Bid notes | Percentage interpretation, tax inclusion, loaded distance, rounding, weighment and included charges. |
| 83–84 | Appendices VII–VIII | Tenderer and EPF affidavit forms. |

## Rules that affect financial design

1. Page 81 note 1 treats an accepted GeM quotation of 100% as at SOR, 60% as 40% below, and 120% as 20% above. A **single accepted percentage must be obtained from the award** before effective rates can be calculated. Existing per-rate adjustments in the app do not establish the awarded percentage.
2. Page 67 Item 7 lists ₹46.90 per MT for the first 5 km, then ₹5.78 per loaded MT per km from 5–10 km, ₹3.05 from 10–20 km and ₹0.57 from 20–40 km. Page 81 notes 4–6 limit payment to loaded travel and require the specified distance certificate and rounding (minimum 1 km below 1 km; nearest 0.50 km above it). The existing generic `PER_MT_KM` calculation is a flat rate and **must not be used for Item 7** without a verified progressive slab implementation.
3. Page 81 note 2 says transport rates are inclusive of taxes including GST. The app has a configurable GST addition in bill totals. The final invoice tax treatment requires a reviewed award and tax determination; do not automatically add GST to an Item 7 transport charge.
4. Page 32 B–D and pages 33–35 include incidental platform or kacha stacking and carriage in the principal service. Page 82 note 1 prohibits charges beyond the schedule for auxiliary or incidental work. Page 35 permits separate Item 8 weighment only for actual bags weighed and excludes it where weighment is already included in physical verification, standardization or cleaning.
5. Page 32 F limits Items 17 and 18 extras to the stated open and box wagon door conditions. Page 35 and page 82 note 10 permit Item 6 in addition to Item 3, 4 or 5 only for the applicable same-premises godowns and accepted truck use. The tender's location list on page 31 contains blanks for those godowns, so location eligibility needs authorized documentation.
6. Page 82 note 2 extends the 40 kg handling band to bags up to 42 kg and the 50 kg band to bags up to 52 kg. Actual bag weight must be recorded; the commodity default cannot prove a bag's rate band.
7. Page 30 clause XVI requires digitally signed bills with supporting documents through the FCI bill tracking system and EPF challan proof. Page 29 clause XIV(c–e) requires negotiated remuneration for work outside the schedule and a written representation within 15 days for a disputed classification. Internal workslip approval is not FCI certification.
8. Page 21 clause VI ties wage, EPF and record compliance to payment risk. The tender does not give a fixed current minimum wage, EPF or ESI rate. Those need dated, authorized statutory configuration.
9. Page 76 Item 19(A)(ii)(d) says “Beyond 26 high” in its heading but “bags stacked above 20 high” in its parenthesis. This source inconsistency needs an authorized interpretation before that band is configured.

## Verified arithmetic examples, not activated contract charges

- Part I Item 1(b), 50 kg band (page 63): 1,000 bags × ₹282 / 100 × illustrative 120% = ₹3,384. The 120% is the brief's test assumption, not a verified award.
- Part I Item 7 (page 67): 20 MT over 15 km at the printed base slabs = 20 × (₹46.90 + 5 × ₹5.78 + 5 × ₹3.05) = ₹1,821. At illustrative 120%, the result is ₹2,185.20 before any other treatment. The route, loaded distance, weight and accepted percentage still require evidence.

## Current software boundary

The application has generic contract rates, rate revisions, handling transactions, workslips, bills and duplicate-link guards. A standalone Item 7 calculator now handles supplied approved rates, progressive bands and the page 81 distance rule, with unit tests. **Workslip generation does not call it yet**: the database has no versioned four-slab Item 7 configuration or certified distance workflow. The generic `PER_MT_KM` workslip path remains unsuitable for Item 7. The app also lacks a complete source-cited rate catalog, proof of award-specific rate activation and a verified production backup/restore. The matrix therefore marks each item as requiring mapping and integration tests; no blank tender cells or statutory percentages should be populated from assumptions.
