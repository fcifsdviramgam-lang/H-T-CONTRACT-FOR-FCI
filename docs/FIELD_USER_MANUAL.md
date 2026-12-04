# Field User Manual — H&T Contract of FCI

## 1. Mobile-First Quick Access & Bilingual Mode
- Open the application on your mobile browser (Chrome/Safari) and tap **Add to Home Screen** to install it as a PWA.
- Switch between **English** and **हिन्दी (Hindi)** anytime using the language button in the top bar.
- Bottom navigation provides one-tap access to **Dashboard**, **Receipt**, **Issue**, **Labour**, and **Truck**.

## 2. Railway & Road Receipt Operations
1. Open **Receipt Operation** and create a new operation (select Depot, Contractor, Contract, Commodity, Receipt Type, Rake Number, Expected Bags).
2. For a **Railway Receipt**, use **Upload dispatch sheet** before creating the receipt. Upload the dispatch-centre workbook directly: the app detects its consolidated wagon statement among cover letters and ICCS reports, takes **original plus made-up bags**, and converts the **TOTAL net weight** from quintals to MT. Preview shows the source sheet and both bag counts. Recalculate and save the workbook in Excel first: saved formula results are read without running formulas; missing results or totals that do not match the wagons block creation. Per-wagon expected weights retain five MT decimal places.
   - You can also download the simple template or use a first sheet with **Wagon Number**, **Bags**, and **Weight MT** (or **Weight KG**); **Wagon Type** and **Remarks** are optional. Paste formula results as values in simple sheets. Preview up to 500 wagon rows, correct any errors or duplicate wagons, then select **Create Receipt with Dispatch Sheet**. The receipt, its wagons, and their bags and weights save together. Receipt totals come from the sheet; no actual stock is posted. Keep wagon numbers with leading zeros as Excel text.
   - Under **Assign gang to receipt wagon**, choose an imported wagon; its bags and weight appear in the selector. Planned bags fill from that wagon and can be reduced for partial assignments. Select the gang and work; choose a truck for direct wagon-to-truck loading.
   - For an existing receipt, use **Import dispatch sheet / wagons from Excel** to upload the same original FCI dispatch workbook or a simple wagon template. Preview identifies the consolidated wagon sheet, original/made-up bags and net weights. Importing an FCI statement refreshes the receipt's planned totals from all its wagons. Matching existing wagons are skipped; conflicting bag or weight quantities must be checked before import. You can also add wagons individually.
3. Record handling activities in **Universal Handling Activity Entry**:
   - Tap **Repeat Last Selection** to carry forward the previous wagon, truck, gang, and activity without retyping.
   - Enter bags using the mobile numeric keypad.
   - **Important Accounting Rule**: Check **Count toward Physical Stock** ONLY at the physical receipt boundary (e.g., Wagon Unloading or Direct Wagon-to-Truck). Uncheck it for subsequent internal stages (De-pilling, Truck Loading, Stacking) so 500 physical bags are never misreported as 2,000+ physical bags.
4. Tap **Submit to Admin** once unloading and reconciliation are complete.

## 3. Railway & Road Issue Operations
1. Open **Issue Operation**, choose **Issue date (IST)**, and select the contract, depot and commodity. Select **Create / Open Daily Issue**. Opening the same date, depot, contract and commodity reuses that day's operation.
2. Select **Gang**, **Truck**, and **Bags loaded**, then select **Save Loaded Bags**. This records actual completed loading, the gang/truck work record and one physical issue. The entered bags remain pending administrator verification. Add another entry for each completed loading; retries do not duplicate the saved entry.
3. Review the day's loading table and totals, then select **Submit Day for Verification**. An administrator can approve the day or return it for correction. Approved days are locked against further loading.
4. Issue has no sheet uploads or wagon-entry steps. Historical operations remain listed under their recorded date. Receipt retains dispatch-sheet upload.

## 4. Labour & Truck Management
- **Labour Management**: Register labourers and gangs, mark **Bulk Gang Present** attendance in one tap, and track gang productivity.
- **Upload labour details**: Download the labour Excel template, select the contractor and an optional default gang, then upload a `.xlsx` workbook and choose **Preview Labour Sheet**. Labour ID and Full Name are required; Mobile Number, Category, Joining Date, Gang Code and Remarks are optional. Gang Code in a row overrides the default gang. Use the first sheet, up to 500 rows and 1 MB; common headings such as Labour ID, Name and Mobile are accepted. Store IDs and phone numbers as text, use YYYY-MM-DD or DD/MM/YYYY dates, and paste formulas as values. Correct invalid rows before importing. Existing Labour IDs are skipped without overwriting details. Imported labourers appear in the Labour Register and their gang memberships and counts refresh automatically.
- **Truck Management**: Register trucks (duplicates prevented automatically), log multiple trips per truck per day (conflicting active trips are blocked), and check **Truck & Wagon Reconciliation**.

## 5. Offline Draft Entry & Sync
- If mobile internet drops at a railway siding, saving a handling activity queues it locally with a unique idempotency key.
- When connectivity returns, tap the amber **Offline Queue** badge in the top bar to synchronize safely without creating duplicates.
