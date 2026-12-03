from datetime import date
from decimal import Decimal
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models import (
    HandlingTransaction,
    RailwayWagon,
    LabourGang,
    Truck,
    Workslip,
    Bill,
    Operation,
)


def answer_operational_query(db: Session, question: str) -> dict:
    """
    Strictly read-only operational AI assistant backed by real authorized PostgreSQL/SQLAlchemy queries.
    Never invents figures, never mutates operational records, and works offline without external LLM dependencies.
    """
    q = (question or "").strip().lower()
    today = date.today()
    month_start = today.replace(day=1)
    active_operations = db.query(Operation.id).filter(Operation.status != 'CANCELLED')

    if "today" in q and "bag" in q:
        total_bags = (
            db.query(func.coalesce(func.sum(HandlingTransaction.actual_bags), 0))
            .filter(
                HandlingTransaction.transaction_date == today,
                HandlingTransaction.approval_status != "CANCELLED",
                HandlingTransaction.operation_id.in_(active_operations),
            )
            .scalar()
        ) or 0
        receipt_bags = (
            db.query(func.coalesce(func.sum(HandlingTransaction.actual_bags), 0))
            .filter(
                HandlingTransaction.transaction_date == today,
                HandlingTransaction.operation_kind == "RECEIPT",
                HandlingTransaction.approval_status != "CANCELLED",
                HandlingTransaction.operation_id.in_(active_operations),
            )
            .scalar()
        ) or 0
        issue_bags = (
            db.query(func.coalesce(func.sum(HandlingTransaction.actual_bags), 0))
            .filter(
                HandlingTransaction.transaction_date == today,
                HandlingTransaction.operation_kind == "ISSUE",
                HandlingTransaction.approval_status != "CANCELLED",
                HandlingTransaction.operation_id.in_(active_operations),
            )
            .scalar()
        ) or 0
        return {
            "answer": f"Today ({today.isoformat()}), {total_bags:,} total bag-handlings were recorded ({receipt_bags:,} receipt handling bags, {issue_bags:,} issue handling bags).",
            "data": {"date": today.isoformat(), "total_handling_bags": int(total_bags), "receipt_bags": int(receipt_bags), "issue_bags": int(issue_bags)},
            "read_only_verified": True,
        }

    if "pending" in q and "wagon" in q:
        wagons = (
            db.query(RailwayWagon)
            .filter(RailwayWagon.operation_id.in_(active_operations), RailwayWagon.status.notin_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED", "CANCELLED"]))
            .all()
        )
        rows = [
            {
                "wagon_number": w.wagon_number,
                "status": w.status,
                "expected_bags": w.expected_bags,
                "actual_bags": w.actual_bags,
                "balance_bags": w.balance_bags,
            }
            for w in wagons
        ]
        return {
            "answer": f"There are {len(rows)} pending wagon(s)." + (f" Wagons: {', '.join(r['wagon_number'] for r in rows[:10])}." if rows else ""),
            "data": {"pending_wagons": rows},
            "read_only_verified": True,
        }

    if "available" in q and "gang" in q:
        gangs = (
            db.query(LabourGang)
            .filter(LabourGang.is_active == True, LabourGang.availability_status == "AVAILABLE")
            .all()
        )
        rows = [{"gang_code": g.gang_code, "gang_name": g.gang_name, "labour_count": g.total_labour_count} for g in gangs]
        return {
            "answer": f"{len(rows)} labour gang(s) are currently available." + (f" Available: {', '.join(r['gang_code'] for r in rows[:10])}." if rows else ""),
            "data": {"available_gangs": rows},
            "read_only_verified": True,
        }

    if ("maximum" in q or "top" in q or "most" in q) and "gang" in q:
        top = (
            db.query(
                LabourGang.gang_code,
                LabourGang.gang_name,
                func.coalesce(func.sum(HandlingTransaction.actual_bags), 0).label("bags"),
            )
            .join(HandlingTransaction, HandlingTransaction.gang_id == LabourGang.id)
            .filter(
                HandlingTransaction.transaction_date == today,
                HandlingTransaction.approval_status != "CANCELLED",
                HandlingTransaction.operation_id.in_(active_operations),
            )
            .group_by(LabourGang.id, LabourGang.gang_code, LabourGang.gang_name)
            .order_by(func.sum(HandlingTransaction.actual_bags).desc())
            .first()
        )
        if not top:
            return {
                "answer": f"No gang handling transactions are recorded for today ({today.isoformat()}).",
                "data": {"top_gang": None},
                "read_only_verified": True,
            }
        return {
            "answer": f"Gang {top[0]} ({top[1]}) handled the maximum bags today with {int(top[2]):,} bags.",
            "data": {"top_gang": {"gang_code": top[0], "gang_name": top[1], "bags": int(top[2])}},
            "read_only_verified": True,
        }

    if "transit" in q and "truck" in q:
        trucks = db.query(Truck).filter(Truck.is_active == True, Truck.status == "IN_TRANSIT").all()
        rows = [{"registration_number": t.registration_number, "driver_name": t.driver_name} for t in trucks]
        return {
            "answer": f"{len(rows)} truck(s) are currently in transit.",
            "data": {"trucks_in_transit": rows},
            "read_only_verified": True,
        }

    if "discrepancy" in q and "wagon" in q:
        wagons = (
            db.query(RailwayWagon)
            .filter(RailwayWagon.operation_id.in_(active_operations), RailwayWagon.status != 'CANCELLED', (RailwayWagon.shortage_bags > 0) | (RailwayWagon.excess_bags > 0))
            .all()
        )
        rows = [
            {
                "wagon_number": w.wagon_number,
                "expected_bags": w.expected_bags,
                "actual_bags": w.actual_bags,
                "shortage_bags": w.shortage_bags,
                "excess_bags": w.excess_bags,
            }
            for w in wagons
        ]
        return {
            "answer": f"{len(rows)} wagon(s) have a recorded quantity discrepancy.",
            "data": {"discrepancy_wagons": rows},
            "read_only_verified": True,
        }

    if ("unbilled" in q or "not billed" in q) and "workslip" in q:
        ws = db.query(Workslip).filter(Workslip.status == "APPROVED").all()
        rows = [
            {"workslip_number": w.workslip_number, "date": w.workslip_date.isoformat(), "amount": str(w.total_amount)}
            for w in ws
        ]
        return {
            "answer": f"{len(rows)} approved workslip(s) are pending billing.",
            "data": {"unbilled_workslips": rows},
            "read_only_verified": True,
        }

    if "expenditure" in q or "month" in q or "bill" in q:
        total_exp = (
            db.query(func.coalesce(func.sum(Bill.net_payable_amount), Decimal("0.00")))
            .filter(Bill.bill_date >= month_start, Bill.status != "CANCELLED")
            .scalar()
        ) or Decimal("0.00")
        return {
            "answer": f"Total billed net payable expenditure since {month_start.isoformat()} is INR {Decimal(str(total_exp)):,.2f}.",
            "data": {"month_start": month_start.isoformat(), "total_expenditure": str(total_exp)},
            "read_only_verified": True,
        }

    if "duplicate" in q:
        dups = (
            db.query(
                HandlingTransaction.operation_id,
                HandlingTransaction.wagon_id,
                HandlingTransaction.gang_id,
                HandlingTransaction.activity_type_id,
                HandlingTransaction.actual_bags,
                func.count(HandlingTransaction.id).label("cnt"),
            )
            .filter(HandlingTransaction.approval_status != "CANCELLED", HandlingTransaction.operation_id.in_(active_operations))
            .group_by(
                HandlingTransaction.operation_id,
                HandlingTransaction.wagon_id,
                HandlingTransaction.gang_id,
                HandlingTransaction.activity_type_id,
                HandlingTransaction.actual_bags,
            )
            .having(func.count(HandlingTransaction.id) > 1)
            .all()
        )
        rows = [
            {
                "operation_id": r[0],
                "wagon_id": r[1],
                "gang_id": r[2],
                "activity_type_id": r[3],
                "actual_bags": r[4],
                "occurrences": r[5],
            }
            for r in dups
        ]
        return {
            "answer": f"Found {len(rows)} potential duplicate handling transaction group(s) for review.",
            "data": {"potential_duplicates": rows},
            "read_only_verified": True,
        }

    if "longer" in q or "delay" in q:
        ops = (
            db.query(Operation)
            .filter(Operation.status.in_(["IN_PROGRESS", "DRAFT", "RETURNED"]))
            .order_by(Operation.operation_date.asc())
            .limit(10)
            .all()
        )
        rows = [
            {
                "operation_number": o.operation_number,
                "date": o.operation_date.isoformat(),
                "status": o.status,
                "expected_bags": o.expected_bags,
                "actual_physical_bags": o.actual_physical_bags,
            }
            for o in ops
        ]
        return {
            "answer": f"{len(rows)} open operation(s) are still pending completion (oldest first).",
            "data": {"open_operations": rows},
            "read_only_verified": True,
        }

    return {
        "answer": (
            "I can answer read-only questions from your live operational database, such as: "
            "today's handled bags, pending wagons, available gangs, top gang today, trucks in transit, "
            "wagon discrepancies, approved unbilled workslips, monthly expenditure, potential duplicate transactions, "
            "or delayed operations."
        ),
        "data": {},
        "read_only_verified": True,
    }
