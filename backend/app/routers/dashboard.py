from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.security import require_module_permission
from app.services.dashboard import dashboard_summary_data, dashboard_drilldown_data

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/summary")
def dashboard_summary(target_date: date | None = None, depot_id: int | None = None,
    railway_siding_id: int | None = None, contractor_id: int | None = None,
    commodity_id: int | None = None, rake_number: str | None = None,
    user_id: int | None = None, operation_kind: str | None = None,
    current_user: User = Depends(require_module_permission("dashboard")), db: Session = Depends(get_db)):
    return dashboard_summary_data(db, current_user, target_date=target_date, depot_id=depot_id,
        railway_siding_id=railway_siding_id, contractor_id=contractor_id, commodity_id=commodity_id,
        rake_number=rake_number, user_id=user_id, operation_kind=operation_kind)


@router.get("/drilldown/{metric}")
def dashboard_drilldown(metric: str, depot_id: int | None = None, contractor_id: int | None = None,
    commodity_id: int | None = None, operation_kind: str | None = None,
    current_user: User = Depends(require_module_permission("dashboard")), db: Session = Depends(get_db)):
    return dashboard_drilldown_data(db, current_user, metric, depot_id=depot_id,
        contractor_id=contractor_id, commodity_id=commodity_id, operation_kind=operation_kind)
