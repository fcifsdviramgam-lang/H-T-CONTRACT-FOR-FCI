"""Read dispatch workbooks without writing receipt or stock records."""
import io
import re
from decimal import Decimal, InvalidOperation
from zipfile import ZipFile

from fastapi import HTTPException
from openpyxl import load_workbook

UPLOAD_LIMIT = 1024 * 1024
ROW_LIMIT = 500


def wagon_values(number, kind, bags, weight, remarks, *, weight_places=4):
    if isinstance(number, int) and not isinstance(number, bool) and len(str(number)) <= 15:
        number = str(number)
    if not isinstance(number, str) or not re.fullmatch(r"[A-Z0-9][A-Z0-9 ./-]{0,39}", number.strip().upper()):
        raise ValueError("Invalid wagon number. Store long numbers or leading zeros as Excel text.")
    number = number.strip().upper()
    kind = str(kind).strip().upper() if kind is not None else ""
    remarks = str(remarks).strip() if remarks is not None else ""
    if len(kind) > 40 or len(remarks) > 500:
        raise ValueError("Wagon type or remarks are too long.")
    try:
        bags = Decimal(str(bags)) if bags not in (None, "") else Decimal(0)
        weight = Decimal(str(weight)) if weight not in (None, "") else Decimal(0)
        if (not bags.is_finite() or not weight.is_finite() or not 0 <= bags <= Decimal("2147483647")
            or not 0 <= weight <= Decimal("9999999999.9999")
            or bags != bags.quantize(Decimal(1)) or weight != weight.quantize(Decimal(1).scaleb(-weight_places))):
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError(f"Expected bags must be non-negative whole numbers; expected MT allows {weight_places} decimal places.")
    return dict(wagon_number=number, wagon_type=kind or "BCN", expected_bags=int(bags),
                expected_weight_mt=weight, balance_bags=int(bags), remarks=remarks or None)


