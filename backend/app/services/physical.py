from fastapi import HTTPException
from sqlalchemy import or_
from app.models import PhysicalMovement, HandlingTransaction, Operation


def active_physical_movements(db):
    return (db.query(PhysicalMovement)
        .join(Operation, Operation.id == PhysicalMovement.operation_id)
        .outerjoin(HandlingTransaction, HandlingTransaction.id == PhysicalMovement.source_handling_transaction_id)
        .filter(Operation.status != "CANCELLED",
            or_(PhysicalMovement.source_handling_transaction_id.is_(None), HandlingTransaction.approval_status != "CANCELLED")))


def require_linked_physical_source(db, transaction):
    if not transaction.is_physical_stock_event:
        return None
    movement = db.query(PhysicalMovement).filter(PhysicalMovement.source_handling_transaction_id == transaction.id).first()
    if movement is None:
        raise HTTPException(status_code=409, detail="Historical physical event has no verified source link. Reconcile the legacy linkage before changing or cancelling this transaction.")
    return movement


def sync_physical_source(db, transaction):
    movement = require_linked_physical_source(db, transaction)
    if movement is not None:
        movement.physical_bags = transaction.actual_bags
        movement.physical_weight_mt = transaction.weight_mt
