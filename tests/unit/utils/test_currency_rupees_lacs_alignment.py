"""AOP planned amounts are absolute rupees; BudgetAllocation stores INR as lakhs — conversion is fixed-scale."""

from decimal import Decimal

from core_platform.utils.currency_utils import to_absolute, to_display


def test_rupees_to_lacs_for_budget_row():
    """₹5,00,000 (five lakh rupees) = 5.00 in lakh display unit."""
    rupees = Decimal("500000")
    lacs = to_display(rupees, "LACS")
    assert lacs == Decimal("5")


def test_lacs_to_rupees_round_trip():
    lac = Decimal("12.5")
    rupees = to_absolute(lac, "LACS")
    assert rupees == Decimal("1250000")
    assert to_display(rupees, "LACS") == lac


def test_single_rupee_is_fractional_lakh():
    assert to_display(Decimal("1"), "LACS") == Decimal("0.00001")
