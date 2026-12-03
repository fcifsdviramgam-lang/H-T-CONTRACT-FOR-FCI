from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.schemas import AIQueryRequest
from app.security import require_admin
from app.services.ai_assistant import answer_operational_query

router = APIRouter(prefix="/api/v1/ai", tags=["AI Operational Assistant"])


@router.post("/query")
def query_ai_assistant(
    payload: AIQueryRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return answer_operational_query(db, payload.question)
