# Governing MTF review — Gandhidham, 24 April 2025

## Document and decision

The user supplied **MTF 240425_261203_152440.pdf** and confirmed “Use this
Gandhidham MTF” on 3 December 2026. It is the governing reference for the
requested contract configuration. The original PDF stays outside the public
repository; this review records relevant clauses without copying bank/account
details, signatures or the complete document.

- Tender: `RO GJ-26.0037.0/13/2025-Cont-RO GJ`, dated **24.04.2025**.
- Centre: **Railway Siding (FSD Gandhidham)**, Gujarat Region.
- Length: **84 PDF pages**; citations below use the matching printed page numbers.
- SHA-256: `a3c8b443a9fbb6f48221ea06bf5349d64b2c0407173356bfbbdaa5aaf027c050`.
- Text was extracted and the item 7 table on page 67 was also checked visually.
- The tender's instructions to bidders/contractors are documentary conditions,
  not instructions authorizing this assistant to submit bids, access portals,
  transfer money, approve payments or deploy software.

**This is a tender/MTF with an unfilled price-bid form, not proof of the award.**
Appendix VII's accepted percentage and party fields are blank (p.83). The
awarded GeM percentage, acceptance/work-order reference and actual effective
dates have been requested and remain pending. No live rates or dates were
inferred, and no production records were changed.

## Verified rules and application implications

