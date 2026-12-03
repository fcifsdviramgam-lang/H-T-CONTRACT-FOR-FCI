"""Gandhidham tender RO GJ-26.0037.0/13/2025-Cont-RO GJ, 24 April 2025.
Partial verified schedule only; not an approved contract rate master.
"""
from decimal import Decimal

D = Decimal
BAG_RATES = {
    "I.1(a)": (99, 141, 213),
    "I.1(b)": (198, 282, 425),
    "I.3(i)(a)": (141, 224, 318),
    "I.3(i)(b)": (173, 249, 343),
    "I.8": (59, 81, 165),
}

def positive(value):
    n = D(str(value))
    if not n.is_finite() or n <= 0:
        raise ValueError("Expected positive finite quantity")
    return n

def bag_rate(item, weight_kg):
    weight = positive(weight_kg)
    if item not in BAG_RATES:
        raise ValueError("Item has no verified rate in this partial schedule")
    return D(BAG_RATES[item][0 if weight <= 42 else 1 if weight <= 52 else 2])

def handling_amount(item, bags, weight_kg, accepted_sor_percent):
    quantity = positive(bags)
    if quantity != quantity.to_integral_value():
        raise ValueError("Bag count must be integral")
    return quantity * bag_rate(item, weight_kg) * positive(accepted_sor_percent) / D(10000)

def transport_amount(distance_km, loaded_mt, accepted_sor_percent):
    """Item I.7 only; caller must establish route eligibility."""
    km = positive(distance_km)
    if km > 40:
        raise ValueError("Distance exceeds verified schedule")
    rate = D("46.90")
    for start, end, increment in [(5,10,"5.78"),(10,20,"3.05"),(20,40,"0.57")]:
        rate += max(D(0), min(km,D(end))-D(start))*D(increment)
    return rate * positive(loaded_mt) * positive(accepted_sor_percent) / D(100)
