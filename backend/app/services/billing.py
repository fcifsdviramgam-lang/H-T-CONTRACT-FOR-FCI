from decimal import Decimal, ROUND_HALF_UP, ROUND_FLOOR
from typing import Optional


def apply_rounding(amount: Decimal, rounding_rule: str = "NEAREST_PAISA") -> Decimal:
    if rounding_rule == "NEAREST_RUPEE":
        return amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP).quantize(Decimal("0.01"))
    if rounding_rule == "FLOOR_RUPEE":
        return amount.quantize(Decimal("1"), rounding=ROUND_FLOOR).quantize(Decimal("0.01"))
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_effective_rate(
    base_rate: Decimal,
    rate_mode: str = "FIXED",
    sor_percent_adjustment: Decimal = Decimal("0.0000"),
) -> Decimal:
    """Computes effective rate for fixed rates or SOR +/- percentage adjustments using Decimal precision."""
    base = Decimal(str(base_rate))
    if rate_mode.upper() in ("SOR_PERCENT", "SOR_OF_PERCENT"):
        pct = Decimal(str(sor_percent_adjustment))
        multiplier = pct / Decimal("100")
        if rate_mode.upper() == "SOR_PERCENT":
            multiplier += Decimal("1")
        if multiplier < 0:
            raise ValueError("Effective rate cannot be negative.")
        return (base * multiplier).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    if rate_mode.upper() != "FIXED":
        raise ValueError("Unsupported rate mode.")
    return base.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def calculate_line_amount(
    *,
    unit_of_measurement: str,
    bags: int,
    weight_mt: Decimal,
    rate: Decimal,
    distance_km: Optional[Decimal] = None,
    count_units: Decimal = Decimal("1"),
    rounding_rule: str = "NEAREST_PAISA",
) -> tuple[Decimal, Decimal]:
    """
    Returns (billable_quantity, calculated_amount) using strictly Decimal arithmetic.
    Supported units:
      PER_BAG, PER_100_BAGS, PER_1000_BAGS, PER_QUINTAL, PER_MT, PER_10_MT,
      PER_TRUCK, PER_TRIP, PER_MT_KM, PER_WAGON, CUSTOM
    """
    d_bags = Decimal(str(bags))
    d_wt = Decimal(str(weight_mt))
    d_rate = Decimal(str(rate))
    unit = unit_of_measurement.upper()

    if unit == "PER_BAG":
        qty = d_bags
        raw = qty * d_rate
    elif unit == "PER_100_BAGS":
        qty = d_bags / Decimal("100")
        raw = qty * d_rate
    elif unit == "PER_1000_BAGS":
        qty = d_bags / Decimal("1000")
        raw = qty * d_rate
    elif unit == "PER_QUINTAL":
        qty = d_wt * Decimal("10")  # 1 MT = 10 Quintals
        raw = qty * d_rate
    elif unit == "PER_MT":
        qty = d_wt
        raw = qty * d_rate
    elif unit == "PER_10_MT":
        qty = d_wt / Decimal("10")
        raw = qty * d_rate
    elif unit == "PER_MT_KM":
        dist = Decimal(str(distance_km or Decimal("0")))
        qty = d_wt * dist
        raw = qty * d_rate
    elif unit in ("PER_TRUCK", "PER_TRIP", "PER_WAGON", "CUSTOM"):
        qty = Decimal(str(count_units))
        raw = qty * d_rate
    else:
        raise ValueError("Unsupported billing unit.")

    return qty.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP), apply_rounding(raw, rounding_rule)


def calculate_bill_totals(
    *,
    gross_amount: Decimal,
    gst_percent: Decimal = Decimal("0"),
    tds_percent: Decimal = Decimal("0"),
    other_statutory_deductions: Decimal = Decimal("0"),
    authorized_recoveries: Decimal = Decimal("0"),
    penalties: Decimal = Decimal("0"),
    previous_adjustments: Decimal = Decimal("0"),
    rounding_rule: str = "NEAREST_PAISA",
) -> dict:
    gross = apply_rounding(Decimal(str(gross_amount)), rounding_rule)
    gst_amt = apply_rounding(gross * Decimal(str(gst_percent)) / Decimal("100"), rounding_rule)
    tds_amt = apply_rounding(gross * Decimal(str(tds_percent)) / Decimal("100"), rounding_rule)
    other_ded = apply_rounding(Decimal(str(other_statutory_deductions)), rounding_rule)
    recoveries = apply_rounding(Decimal(str(authorized_recoveries)), rounding_rule)
    pen = apply_rounding(Decimal(str(penalties)), rounding_rule)
    prev_adj = apply_rounding(Decimal(str(previous_adjustments)), rounding_rule)

    net = apply_rounding(
        gross + gst_amt - tds_amt - other_ded - recoveries - pen + prev_adj,
        rounding_rule,
    )
    return {
        "gross_amount": gross,
        "gst_amount": gst_amt,
        "tds_amount": tds_amt,
        "other_statutory_deductions": other_ded,
        "authorized_recoveries": recoveries,
        "penalties": pen,
        "previous_adjustments": prev_adj,
        "net_payable_amount": net,
    }