| Ref | Document rule and pages | Application treatment / remaining gap |
|---|---|---|
| M01 | General Information 8(f)–(g), p.15; note 1 p.81; Appendix VII p.83: one uniform non-negative GeM percentage of SOR for handling and transport. 100%=at par, 60%=40% below, 120%=20% above. | `SOR_OF_PERCENT` arithmetic passes all three examples. Do not enter GeM 120 as +120% in `SOR_PERCENT`, which would incorrectly produce 220% of SOR. The actual award percentage is still unknown; per-activity rates must not be activated independently for this MTF. |
| M02 | Price bid p.83 is inclusive of all taxes including GST; transport note 2 p.81 explicitly includes GST. Payment clause XVI(e)–(g), p.30 also requires compliant GST invoices/reporting/matching where applicable. | Do not add GST again on top of an inclusive SOR-derived charge. The generic bill calculation currently supports an additive GST input; that is **not** an approved inclusive-tax split for this MTF. Need explicit contract tax treatment, applicable statutory rate and invoice presentation before release. This PDF does not prescribe one universal GST/TDS percentage. |
| M03 | Invitation p.6 mentions September 2025–September 2027 or a later date; clause VIII(i), p.24 specifies two years from the acceptance letter or a later date decided by GM. | Use the actual acceptance/order and amendments. Do not manufacture 1 September dates or use 24 April as commencement. Existing contract dates remain unchanged. |
| M04 | SOR pp.63–80 generally separates bags up to 40 kg, up to 50 kg and above 50 kg. Note 2 p.82 gives up-to-42/up-to-52 kg bags the respective 40/50 kg handling rates. | Need verified, homogeneous bag categories and separate source quantities for mixed lots. Do not classify a mixed lot from its average or assume all bags are 50 kg. Current one-rate-per-activity/date selection cannot by itself represent every weight/height variant. |
| M05 | Item 3(i), pp.63–64 and other stacking schedules pay height-band rates for actual bags in the stated bands: up to 10, over 10–16, over 16–20, over 20. | Keep the actual bag split by height; do not apply the highest stack-height rate to the whole stack. Current transactions lack a structured height-band split; variant selection needs implementation/review before MTF financial acceptance. |
| M06 | Clause XIX(B)–(D), p.32 and items 1/3/5, pp.33–34: incidental platform/kacha stacking and specified carriage are bundled unless separately provided. | Operational activity counts may remain separate, but payable services must follow actual SOR bundles. Existing generic composite flags are not a complete item-by-item MTF mapping. A separate piling/de-piling/stacking entry is not automatically a second payable claim. |
| M07 | Item 6, pp.35/66; note 10 p.82: same-premises godowns exceeding 200 m, approved eligibility; loading/unloading trucks included. It may be paid in addition to items 3/4/5 subject to GM satisfaction. | Published units are **per 10 MT**, with different contract-labour/departmental-labour rates. Added `PER_10_MT` support without converting the published rate silently into per-MT. No labour regime, eligible godown or approval was guessed. |
| M08 | Item 7 p.67: first 5 km ₹46.90/MT; subsequent 5 km ₹5.78/loaded-MT/km; subsequent 10 km ₹3.05/loaded-MT/km; over 20–40 km ₹0.57/loaded-MT/km. Item 7 is for transport not already covered by items 2/6 (p.35). | This is a cumulative slab schedule, **not** one flat MT-km rate and not the last slab rate applied to the whole trip. The app's generic `PER_MT_KM` formula is not a complete item 7 implementation. No extrapolation beyond 40 km is authorized by this table. |
| M09 | Notes 4–6 p.81: loaded journey only; no return/garage mileage; under 1 km payable as 1 km; over 1 km round to nearest 0.50 km, using the authority-fixed/checked distance (item 7). | Need approved route/distance evidence and explicit slab/distance calculation. Do not infer official distance from GPS, odometer, road search or a return trip. Quarter-kilometre ties need a documented rounding convention; the PDF does not spell out a tie-break. |
| M10 | Notes 2–4 p.81: transport uses net grain weight, excludes separate gunny remuneration; net-weight basis applies to handling too. Note 9 p.82: 100% weighment for non-standard bags; check weighment not exceeding 10% for standardized bags, with contractor representative. NIT point 17 p.2 adds double weighment where depot/godown to railhead exceeds 10 km. | A commodity-default weight estimate is not proof of measured net weight. Preserve tare/net and weighment evidence. Do not bill all bags as actually weighed when only a sample was weighed. |
| M11 | Item 8 p.35 and SOR p.67: actual bags weighed may be separately paid with another service unless that service already includes weighment (physical verification, standardization, cleaning etc.). | Require source count and an item-specific bundling exception, not a blanket allow/deny for weighment. FCI scale hire charges are ₹44 beam scale / ₹88 weighing machine per month or part thereof (p.67), subject to the stated use conditions. |
| M12 | Standardization p.37 and cleaning/drying p.38 pay actual output bags after processing; cleaning excludes separate payment for bags of refractions. Drying permits separate pre-opening weighment if required. | Preserve input, output, refractions and separately eligible weighment. A generic original input quantity is not sufficient proof of a payable output quantity. |
| M13 | Items 17/18 p.75: extra open/box wagon charges; clause XIX(F) p.32 restricts them to the stated door/handling conditions. | Do not apply an additional charge merely because a free-text wagon description contains “open” or “box.” Need wagon/handling eligibility evidence. |
| M14 | Item 23 p.77 and service p.39: waraferi truck with two warners; at least 10 MT capacity; full day over 5 hours / half day up to 5 hours. | ₹1,641 full day or ₹1,172 half day is a truck-duration service, not per bag, arbitrary trip or gang wage. Existing generic count units do not prove duration, capacity or provision of warners. |
| M15 | Item 24 p.78 and service p.39: casual labour uses rates fixed by the appropriate authority for the relevant period and applicable statutory obligations. | Do not invent a labour wage from productivity, a bag rate, or a blank SOR cell. Obtain the applicable wage notification and authorized reimbursement basis. |
| M16 | Payment clause XVI pp.30–31: digitally signed bill plus supporting documents, uploaded to BTS/other system decided by FCI; EPF challans/certificate statement required for release. Bills normally weekly/fortnightly/monthly and within two months after expiry. | An app status or ordinary generated PDF is not an FCI digital signature, BTS submission or EPF clearance. The uploaded PDF contains tender/labour forms, not an approved completed workslip/bill specimen. Official layout, signature and external release evidence remain outstanding. |
| M17 | Security deposit option p.24: subject to election, remaining 50% cash SD can be recovered at 10% from admitted bills. Damages pp.26–27 require authorized determination; p.27 contains daily/capped and event-based cases. | These are not TDS percentages or unconditional automatic deductions. Need contract value, SD election, remaining balance/cap and authorized recovery/penalty decisions. Keep generic adjustments explicit; do not assess real damages automatically. |
| M18 | Pages 44–45: rated axle-load limits and GPS requirements. Auxiliary/night work and tarpaulin/signboard conditions are also specified. | Recorded capacity warnings are not statutory axle-load certification or AIS-140/GPS/BTS integration. Operational evidence and authorized decisions are needed; no new paid service or integration was provisioned. |

## Selected published SOR controls

These are **reference SOR amounts, not awarded payable rates**. For the first
table the unit is per 100 bags, with columns in the document's order.

