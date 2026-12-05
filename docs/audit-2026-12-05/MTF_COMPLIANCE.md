# MTF rule and verification matrix

Source: local `MTF 24.04.25.pdf`, 84 pages, and duplicate-text `MTF 240425_261203_152440.pdf`. Tender RO GJ-26.0037.0/13/2025-Cont-RO GJ dated 24.04.2025. Page 81 was visually checked. The executed award, approved rate percentage and amendments were not supplied. No contractual rates, tax percentages or historical bills were changed.

| ID | Topic | Source page | Provision or rule | Status | Verification boundary |
|---|---|---|---|---|---|
| M01 | Tender identity | 1 | Gujarat Region tender dated 24.04.2025 for Railway Siding FSD Gandhidham | Source identified | Both supplied local PDFs have 84 pages and identical extracted text. |
| M02 | GeM percentage versus adjustment | 81 note 1 | 100% means at par; 60% means 40% below; 120% means 20% above | Arithmetic tested | Software uses an above/below adjustment. Awarded percentage and actual item mapping still require confirmation. |
| M03 | Transport tax basis | 81 note 2 | Transport SOR describes charges inclusive of taxes/GST | BLOCKED | No production GST/rate configuration was changed or certified. Verify awarded contract to prevent double addition. |
| M04 | Loaded distance only | 81 note 4 | Loaded vehicle travel is payable; return/garage travel is excluded | BLOCKED | Software accepts recorded distance; source evidence and contractual eligibility need review. |
| M05 | Item-7 distance rule | 81 notes 5-6 | Minimum 1 km below 1 km and nearest 0.50 km above it, for the specified item | BLOCKED | Raw-distance arithmetic is corrected, but contract-specific item mapping/rounding is not silently imposed. |
| M06 | Weighment basis | 82 note 9 | Use the applicable standardized/non-standardized weighment procedure | BLOCKED | Actual weight input exists. Weighment evidence and operational acceptance are external to arithmetic tests. |
| M07 | Auxiliary charges | 82 note 1 | No charges beyond the specified services for incidental/auxiliary work | Configuration required | Missing rates are not automatically invented. Composite guards exist but must match the executed schedule. |
| M08 | Bag weight bands | 82 note 2 | Specified up-to-42/52 kg treatment refers to 40/50 kg handling bands | BLOCKED | Cannot certify bag-class rate mapping from a default commodity bag weight. |
| M09 | Physical movement versus handling | Operational reconciliation | Physical stock must not multiply merely because bags undergo several activities | Software tests pass | Multi-stage handling, linked corrections and cancellations are covered by synthetic tests. |
| M10 | Historical rate versions | Application requirement | Historical work uses the rate applicable to its transaction date | Software tests pass | Rate revision closes the prior period; snapshots remain in workslip/bill lines; ambiguous rates are rejected. |
| M11 | Deductions, penalties, demurrage and waivers | Executed contract required | Only authorized applicable provisions may govern payable amounts | BLOCKED | No statutory or contract-specific percentages/penalties were invented. |
| M12 | Final contract acceptance | Executed contract and authorized representative | Confirm that tender provisions and amendments govern the deployed configuration | BLOCKED | The MTF alone is not the signed awarded contract or operational acceptance. |
