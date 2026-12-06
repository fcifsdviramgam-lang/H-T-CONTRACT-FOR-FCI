"""Page 67 Item 7 and page 81 distance-note arithmetic; illustrative award only."""
from decimal import Decimal

import pytest

from app.services.billing import calculate_item7_transport


SOR = {
    "first_five_per_mt": Decimal("46.90"),
    "five_to_ten_per_mt_km": Decimal("5.78"),
    "ten_to_twenty_per_mt_km": Decimal("3.05"),
    "twenty_to_forty_per_mt_km": Decimal("0.57"),
}


@pytest.mark.parametrize("distance,expected_distance,expected_base", [
    ("0.6", "1", "46.90"),
    ("5", "5", "46.90"),
    ("5.25", "5.5", "49.79"),
    ("10", "10", "75.80"),
    ("15", "15", "91.05"),
    ("20", "20", "106.30"),
    ("40", "40", "117.70"),
])
def test_progressive_item7_bands(distance, expected_distance, expected_base):
    payable, amount = calculate_item7_transport(
        loaded_weight_mt=Decimal("1"), certified_distance_km=Decimal(distance),
        awarded_percentage=Decimal("100"), **SOR,
    )
    assert payable == Decimal(expected_distance)
    assert amount == Decimal(expected_base)


def test_reference_example_uses_one_awarded_percentage():
    payable, amount = calculate_item7_transport(
        loaded_weight_mt=Decimal("20"), certified_distance_km=Decimal("15"),
        awarded_percentage=Decimal("120"), **SOR,
    )
    assert payable == Decimal("15")
    assert amount == Decimal("2185.20")


@pytest.mark.parametrize("weight,distance,percentage", [
    ("0", "15", "100"), ("20", "0", "100"),
    ("20", "40.1", "100"), ("20", "15", "-1"),
])
def test_invalid_or_unpriced_transport_is_rejected(weight, distance, percentage):
    with pytest.raises(ValueError):
        calculate_item7_transport(
            loaded_weight_mt=Decimal(weight), certified_distance_km=Decimal(distance),
            awarded_percentage=Decimal(percentage), **SOR,
        )
