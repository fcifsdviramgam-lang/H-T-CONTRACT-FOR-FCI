# Field User Manual — H&T Contract of FCI

## 1. Mobile-First Quick Access & Bilingual Mode
- Open the application on your mobile browser (Chrome/Safari) and tap **Add to Home Screen** to install it as a PWA.
- Switch between **English** and **हिन्दी (Hindi)** anytime using the language button in the top bar.
- Bottom navigation provides one-tap access to **Dashboard**, **Receipt**, **Issue**, **Labour**, and **Truck**.
- If a work tab is missing, ask your administrator to enable the function and assign your depot using **User Management → Edit work access**. Select **Refresh access** in the header to load the updated permissions and movement lists.

## 2. Railway & Road Receipt Operations
1. Open **Receipt Operation** and select an existing operation created by your administrator. Only operations in your assigned depots are available. Field users cannot create Receipt or Issue movements; contact your administrator if no operation is available.
2. For a **Railway Receipt**, work with the wagons uploaded by your administrator, or import wagons into the selected receipt as described below.
   - Under **Wagon, Gang Allotment and Work Done**, choose a wagon, gang, work activity and **Allotted bags**, then select **Assign Gang**. The wagon's bags and MT appear in the selector; reduce the allotted bags for a partial assignment. Choose any active Receipt or shared work activity, including unloading, pilling, de-pilling and stacking. Direct loading, platform-to-truck work, depot truck unloading and transportation require a truck. Allotment records planned work without changing actual stock.
   - When the gang finishes, select **Record work done** on that allotment. Enter **Actual bags worked**, **Work date (IST)** and optional remarks, then **Save Work Done**. This completes the allotment and records one handling transaction for administrator verification. Retries reuse the same saved work. Do not enter the same work again in Universal Handling Activity Entry. For wagon unloading, direct wagon-to-truck work or wagon-to-platform pilling, select the physical-receipt checkbox only when those bags have not already been counted. Internal work never adds physical stock. The gang becomes available when all its allotments finish.
   - For the selected receipt, use **Import dispatch sheet / wagons from Excel** to upload the original FCI dispatch workbook or a simple wagon template. The app detects the consolidated wagon statement among cover letters and ICCS reports, includes original plus made-up bags and converts TOTAL net weight from quintals to MT with five decimal places. Preview identifies the source sheet and totals. Recalculate and save formulas in Excel before upload. The simple template accepts Wagon Number, Bags, Weight MT (or Weight KG), and optional Wagon Type and Remarks; paste formulas as values and keep leading-zero wagon numbers as text. Up to 500 wagon rows are accepted. Importing an FCI statement refreshes planned receipt totals without posting actual stock. Matching existing wagons are skipped; invalid rows or conflicting quantities block import. You can also add wagons individually within the selected receipt.
3. Record handling activities in **Universal Handling Activity Entry**:
   - Tap **Repeat Last Selection** to carry forward the previous wagon, truck, gang, and activity without retyping.
   - Enter bags using the mobile numeric keypad.
   - **Important Accounting Rule**: Check **Count toward Physical Stock** ONLY at the physical receipt boundary (e.g., Wagon Unloading or Direct Wagon-to-Truck). Uncheck it for subsequent internal stages (De-pilling, Truck Loading, Stacking) so 500 physical bags are never misreported as 2,000+ physical bags.
4. Tap **Submit to Admin** once unloading and reconciliation are complete.

## 3. Railway & Road Issue Operations
1. Open **Issue Operation**, choose **Issue date (IST)**, and select the daily operation created by your administrator. If no issue appears for your assigned depots and date, ask your administrator to create one.
2. Select **Gang**, **Truck**, and **Allotted bags**, then select **Allot Gang and Truck**. This saves planned loading in the work table without posting handling or physical stock. The table shows allotted bags, actual loaded bags, remaining bags and status for each gang/truck allotment.
3. After loading finishes, select **Record actual loading** on the allotment. Enter **Actual bags loaded**, **Work date (IST)** and optional remarks, then select **Save Actual Loading**. This completes the allotment, records actual handling and one physical issue, and leaves the loading pending administrator verification. Actual bags can differ from allotted bags. Retrying the same completion does not duplicate its handling or stock entry. Do not enter the same loading again separately. The gang becomes available when all its active allotments finish.
4. Review the day's allotment and loading tables, then select **Submit Day for Verification**. An administrator can approve the day or return it for correction. Approved days are locked against further allotments or loading.
5. Issue has no sheet uploads or wagon-entry steps. Historical administrator-created operations and completed loading remain visible under their recorded date. Older field-created movements remain available to administrators only. Receipt retains dispatch-sheet upload within a selected operation.

## 4. Labour & Truck Management
- **Labour Management**: Register labourers and gangs, mark **Bulk Gang Present** attendance in one tap, and track gang productivity.
- **Upload labour details**: Download the labour Excel template, select the contractor and an optional default gang, then upload a `.xlsx` workbook and choose **Preview Labour Sheet**. Labour ID and Full Name are required; Mobile Number, Category, Joining Date, Gang Code and Remarks are optional. Gang Code in a row overrides the default gang. Use the first sheet, up to 500 rows and 1 MB; common headings such as Labour ID, Name and Mobile are accepted. Store IDs and phone numbers as text, use YYYY-MM-DD or DD/MM/YYYY dates, and paste formulas as values. Correct invalid rows before importing. Existing Labour IDs are skipped without overwriting details. Imported labourers appear in the Labour Register and their gang memberships and counts refresh automatically.
- **Truck Management**: Register trucks (duplicates prevented automatically), log multiple trips per truck per day (conflicting active trips are blocked), and check **Truck & Wagon Reconciliation**.

## 5. Offline Draft Entry & Sync
- If mobile internet drops at a railway siding, saving a handling activity queues it locally with a unique idempotency key.
- When connectivity returns, tap the amber **Offline Queue** badge in the top bar to synchronize safely without creating duplicates.
