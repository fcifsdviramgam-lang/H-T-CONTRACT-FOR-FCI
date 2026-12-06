from decimal import Decimal
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models import (
    Operation,
    RailwayWagon,
    TruckTrip,
    HandlingTransaction,
    PhysicalMovement,
    BagTransfer,
)


def reconcile_wagon(db: Session, wagon: RailwayWagon) -> dict:
    """
    Reconciles a wagon's physical bags against expected bags WITHOUT overwriting actual field quantities.
    Physical quantity is derived from PhysicalMovement rows linked to this wagon (or wagon.actual_bags if recorded directly).
    Handling activity volumes are kept completely separate.
    """
    phys_bags = (
        db.query(func.coalesce(func.sum(PhysicalMovement.physical_bags), 0))
        .filter(PhysicalMovement.wagon_id == wagon.id)
        .scalar()
    ) or 0
    phys_wt = (
        db.query(func.coalesce(func.sum(PhysicalMovement.physical_weight_mt), Decimal("0.0000")))
        .filter(PhysicalMovement.wagon_id == wagon.id)
        .scalar()
    ) or Decimal("0.0000")

    # Never overwrite actual_bags with expected_bags; only reflect recorded physical movements when present
    movement_count = db.query(func.count(PhysicalMovement.id)).filter(PhysicalMovement.wagon_id == wagon.id).scalar()
    if movement_count:
        wagon.actual_bags = int(phys_bags)
        wagon.actual_weight_mt = Decimal(str(phys_wt))

    expected = int(wagon.expected_bags or 0)
    actual = int(wagon.actual_bags or 0)
    diff = actual - expected
    if diff < 0:
        wagon.shortage_bags = abs(diff)
        wagon.excess_bags = 0
        wagon.balance_bags = abs(diff)
    elif diff > 0:
        wagon.shortage_bags = 0
        wagon.excess_bags = diff
        wagon.balance_bags = 0
    else:
        wagon.shortage_bags = 0
        wagon.excess_bags = 0
        wagon.balance_bags = 0

    if actual == 0 and wagon.status not in ("GANG_ALLOCATED", "VERIFIED"):
        wagon.status = "PENDING"
    elif actual > 0 and expected > 0 and actual < expected and wagon.status != "VERIFIED":
        wagon.status = "PARTIALLY_UNLOADED" if wagon.operation.operation_kind == "RECEIPT" else "PARTIALLY_LOADED"
    elif actual >= expected and expected > 0 and wagon.status != "VERIFIED":
        wagon.status = "UNLOADING_COMPLETED" if wagon.operation.operation_kind == "RECEIPT" else "LOADING_COMPLETED"

    truck_trips = db.query(TruckTrip).filter(TruckTrip.wagon_id == wagon.id).all()
    trip_entered_loaded = sum(int(t.bags_loaded or 0) for t in truck_trips)
    has_ledger = db.query(BagTransfer.id).filter(BagTransfer.wagon_id == wagon.id).first() is not None
    ledger_truck_loaded = 0
    if has_ledger:
        ledger_truck_loaded = int((
            db.query(func.coalesce(func.sum(BagTransfer.bags), 0))
            .join(HandlingTransaction, HandlingTransaction.id == BagTransfer.handling_transaction_id)
            .filter(BagTransfer.wagon_id == wagon.id, BagTransfer.destination == "TRUCK",
                    HandlingTransaction.approval_status != "CANCELLED")
            .scalar()
        ) or 0)
    total_truck_loaded = ledger_truck_loaded if has_ledger else trip_entered_loaded
    total_truck_unloaded = sum(int(t.bags_unloaded or 0) for t in truck_trips)

    handling_volume = (
        db.query(func.coalesce(func.sum(HandlingTransaction.actual_bags), 0))
        .filter(
            HandlingTransaction.wagon_id == wagon.id,
            HandlingTransaction.approval_status != "CANCELLED",
        )
        .scalar()
    ) or 0

    return {
        "wagon_id": wagon.id,
        "wagon_number": wagon.wagon_number,
        "expected_bags": expected,
        "actual_physical_bags": actual,
        "balance_bags": wagon.balance_bags,
        "shortage_bags": wagon.shortage_bags,
        "excess_bags": wagon.excess_bags,
        "total_truck_trips": len(truck_trips),
        "total_truck_loaded_bags": total_truck_loaded,
        "trip_entered_loaded_bags": trip_entered_loaded,
        "truck_load_source": "BAG_LEDGER" if has_ledger else "TRUCK_TRIPS",
        "total_truck_unloaded_bags": total_truck_unloaded,
        "wagon_vs_truck_discrepancy": actual - total_truck_loaded,
        "total_handling_activity_volume_bags": int(handling_volume),
    }


def reconcile_operation(db: Session, operation: Operation) -> dict:
    """
    Computes exact physical stock movement separately from handling activity volume.
    Example: 500 bags pilled + de-pilled + truck-loaded + stacked = 500 physical bags, 2,000 bag-handlings.
    """
    phys_bags = (
        db.query(func.coalesce(func.sum(PhysicalMovement.physical_bags), 0))
        .filter(PhysicalMovement.operation_id == operation.id)
        .scalar()
    ) or 0
    phys_wt = (
        db.query(func.coalesce(func.sum(PhysicalMovement.physical_weight_mt), Decimal("0.0000")))
        .filter(PhysicalMovement.operation_id == operation.id)
        .scalar()
    ) or Decimal("0.0000")

    operation.actual_physical_bags = int(phys_bags)
    operation.actual_physical_weight_mt = Decimal(str(phys_wt))

    rows = (
        db.query(
            HandlingTransaction.activity_type_id,
            func.coalesce(func.sum(HandlingTransaction.actual_bags), 0),
        )
        .filter(
            HandlingTransaction.operation_id == operation.id,
            HandlingTransaction.approval_status != "CANCELLED",
        )
        .group_by(HandlingTransaction.activity_type_id)
        .all()
    )
    activity_totals = {int(act_id): int(total) for act_id, total in rows}
    total_handling_volume = sum(activity_totals.values())

    return {
        "operation_id": operation.id,
        "operation_number": operation.operation_number,
        "operation_kind": operation.operation_kind,
        "expected_bags": int(operation.expected_bags or 0),
        "physical_bags": int(phys_bags),
        "physical_weight_mt": str(phys_wt),
        "pending_physical_bags": max(0, int(operation.expected_bags or 0) - int(phys_bags)),
        "total_handling_activity_volume_bags": total_handling_volume,
        "activity_breakdown": activity_totals,
    }
