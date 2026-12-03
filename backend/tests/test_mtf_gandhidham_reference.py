"""Published SOR controls, not evidence of an awarded rate or a live claim.

Source: supplied 84-page Gandhidham MTF dated 24 April 2025, pp.15,
63–67, 81–83. Tender examples 60/100/120 are illustrative, not the award.
"""
from decimal import Decimal
import pytest
from app.services.billing import calculate_line_amount, compute_effective_rate


@pytest.mark.parametrize('percent,rate,amount', [('60','169.2000','1692.00'),('100','282.0000','2820.00'),('120','338.4000','3384.00')])
def test_published_direct_loading_sor_and_gem_percentage(percent,rate,amount):
    # SOR item 1(b), 50kg column, p.63; no extra GST is added here.
    effective=compute_effective_rate(Decimal('282'),'SOR_OF_PERCENT',Decimal(percent))
    quantity,total=calculate_line_amount(unit_of_measurement='PER_100_BAGS',bags=1000,weight_mt=Decimal('50'),rate=effective)
    assert effective==Decimal(rate)
    assert quantity==10 and total==Decimal(amount)


@pytest.mark.parametrize('base,total', [('616','1848.00'),('352','1056.00')])
def test_item_6_preserves_the_published_per_ten_mt_unit(base,total):
    # p.66: distinct contract-labour and departmental-labour cases; do not select
    # one automatically. Eligibility/approval for item 6 is a separate gate.
    quantity,amount=calculate_line_amount(unit_of_measurement='PER_10_MT',bags=600,weight_mt=Decimal('30'),rate=Decimal(base))
    assert quantity==3 and amount==Decimal(total)


def test_mt_km_quantity_matches_its_unit_and_amount():
    quantity,amount=calculate_line_amount(unit_of_measurement='PER_MT_KM',bags=1000,weight_mt=Decimal('50'),distance_km=Decimal('5'),rate=Decimal('2'))
    assert quantity==Decimal('250')
    assert amount==Decimal('500')
    assert quantity*2==amount
