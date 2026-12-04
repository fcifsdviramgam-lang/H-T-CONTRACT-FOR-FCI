"""Read dispatch workbooks without writing receipt or stock records."""
import io
import re
from decimal import Decimal, InvalidOperation
from zipfile import ZipFile

from fastapi import HTTPException
from openpyxl import load_workbook

UPLOAD_LIMIT = 1024 * 1024
ROW_LIMIT = 500


def wagon_values(number, kind, bags, weight, remarks):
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
            or bags != bags.quantize(Decimal(1)) or weight != weight.quantize(Decimal("0.0001"))):
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError("Expected bags must be non-negative whole numbers; expected MT allows four decimal places.")
    return dict(wagon_number=number, wagon_type=kind or "BCN", expected_bags=int(bags),
                expected_weight_mt=weight, balance_bags=int(bags), remarks=remarks or None)


ALIASES = {
    "wagon_number": {"wagon_number", "wagon_no", "wagon_nos", "wagon"},
    "expected_bags": {"expected_bags", "bags", "no_of_bags", "number_of_bags", "total_bags", "dispatched_bags"},
    "expected_weight_mt": {"expected_weight_mt", "weight_mt", "net_weight_mt", "weight_in_mt", "net_weight_in_mt", "weight_tonnes"},
    "weight_kg": {"weight_kg", "net_weight_kg", "weight_in_kg", "net_weight_in_kg"},
    "wagon_type": {"wagon_type", "type"},
    "remarks": {"remarks", "remark"},
}


def read_dispatch_sheet(content: bytes, filename: str):
    if not filename.lower().endswith(".xlsx") or len(content) > UPLOAD_LIMIT:
        raise HTTPException(400, "Upload a .xlsx dispatch sheet no larger than 1 MB.")
    book = None
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > 100 or sum(m.file_size for m in members) > 12 * 1024 * 1024:
                raise ValueError
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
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
                    raise ValueError(f"Duplicate wagon {values['wagon_number']}. Include each wagon once.")
                numbers.add(values["wagon_number"])
                accepted.append(values)
                report.append(dict(row=row_number, status="ready", wagon_number=values["wagon_number"],
                                   expected_bags=values["expected_bags"], expected_weight_mt=str(values["expected_weight_mt"])))
            except ValueError as error:
                report.append(dict(row=row_number, status="invalid", detail=str(error)))
        if not report:
            raise HTTPException(400, "The dispatch sheet has no wagon rows.")
        bags = sum(w["expected_bags"] for w in accepted)
        weight = sum((w["expected_weight_mt"] for w in accepted), Decimal(0))
        if bags > 2147483647 or weight > Decimal("9999999999.9999"):
            raise HTTPException(400, "Dispatch totals exceed the supported receipt limits.")
        return accepted, {"rows": report, "ready": len(accepted),
                          "invalid": sum(r["status"] == "invalid" for r in report),
                          "total_bags": bags, "total_weight_mt": str(weight)}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Invalid Excel workbook. Use the dispatch template.")
    finally:
        if book:
            book.close()
