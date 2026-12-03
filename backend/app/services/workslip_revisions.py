from decimal import Decimal
from fastapi import HTTPException
from app.models import Workslip, WorkslipItem, WorkslipTransactionLink, HandlingTransaction
from app.services.billing import calculate_line_amount
from app.services.audit import write_audit_log


def correction_links(db, transaction, new_bags):
    links = db.query(WorkslipTransactionLink).filter(WorkslipTransactionLink.handling_transaction_id == transaction.id, WorkslipTransactionLink.is_active == True).all()
    for link in links:
        slip = db.get(Workslip, link.workslip_id)
        if slip.status not in ("DRAFT", "RETURNED") or slip.is_locked:
            raise HTTPException(status_code=409, detail="Source is included in a verified, approved or billed workslip. Cancel/revise the financial document before correcting its source.")
    used = sum(link.included_bags for link in links)
    if len(links) > 1 and new_bags < used:
        raise HTTPException(status_code=409, detail="Quantity is split across multiple draft workslips. Revise/cancel those partial selections before reducing the source quantity.")
    return links


def refresh_draft_slips(db, transaction, links, previous_bags, user, reason):
    if len(links) == 1 and links[0].included_bags == previous_bags:
        links[0].included_bags = transaction.actual_bags
    for source_link in links:
        if source_link.included_bags > transaction.actual_bags:
            source_link.included_bags = transaction.actual_bags
    db.flush()
    for slip_id in sorted({link.workslip_id for link in links}):
        slip = db.get(Workslip, slip_id)
        before = {"bags": slip.total_bags, "weight_mt": str(slip.total_weight_mt), "amount": str(slip.total_amount), "version": slip.version}
        slip.total_bags = 0
        slip.total_weight_mt = Decimal("0")
        slip.total_amount = Decimal("0")
        for item in slip.items:
            entries = db.query(WorkslipTransactionLink, HandlingTransaction).join(HandlingTransaction, HandlingTransaction.id == WorkslipTransactionLink.handling_transaction_id).filter(WorkslipTransactionLink.workslip_item_id == item.id, WorkslipTransactionLink.is_active == True).all()
            bags, weight = 0, Decimal("0")
            ids = set()
            for link, txn in entries:
                link.included_weight_mt = (Decimal(txn.weight_mt) * Decimal(link.included_bags) / Decimal(max(txn.actual_bags, 1))).quantize(Decimal("0.0001"))
                bags += link.included_bags
                weight += link.included_weight_mt
                ids.add(txn.wagon_id if item.unit_of_measurement == "PER_WAGON" else txn.truck_id if item.unit_of_measurement == "PER_TRUCK" else txn.truck_trip_id if item.unit_of_measurement == "PER_TRIP" else txn.id)
            item.bags_count = bags
            item.weight_mt = weight
            item.quantity, item.calculated_amount = calculate_line_amount(unit_of_measurement=item.unit_of_measurement, bags=bags, weight_mt=weight, rate=item.applicable_rate, distance_km=item.distance_km, count_units=Decimal(len(ids)), rounding_rule=slip.contract.rounding_rule)
            slip.total_bags += bags
            slip.total_weight_mt += weight
            slip.total_amount += item.calculated_amount
        slip.version += 1
        write_audit_log(db, user=user, action="WORKSLIP_DRAFT_REFRESHED", entity_type="WORKSLIP", entity_id=slip.id,
            previous_value=before, updated_value={"bags": slip.total_bags, "weight_mt": str(slip.total_weight_mt), "amount": str(slip.total_amount), "version": slip.version}, reason=reason)
