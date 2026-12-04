from fastapi import HTTPException
from decimal import Decimal
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import HandlingTransaction, PhysicalMovement


def stock_context_matches(transaction: HandlingTransaction, entry: PhysicalMovement):
    return (transaction.operation_id == entry.operation_id and transaction.operation_kind == entry.movement_kind
        and transaction.commodity_id == entry.commodity_id and transaction.transaction_date == entry.movement_date
        and all(getattr(transaction, field) == getattr(entry, field)
                for field in ("wagon_id", "truck_trip_id", "godown_id", "stack_number")))


def entry_snapshot(entry):
    return {"id": entry.id, "physical_bags": entry.physical_bags, "physical_weight_mt": str(entry.physical_weight_mt)} if entry else None


def stock_entries_for_transaction(db: Session, transaction: HandlingTransaction):
    return db.query(PhysicalMovement).filter(
        PhysicalMovement.operation_id == transaction.operation_id,
        PhysicalMovement.movement_kind == transaction.operation_kind,
        PhysicalMovement.commodity_id == transaction.commodity_id,
        PhysicalMovement.movement_date == transaction.transaction_date,
        PhysicalMovement.wagon_id == transaction.wagon_id,
        PhysicalMovement.truck_trip_id == transaction.truck_trip_id,
        PhysicalMovement.godown_id == transaction.godown_id,
        PhysicalMovement.stack_number == transaction.stack_number,
    )


def resolve_stock_entry(db: Session, transaction: HandlingTransaction, selected_entry_id: int | None = None):
    if not transaction.is_physical_stock_event:
        if selected_entry_id is not None:
            raise HTTPException(400, "Handling-only work cannot be linked to a physical stock entry.")
        return None
    linked = db.query(PhysicalMovement).filter_by(handling_transaction_id=transaction.id).with_for_update().first()
    if linked:
        if selected_entry_id is not None and selected_entry_id != linked.id:
            raise HTTPException(409, "This transaction already has a linked stock entry. Reconcile that entry before changing its link.")
        if not stock_context_matches(transaction, linked):
            raise HTTPException(409, "The linked stock entry needs administrator reconciliation before correction.")
        return linked
    if selected_entry_id is not None:
        selected = db.query(PhysicalMovement).filter_by(id=selected_entry_id).with_for_update().first()
        if not selected or not stock_context_matches(transaction, selected):
            raise HTTPException(400, "Select a stock entry for the same movement, date and location.")
        if selected.handling_transaction_id is not None:
            raise HTTPException(409, "That stock entry is already linked to another transaction.")
        selected.handling_transaction_id = transaction.id
        return selected
    candidates = stock_entries_for_transaction(db, transaction).filter(
        PhysicalMovement.handling_transaction_id.is_(None), PhysicalMovement.physical_bags == transaction.actual_bags,
        PhysicalMovement.physical_weight_mt == transaction.weight_mt,
        PhysicalMovement.recorded_by_id == transaction.entered_by_id).with_for_update().limit(2).all()
    # Both sides must be unique. Repeated equal-sized loads cannot be matched by row order.
    linked_ids = select(PhysicalMovement.handling_transaction_id).where(PhysicalMovement.handling_transaction_id.is_not(None))
    matches = db.query(HandlingTransaction.id).filter(
        HandlingTransaction.operation_id == transaction.operation_id,
        HandlingTransaction.operation_kind == transaction.operation_kind,
        HandlingTransaction.commodity_id == transaction.commodity_id,
        HandlingTransaction.transaction_date == transaction.transaction_date,
        HandlingTransaction.wagon_id == transaction.wagon_id,
        HandlingTransaction.truck_trip_id == transaction.truck_trip_id,
        HandlingTransaction.godown_id == transaction.godown_id,
        HandlingTransaction.stack_number == transaction.stack_number,
        HandlingTransaction.actual_bags == transaction.actual_bags, HandlingTransaction.weight_mt == transaction.weight_mt,
        HandlingTransaction.entered_by_id == transaction.entered_by_id, HandlingTransaction.is_physical_stock_event == True,
        HandlingTransaction.id.not_in(linked_ids)).limit(2).all()
    if len(candidates) == 1 and len(matches) == 1:
        candidates[0].handling_transaction_id = transaction.id
        return candidates[0]
    raise HTTPException(409, "This older stock transaction needs an administrator to select its matching stock entry before quantities can be corrected.")


def sync_stock_entry(db: Session, transaction: HandlingTransaction, entry):
    if entry:
        check_stock_capacity(db, transaction.operation_id, transaction.actual_bags, transaction.weight_mt, entry)
        entry.physical_bags = transaction.actual_bags
        entry.physical_weight_mt = transaction.weight_mt
    db.flush()


def check_stock_capacity(db: Session, operation_id: int, bags, weight, replacing=None):
    total_bags, total_weight = db.query(func.coalesce(func.sum(PhysicalMovement.physical_bags), 0),
        func.coalesce(func.sum(PhysicalMovement.physical_weight_mt), 0)).filter(PhysicalMovement.operation_id == operation_id).one()
    if total_bags - (replacing.physical_bags if replacing else 0) + bags > 2147483647:
        raise HTTPException(400, "The physical bag total exceeds the supported limit.")
    if Decimal(total_weight) - (replacing.physical_weight_mt if replacing else 0) + weight > Decimal("9999999999.9999"):
        raise HTTPException(400, "The physical weight total exceeds the supported limit.")