| Item | Service / band | Up to 40 kg | Up to 50 kg | Above 50 kg | Page |
|---|---|---:|---:|---:|---:|
| 1(a) | Unload/stack on shed/platform/ground or reverse | 99 | 141 | 213 | 63 |
| 1(b) | Direct transfer between wagon/truck/vehicle | 198 | 282 | 425 | 63 |
| 3(i)(a) | Conventional stack, up to 10 high | 141 | 224 | 318 | 63 |
| 3(i)(b) | Actual bags over 10 up to 16 high | 173 | 249 | 343 | 64 |
| 3(i)(c) | Actual bags over 16 up to 20 high | 210 | 288 | 382 | 64 |
| 3(i)(d) | Actual bags above 20 high | 217 | 318 | 413 | 64 |
| 5 | From godown stack to wagon/truck/countable position | 121 | 177 | 283 | 66 |
| 8 | Actual bags weighed, subject to bundling exclusions | 59 | 81 | 165 | 67 |
| 17 | Eligible additional open wagon service | 19 | 27 | 57 | 75 |
| 18 | Eligible additional box wagon service | 37 | 57 | 84 | 75 |

Item 6 (p.66): ₹616/10 MT for the stated contract-labour case and ₹352/10 MT
for the stated departmental-labour case. The generic app now preserves this
unit. ₹616 × (30 MT ÷ 10 MT) = ₹1,848 at 100% SOR; this is a reference
calculation and does not select the actual labour regime or award.

For item 7, before applying an awarded percentage, the table gives ₹75.80/MT
at 10 km, ₹106.30/MT at 20 km and ₹117.70/MT at 40 km. These totals include
the first-5-km base and the subsequent distance portions. They are not rates
to multiply by the entire journey distance a second time.

Several cells are blank, including item 2 route entries, flat-storage variants,
item 3A and other options. **Blank does not mean zero, free, inferred from an
adjacent row, or automatically billable.** Some wording also needs clarification:
e.g. item 19(A)(ii)(d), p.76, says “Beyond 26 high” while its parenthetical says
bags above 20 high. No rate or eligibility rule is inferred for such ambiguity.
Item 25's unit basis also needs explicit confirmation rather than inheriting a
generic page header automatically.

## Safe software changes made in this follow-up

1. Added `PER_10_MT` to validated units, calculation and existing rate dropdown.
   This requires no schema migration and changes no stored rate.
2. Corrected the **displayed/recorded quantity** for linear `PER_MT_KM` lines to
   `net MT × distance`. Amounts retain the existing weight × distance × rate
   formula. Previously 50 MT × 5 km displayed quantity 50 despite charging for
   250 MT-km. New calculations report 250. Existing approved lines are untouched.
3. Added six MTF/reference arithmetic tests, including the PDF's 60/100/120%
   examples using item 1(b)'s ₹282 SOR. Three new checks failed before the fixes:
   two per-10-MT variants and MT-km quantity. Financial integration additionally
   checks MT-km quantities agree with their amounts.

These narrow fixes do **not** make all MTF rules above automatic. In particular,
inclusive-GST representation, uniform contract quote enforcement, item 7 slabs,
structured bag/height variants and complete item bundling remain release-blocking
financial mapping work. No template rates were copied into production, no
historic amounts were recalculated, and no new production migration/deploy ran.

The previous audit's software passes remain evidence for the behavior tested at
that time, not proof of compliance with this newly supplied MTF. Follow-up test
results are recorded separately in `audit-evidence/mtf-follow-up.json`.

## Information still required

- Awarded GeM **percentage of SOR**, accepted price bid/acceptance/work order,
  contractor identity, effective dates and amendments/extensions.
- Actual same-premises eligible routes/godowns, approved distances, labour
  regime and weighment/stacking/output quantity evidence for payable items.
- Applicable tax/wage/recovery decisions and approved workslip/bill/signature
  format or specimen, including approved financial rounding/precision; this MTF
  does not fill those operational facts.
- Verified **production backup location and restoration evidence**. The earlier
  synthetic local restore is not verification of the production backup.

Production release remains held. Receiving the MTF closes the missing-document
receipt gate, not the outstanding award, implementation or backup gates.

Code: `00cb9f2ac5823307aa5ae55d6022b3c4927c0fe1`. Follow-up validation:
75 PostgreSQL tests passed; SQLite 74 passed plus one PostgreSQL-only skip;
14 frontend tests and the production frontend build passed. The per-10-MT
selector was checked in the local browser without creating/changing a rate.
No container rebuild, production deploy or migration was performed in this
follow-up. Runtime hashes are in `audit-evidence/mtf-tested-source-sha256.json`.
