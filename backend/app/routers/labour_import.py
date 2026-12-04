import io
import re
from datetime import date, datetime
from zipfile import ZipFile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from openpyxl import Workbook, load_workbook
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Contractor, GangMember, Labourer, LabourGang, RailwaySiding, User
from app.security import get_allowed_depot_ids, get_client_ip, get_current_user
from app.services.audit import write_audit_log

router = APIRouter(prefix="/api/v1/labour/labourers", tags=["Labour Excel Import"])
COLUMNS = ("labour_code", "full_name", "mobile_number", "category", "joining_date", "gang_code", "remarks")
MAX_UPLOAD = 1024 * 1024
MAX_ROWS = 500
ALIASES = {
    "labour_code": {"labour_code", "labour_id", "labor_id", "worker_id", "employee_id"},
    "full_name": {"full_name", "name", "labour_name", "labor_name", "worker_name", "name_of_labour"},
    "mobile_number": {"mobile_number", "mobile_no", "mobile", "phone", "phone_number", "contact_number"},
    "category": {"category", "labour_category", "labor_category"},
    "joining_date": {"joining_date", "date_of_joining", "doj"},
    "gang_code": {"gang_code", "gang_id", "gang"},
    "remarks": {"remarks", "remark", "notes"},
}


def _import_user(user: User = Depends(get_current_user)):
    if get_allowed_depot_ids(user) is not None and "labour" not in (user.module_permissions or []):
        raise HTTPException(403, "Labour Management permission is required to import labour details.")
    return user


def _gang_allowed(gang: LabourGang, contractor_id: int, allowed, db: Session):
    if not gang.is_active or gang.availability_status == "INACTIVE" or gang.contractor_id != contractor_id:
        return False
    if allowed is None:
        return True
    if gang.assigned_depot_id is not None:
        return gang.assigned_depot_id in allowed
    if gang.assigned_siding_id is not None:
        siding = db.get(RailwaySiding, gang.assigned_siding_id)
        return siding is not None and siding.depot_id in allowed
    return True


@router.get("/import-template")
def labour_template(_user: User = Depends(_import_user)):
    book = Workbook()
    sheet = book.active
    sheet.title = "Labour Details"
    sheet.append(COLUMNS)
    for column, width in zip("ABCDEFG", (22, 30, 23, 25, 22, 22, 40)):
        sheet.column_dimensions[column].width = width
    sheet.column_dimensions["A"].number_format = "@"
    sheet.column_dimensions["C"].number_format = "@"
    sheet.freeze_panes = "A2"
    stream = io.BytesIO()
    book.save(stream)
    book.close()
    return Response(stream.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="fci-labour-import.xlsx"'})


def _text(value, label, maximum, *, required=False):
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValueError(f"Enter {label} as text.")
    value = value.strip()
    if (required and not value) or len(value) > maximum:
        raise ValueError(f"{label} must contain {'1' if required else '0'}–{maximum} characters.")
    return value


def _labour_values(data):
    code = data.get("labour_code")
    if isinstance(code, int) and not isinstance(code, bool) and len(str(code)) <= 15:
        code = str(code)
    code = _text(code, "Labour ID", 40, required=True).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9 ._/-]{0,39}", code):
        raise ValueError("Labour ID must start with a letter or digit; use letters, digits, spaces, dots, slashes or hyphens.")
    name = _text(data.get("full_name"), "full name", 150, required=True)
    mobile = data.get("mobile_number")
    if isinstance(mobile, int) and not isinstance(mobile, bool):
        mobile = str(mobile)
    mobile = _text(mobile, "mobile number", 20)
    if mobile and (not re.fullmatch(r"[+()0-9 .-]+", mobile) or not 7 <= len(re.sub(r"\D", "", mobile)) <= 15):
        raise ValueError("Enter a mobile number with 7–15 digits. Keep leading zeros and country codes as Excel text.")
    category = re.sub(r"\s+", "_", _text(data.get("category"), "category", 50).upper()) or "HANDLING_LABOUR"
    if len(category) > 50:
        raise ValueError("Category must contain no more than 50 characters.")
    joined = data.get("joining_date")
    if isinstance(joined, str):
        joined = joined.strip()
    if isinstance(joined, datetime):
        joined = joined.date()
    elif joined not in (None, "") and not isinstance(joined, date):
        parsed = None
        for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                parsed = datetime.strptime(str(joined).strip(), pattern).date()
                break
            except ValueError:
                continue
        if parsed is None:
            raise ValueError("Joining date must be an Excel date, YYYY-MM-DD or DD/MM/YYYY.")
        joined = parsed
    return dict(labour_code=code, full_name=name, mobile_number=mobile or None, category=category,
                joining_date=joined or None, remarks=_text(data.get("remarks"), "remarks", 500) or None)


