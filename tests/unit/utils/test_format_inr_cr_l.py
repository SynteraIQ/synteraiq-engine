"""Tests for format_inr_cr_l (Indian ₹10Cr58L style)."""

from decimal import Decimal

import pytest

from core_platform.utils.currency_utils import format_inr_cr_l


def test_10cr58l_from_rupees():
    assert format_inr_cr_l(Decimal("105800000"), currency_unit="INR") == "₹10Cr58L"


def test_10cr58l_from_lacs():
    assert format_inr_cr_l(Decimal("1058"), currency_unit="LACS") == "₹10Cr58L"


def test_sub_lakh_grouped():
    assert format_inr_cr_l(Decimal("99000"), currency_unit="INR") == "₹99,000"


def test_lakhs_only():
    assert format_inr_cr_l(Decimal("150000"), currency_unit="INR") == "₹1.5L"


def test_exact_one_crore():
    assert format_inr_cr_l(Decimal("10000000"), currency_unit="INR") == "₹1Cr"


def test_zero():
    assert format_inr_cr_l(Decimal("0"), currency_unit="INR") == "₹0"
    assert format_inr_cr_l(None, currency_unit="INR") == "₹0"


def test_negative():
    assert format_inr_cr_l(Decimal("-105800000"), currency_unit="INR") == "-₹10Cr58L"