def _header(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")


def _fci_layouts(book):
    """Recognize the consolidated wagon table, not its ICCS copies or cover letter."""
    layouts = []
    for sheet in book.worksheets:
        if (sheet.max_column or 0) > 50:
            continue
        top = list(sheet.iter_rows(max_row=30, max_col=50))
        for index, row in enumerate(top[:-1]):
            heads = [_header(c.value) for c in row]
            below = [_header(c.value) for c in top[index + 1]]
            totals = [col for col, h in enumerate(heads[:-2]) if h == "total"
                      and below[col:col + 3] == ["bags", "gross_weight", "net_weight"]]
            for total_col in totals:
                wagon_cols = [col for col, h in enumerate(heads[:total_col]) if h in ALIASES["wagon_number"]]
                serial_cols = [col for col, h in enumerate(heads[:total_col]) if h in {"s_no", "sr_no", "serial_no"}]
                madeup = [col for col, h in enumerate(heads) if h in {"made_up_bags", "madeup_bags"}]
                if len(wagon_cols) != 1 or len(serial_cols) != 1 or len(madeup) > 1:
                    continue
                units = " ".join(str(c.value or "").lower() for line in top[:index + 1] for c in line)
                if "qtl" in units or "quintal" in units:
                    divisor = Decimal(10)
                    unit = "quintals"
                elif re.search(r"weight\s*(?:in|\()?\s*kg", units):
                    divisor = Decimal(1000)
                    unit = "KG"
                elif re.search(r"weight\s*(?:in|\()?\s*mt", units):
                    divisor = Decimal(1)
                    unit = "MT"
                else:
                    raise HTTPException(400, f"The wagon table in {sheet.title} needs an explicit weight unit (quintals, KG or MT).")
                layouts.append(dict(sheet=sheet.title, header_row=index + 1, wagon_col=wagon_cols[0],
                                    serial_col=serial_cols[0], bags_col=total_col, net_col=total_col + 2,
                                    madeup_col=madeup[0] if madeup else None, divisor=divisor, unit=unit))
    return layouts


def _fci_number(cell, cached, label):
    # Read Excel's saved results only. Never evaluate uploaded formulas or links.
    if cell.data_type == "e" or (cell.data_type == "f" and cached is None):
        raise ValueError(f"{label} has no saved calculated value. Recalculate and save this workbook in Excel, then upload again.")
    value = cached if cell.data_type == "f" else cell.value
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number < 0:
            raise ValueError
        return number
    except (InvalidOperation, ValueError):
        raise ValueError(f"{label} must be a non-negative number.")


def _read_fci_sheet(sheet, cached_sheet, layout):
    if (sheet.max_row or 0) > ROW_LIMIT + 50:
        raise HTTPException(400, "Include no more than 500 wagon rows in the FCI dispatch sheet.")
    start = layout["header_row"] + 2
    rows = sheet.iter_rows(min_row=start, max_row=ROW_LIMIT + 51, max_col=50)
    cached_rows = cached_sheet.iter_rows(min_row=start, max_row=ROW_LIMIT + 51, max_col=50)
    accepted, report, numbers = [], [], set()
    original_total, madeup_total = 0, 0
    total_values = None
    formulas = False
    declared_count = None
    for row in cached_sheet.iter_rows(max_row=layout["header_row"], max_col=50):
        for index, cell in enumerate(row):
            if _header(cell.value) == "no_of_wagons_in_this_rr":
                candidates = [c.value for c in row[index + 1:] if c.value is not None]
                if candidates:
                    declared_count = candidates[0]
    for row_number, (cells, saved) in enumerate(zip(rows, cached_rows), start=start):
        if any(_header(c.value) in {"total", "grand_total"} for c in cells[:layout["wagon_col"] + 1]):
            total_values = (cells, saved)
            break
        serial = cells[layout["serial_col"]].value
        number = cells[layout["wagon_col"]].value
        if all(c.value is None or str(c.value).strip() == "" for c in cells):
            continue
        if len(report) >= ROW_LIMIT:
            raise HTTPException(400, "Include no more than 500 wagon rows.")
        try:
            if not isinstance(serial, int) or isinstance(serial, bool) or serial < 1:
                raise ValueError("Expected a wagon serial number. Check the table and its TOTAL row.")
            if cells[layout["wagon_col"]].data_type in {"f", "e"}:
                raise ValueError("The consolidated wagon number must be entered as text, not a formula.")
            bags_col, madeup_col, weight_col = layout["bags_col"], layout["madeup_col"], layout["net_col"]
            original = _fci_number(cells[bags_col], saved[bags_col].value, "Original bags")
            madeup = _fci_number(cells[madeup_col], saved[madeup_col].value, "Made-up bags") if madeup_col is not None else Decimal(0)
            if original != original.to_integral_value() or madeup != madeup.to_integral_value():
                raise ValueError("Original and made-up bags must be whole numbers.")
            weight = _fci_number(cells[weight_col], saved[weight_col].value, "Net weight") / layout["divisor"]
            values = wagon_values(number, None, original + madeup, weight,
                f"Original bags: {int(original)}; made-up bags: {int(madeup)}; net weight from FCI dispatch statement.", weight_places=5)
            if values["wagon_number"] in numbers:
                raise ValueError(f"Duplicate wagon {values['wagon_number']}. Include each wagon once.")
            numbers.add(values["wagon_number"])
            accepted.append(values)
            original_total += int(original)
            madeup_total += int(madeup)
            formulas = formulas or any(cells[col].data_type == "f" for col in [bags_col, weight_col] + ([madeup_col] if madeup_col is not None else []))
            report.append(dict(row=row_number, status="ready", wagon_number=values["wagon_number"],
                               expected_bags=values["expected_bags"], original_bags=int(original), made_up_bags=int(madeup),
                               expected_weight_mt=str(weight)))
        except ValueError as error:
            report.append(dict(row=row_number, status="invalid", wagon_number=str(number or ""), detail=str(error)))
    invalid = sum(r["status"] == "invalid" for r in report)
    if not report:
        raise HTTPException(400, "The FCI dispatch sheet has no wagon rows.")
    if not invalid:
        if total_values is None:
            raise HTTPException(400, "The FCI wagon table needs its TOTAL row to check the import.")
        if declared_count is not None and Decimal(str(declared_count)) != len(accepted):
            raise HTTPException(400, "The declared wagon count does not match the wagon rows. Check the dispatch sheet.")
        cells, saved = total_values
        for col, expected, label in [(layout["bags_col"], original_total, "original bags"),
                                     (layout["net_col"], sum(w["expected_weight_mt"] for w in accepted) * layout["divisor"], "net weight")]:
            try:
                total = _fci_number(cells[col], saved[col].value, f"Total {label}")
            except ValueError as error:
                raise HTTPException(400, str(error))
            if abs(total - Decimal(expected)) > Decimal("0.000001"):
                raise HTTPException(400, f"The {label} total does not match the wagon rows. Recalculate and save the workbook in Excel.")
        if layout["madeup_col"] is not None:
            col = layout["madeup_col"]
            try:
                total = _fci_number(cells[col], saved[col].value, "Total made-up bags")
            except ValueError as error:
                raise HTTPException(400, str(error))
            if total != madeup_total:
                raise HTTPException(400, "The made-up bag total does not match the wagon rows.")
    return accepted, _dispatch_report(accepted, report, source_sheet=sheet.title, source_format="FCI consolidated wagon statement",
        weight_basis="Net weight", source_weight_unit=layout["unit"], original_bags=original_total,
        made_up_bags=madeup_total, uses_saved_formula_values=formulas)


def _dispatch_report(accepted, rows, **source):
    bags = sum(w["expected_bags"] for w in accepted)
    weight = sum((w["expected_weight_mt"] for w in accepted), Decimal(0))
    if bags > 2147483647 or weight > Decimal("9999999999.9999"):
        raise HTTPException(400, "Dispatch totals exceed the supported receipt limits.")
    return {"rows": rows, "ready": len(accepted), "invalid": sum(r["status"] == "invalid" for r in rows),
            "total_bags": bags, "total_weight_mt": str(weight), **source}


ALIASES = {
    "wagon_number": {"wagon_number", "wagon_no", "wagon_nos", "wagon"},
    "expected_bags": {"expected_bags", "bags", "no_of_bags", "number_of_bags", "total_bags", "dispatched_bags"},
    "expected_weight_mt": {"expected_weight_mt", "weight_mt", "net_weight_mt", "weight_in_mt", "net_weight_in_mt", "weight_tonnes"},
    "weight_kg": {"weight_kg", "net_weight_kg", "weight_in_kg", "net_weight_in_kg"},
    "wagon_type": {"wagon_type", "type"},
    "remarks": {"remarks", "remark"},
}


def read_dispatch_sheet(content: bytes, filename: str, *, skip_duplicates=False):
    if not filename.lower().endswith(".xlsx") or len(content) > UPLOAD_LIMIT:
        raise HTTPException(400, "Upload a .xlsx dispatch sheet no larger than 1 MB.")
    book = cached = None
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > 100 or sum(m.file_size for m in members) > 12 * 1024 * 1024:
                raise ValueError
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
        if len(book.worksheets) > 10:
            raise HTTPException(400, "Include no more than 10 worksheets in a dispatch workbook.")
        layouts = _fci_layouts(book)
        if len(layouts) > 1:
            raise HTTPException(400, "More than one consolidated FCI wagon statement was found. Upload one receipt statement per workbook.")
        if layouts:
            cached = load_workbook(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
            layout = layouts[0]
            return _read_fci_sheet(book[layout["sheet"]], cached[layout["sheet"]], layout)
        sheet = book.worksheets[0] if book.worksheets else None
        if sheet is None or (sheet.max_column or 0) > 50 or (sheet.max_row or 0) > ROW_LIMIT + 20:
            raise HTTPException(400, "Use the first sheet, up to 500 wagon rows and 50 columns.")
        # Allow title rows and extra dispatch columns; never guess the weight unit.
        rows = sheet.iter_rows(max_col=50, max_row=ROW_LIMIT + 21)
        columns = None
        for header_row, cells in enumerate(rows, start=1):
            mapping = {}
            for index, cell in enumerate(cells):
                header = re.sub(r"[^a-z0-9]+", "_", str(cell.value or "").lower()).strip("_")
                for name, aliases in ALIASES.items():
                    if header in aliases:
                        if name in mapping:
                            raise HTTPException(400, f"More than one column matches {name}. Use the dispatch template.")
                        mapping[name] = index
            if {"wagon_number", "expected_bags"} <= mapping.keys() and ("expected_weight_mt" in mapping or "weight_kg" in mapping):
                if "expected_weight_mt" in mapping and "weight_kg" in mapping:
                    raise HTTPException(400, "Include one weight column, labelled MT or KG.")
                columns = mapping
                break
            if header_row >= 20:
                break
        if columns is None:
            raise HTTPException(400, "Include Wagon Number, Bags, and Weight MT (or Weight KG) headers in the first 20 rows. Download the dispatch template.")
        accepted, report, numbers = [], [], set()
        for row_number, cells in enumerate(rows, start=header_row + 1):
            relevant = {key: cells[index] for key, index in columns.items()}
            if all(c.value is None or str(c.value).strip() == "" for c in relevant.values()):
                continue
            if len(report) >= ROW_LIMIT:
                raise HTTPException(400, "Include no more than 500 wagon rows.")
            try:
                if any(c.data_type in {"f", "e"} for c in relevant.values()):
                    raise ValueError("Formulas and Excel errors are not allowed. Paste values before uploading.")
                data = {key: c.value for key, c in relevant.items()}
                if any(data.get(key) in (None, "") for key in ("wagon_number", "expected_bags")):
                    raise ValueError("Wagon number and bags are required on every wagon row.")
                weight = data.get("expected_weight_mt", data.get("weight_kg"))
                if weight in (None, ""):
                    raise ValueError("Weight is required on every wagon row.")
                if "weight_kg" in data:
                    try:
                        weight = Decimal(str(weight)) / 1000
                    except InvalidOperation:
                        raise ValueError("Weight KG must be numeric.")
                values = wagon_values(data["wagon_number"], data.get("wagon_type"), data["expected_bags"], weight, data.get("remarks"))
                if values["wagon_number"] in numbers:
                    if skip_duplicates:
                        report.append(dict(row=row_number, status="duplicate", wagon_number=values["wagon_number"],
                                           detail="Duplicate wagon; existing records are unchanged."))
                        continue
                    raise ValueError(f"Duplicate wagon {values['wagon_number']}. Include each wagon once.")
                numbers.add(values["wagon_number"])
                accepted.append(values)
                report.append(dict(row=row_number, status="ready", wagon_number=values["wagon_number"],
                                   expected_bags=values["expected_bags"], expected_weight_mt=str(values["expected_weight_mt"])))
            except ValueError as error:
                report.append(dict(row=row_number, status="invalid", detail=str(error)))
        if not report:
            raise HTTPException(400, "The dispatch sheet has no wagon rows.")
        return accepted, _dispatch_report(accepted, report, source_sheet=sheet.title, source_format="Dispatch template")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Invalid Excel workbook. Use the dispatch template.")
    finally:
        if book:
            book.close()
        if cached:
            cached.close()