def _sheet_rows(content):
    book = None
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            if len(archive.infolist()) > 100 or sum(m.file_size for m in archive.infolist()) > 12 * 1024 * 1024:
                raise ValueError
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
        sheet = book.worksheets[0] if book.worksheets else None
        if sheet is None or (sheet.max_column or 0) > 30 or (sheet.max_row or 0) > MAX_ROWS + 20:
            raise HTTPException(400, "Use the first worksheet, up to 500 labour rows and 30 columns.")
        rows = sheet.iter_rows(max_row=MAX_ROWS + 21, max_col=30)
        columns = None
        for row_no, cells in enumerate(rows, start=1):
            mapping, repeated = {}, []
            for index, cell in enumerate(cells):
                header = re.sub(r"[^a-z0-9]+", "_", str(cell.value or "").lower()).strip("_")
                for name, aliases in ALIASES.items():
                    if header in aliases:
                        if name in mapping:
                            repeated.append(name)
                        mapping[name] = index
            if {"labour_code", "full_name"} <= mapping.keys():
                if repeated:
                    raise HTTPException(400, "More than one column matches a labour field. Use the labour template.")
                columns = mapping
                break
            if row_no >= 20:
                break
        if columns is None:
            raise HTTPException(400, "Include Labour ID and Full Name headers in the first 20 rows, or download the labour template.")
        count = 0
        for line, cells in enumerate(rows, start=row_no + 1):
            mapped = {key: cells[index] for key, index in columns.items()}
            if not any(c.value is not None and str(c.value).strip() for c in mapped.values()):
                continue
            count += 1
            if count > MAX_ROWS:
                raise HTTPException(400, "Include no more than 500 labour rows.")
            yield line, mapped
        if not count:
            raise HTTPException(400, "The workbook has no labour rows.")
    finally:
        if book:
            book.close()


@router.post("/import-excel")
async def import_labour_excel(request: Request, file: UploadFile = File(...), contractor_id: int = Form(...),
                              gang_id: int | None = Form(None), preview: bool = Form(True),
                              user: User = Depends(_import_user), db: Session = Depends(get_db)):
    if not db.query(Contractor.id).filter(Contractor.id == contractor_id, Contractor.is_active.is_(True)).first():
        raise HTTPException(400, "Choose an active contractor.")
    allowed = get_allowed_depot_ids(user)
    default_gang = db.get(LabourGang, gang_id) if gang_id is not None else None
    if gang_id is not None and (not default_gang or not _gang_allowed(default_gang, contractor_id, allowed, db)):
        raise HTTPException(400, "Choose an active gang for this contractor and your assigned depots.")
    content = await file.read(MAX_UPLOAD + 1)
    if not (file.filename or "").lower().endswith(".xlsx") or len(content) > MAX_UPLOAD:
        raise HTTPException(400, "Upload a .xlsx workbook no larger than 1 MB.")
    gang_lookup = {g.gang_code.strip().upper(): g for g in db.query(LabourGang).filter_by(contractor_id=contractor_id).all()}
    existing = {code.strip().upper() for (code,) in db.query(Labourer.labour_code)}
    accepted, report, seen = [], [], set()
    try:
        for row, cells in _sheet_rows(content):
            try:
                if any(c.data_type in {"f", "e"} for c in cells.values()):
                    raise ValueError("Formulas and Excel errors are not allowed. Paste values before uploading.")
                data = {key: c.value for key, c in cells.items()}
                values = _labour_values(data)
                code = values["labour_code"]
                if code in existing or code in seen:
                    report.append(dict(row=row, status="duplicate", labour_code=code,
                                       detail="Labour ID already registered or repeated in this file; existing records are unchanged."))
                    continue
                gang_code = _text(data.get("gang_code"), "gang code", 40).upper()
                gang = gang_lookup.get(gang_code) if gang_code else default_gang
                if (gang_code and not gang) or (gang and not _gang_allowed(gang, contractor_id, allowed, db)):
                    raise ValueError("Gang code must identify an active gang for this contractor and your assigned depots.")
                values["current_gang_id"] = gang.id if gang else None
                seen.add(code)
                accepted.append(values)
                report.append(dict(row=row, status="ready", labour_code=code, full_name=values["full_name"],
                    mobile_number=values["mobile_number"], category=values["category"],
                    joining_date=values["joining_date"].isoformat() if values["joining_date"] else None,
                    gang_code=gang.gang_code if gang else None))
            except ValueError as error:
                report.append(dict(row=row, status="invalid", detail=str(error)))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Unable to read this workbook. Use the labour template.")
    invalid = sum(row["status"] == "invalid" for row in report)
    if not preview:
        if invalid or not accepted:
            raise HTTPException(400, "No labourers imported. Preview the workbook and correct invalid rows first.")
        try:
            affected_gangs = {values["current_gang_id"] for values in accepted if values["current_gang_id"] is not None}
            # Serialize roster updates so simultaneous imports preserve gang membership counts.
            if affected_gangs:
                locked = db.query(LabourGang).filter(LabourGang.id.in_(affected_gangs)).order_by(LabourGang.id).populate_existing().with_for_update().all()
                if len(locked) != len(affected_gangs) or any(not _gang_allowed(g, contractor_id, allowed, db) for g in locked):
                    raise HTTPException(409, "Gang details changed. Preview the workbook again.")
            for values in accepted:
                labourer = Labourer(**values, contractor_id=contractor_id)
                db.add(labourer)
                db.flush()
                if labourer.current_gang_id:
                    db.add(GangMember(gang_id=labourer.current_gang_id, labourer_id=labourer.id))
                write_audit_log(db, user=user, action="LABOURER_IMPORTED", entity_type="LABOURER", entity_id=labourer.id,
                    updated_value={"labour_code": labourer.labour_code, "contractor_id": contractor_id,
                                   "gang_id": labourer.current_gang_id}, ip_address=get_client_ip(request))
            db.flush()
            for gid in affected_gangs:
                gang = db.get(LabourGang, gid)
                gang.total_labour_count = db.query(func.count(GangMember.id)).filter_by(gang_id=gid, effective_to=None).scalar() or 0
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "The labour register changed. Preview the workbook again before importing.")
        except Exception:
            db.rollback()
            raise
    return {"imported": 0 if preview else len(accepted), "ready": len(accepted), "invalid": invalid, "rows": report}
