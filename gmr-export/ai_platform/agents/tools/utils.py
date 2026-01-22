"""
Shared helper utilities for agent tools.

These helpers focus on lightweight data normalization so that tools can expose
consistent JSON payloads and human-friendly summaries without duplicating
formatting logic.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Dict, Iterable, Optional, Sequence


def decimal_to_float(value: Any) -> float:
    """Convert Decimal/str/numeric values to float safely."""
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


def format_inr(value: Any, unit: str = "lakhs") -> str:
    """
    Format amounts using INR-friendly units.

    Args:
        value: The numeric value to format
        unit: The unit the value is already in ('lakhs', 'crores', 'absolute')
              Default is 'lakhs' since database stores values in Lakhs.

    Returns:
        Formatted string like "₹100.00 L" or "₹10.00 Cr"
    """
    amount = Decimal(str(value or 0))

    if unit == "lakhs":
        # Value is already in Lakhs, just display with L suffix
        if amount == 0:
            return "₹0 L"
        return f"₹{float(amount):,.2f} L"
    elif unit == "crores":
        # Value is already in Crores, display with Cr suffix
        if amount == 0:
            return "₹0 Cr"
        return f"₹{float(amount):,.2f} Cr"
    else:
        # Absolute value - convert to appropriate unit
        crore = Decimal("10000000")
        lakh = Decimal("100000")
        if amount >= crore:
            return f"₹{amount / crore:.2f} Cr"
        if amount >= lakh:
            return f"₹{amount / lakh:.2f} L"
        return f"₹{amount:,.2f}"


def extract_phrase_after(
    text: str,
    keyword: str,
    *,
    max_tokens: int = 6,
    stop_words: Optional[Iterable[str]] = None,
) -> Optional[str]:
    """Extract a short phrase appearing after the given keyword."""
    if not text:
        return None

    lower_text = text.lower()
    keyword_lower = keyword.lower()
    idx = lower_text.find(keyword_lower)
    if idx == -1:
        return None

    tail = text[idx + len(keyword) :].strip(" :,-\n\t")
    if not tail:
        return None

    words = tail.split()
    collected: list[str] = []
    stop_set = {w.lower() for w in (stop_words or [])}
    for word in words:
        clean = word.strip(",.;:!?\"'")
        if not clean:
            continue
        if clean.lower() in stop_set:
            break
        collected.append(clean)
        if len(collected) >= max_tokens:
            break

    return " ".join(collected) if collected else None


def extract_first_fiscal_year(text: str) -> Optional[int]:
    """
    Return the first fiscal year found in the text.

    Handles various formats:
    - FY26, FY2026 → 2026
    - FY25, FY2025 → 2025
    - 2025, 2026 → direct year
    - "fiscal 2025" → 2025
    - "fiscal year 26" → 2026
    """
    if not text:
        return None

    # Try to extract fiscal year using comprehensive parser
    years = parse_fiscal_year_references(text)
    return years[0] if years else None


def parse_fiscal_year_references(text: str) -> list[int]:
    """
    Parse various fiscal year formats from text and return list of years.

    Supported formats:
    - FY26, FY2026, FY'26 → [2026]
    - FY25-26, FY2025-26, FY25-FY26, FY2025-FY2026 → [2025, 2026]
    - "fiscal year 2025" → [2025]
    - "fiscal 26" → [2026]
    - Plain years: 2024, 2025 → [2024], [2025]
    - Ranges: 2024-2025, 2024 to 2025 → [2024, 2025]

    Returns:
        List of fiscal years as 4-digit integers, sorted ascending
    """
    if not text:
        return []

    years: set[int] = set()
    text_lower = text.lower()

    # Pattern 1: FY range format - FY25-26, FY2025-26, FY25-FY26, FY2025-FY2026
    # Also handles: FY'25-26, FY'25-FY'26
    range_pattern = re.compile(
        r"fy['\s]*(\d{2,4})[\s]*[-–to]+[\s]*(?:fy['\s]*)?(\d{2,4})",
        re.IGNORECASE
    )
    for match in range_pattern.finditer(text):
        start_year = _normalize_year(match.group(1))
        end_year = _normalize_year(match.group(2))
        if start_year:
            years.add(start_year)
        if end_year:
            years.add(end_year)

    # Pattern 2: Single FY format - FY26, FY2026, FY'26
    single_fy_pattern = re.compile(
        r"fy['\s]*(\d{2,4})(?![0-9\-–])",
        re.IGNORECASE
    )
    for match in single_fy_pattern.finditer(text):
        year = _normalize_year(match.group(1))
        if year:
            years.add(year)

    # Pattern 3: "fiscal year 2025" or "fiscal 26"
    fiscal_pattern = re.compile(
        r"fiscal\s*(?:year)?\s*['\s]*(\d{2,4})",
        re.IGNORECASE
    )
    for match in fiscal_pattern.finditer(text):
        year = _normalize_year(match.group(1))
        if year:
            years.add(year)

    # Pattern 4: Plain year range - "2024-2025", "2024 to 2025", "2024 vs 2025"
    plain_range_pattern = re.compile(
        r"\b(20[2-9]\d)\s*[-–]?\s*(?:to|vs|versus|and)?\s*(20[2-9]\d)\b",
        re.IGNORECASE
    )
    for match in plain_range_pattern.finditer(text):
        try:
            years.add(int(match.group(1)))
            years.add(int(match.group(2)))
        except ValueError:
            pass

    # Pattern 5: Single 4-digit year (only if no other patterns matched)
    if not years:
        plain_year_pattern = re.compile(r"\b(20[2-9]\d)\b")
        for match in plain_year_pattern.finditer(text):
            try:
                years.add(int(match.group(1)))
            except ValueError:
                pass

    return sorted(years)


def _normalize_year(year_str: str) -> Optional[int]:
    """
    Normalize a 2 or 4 digit year string to a 4-digit year.

    - "26" or "25" → 2026 or 2025 (assumes 2000s)
    - "2026" or "2025" → 2026 or 2025
    """
    if not year_str:
        return None

    try:
        year_int = int(year_str)

        # 2-digit year: assume 2000s
        if 20 <= year_int <= 99:
            return 2000 + year_int

        # 4-digit year in valid range
        if 2020 <= year_int <= 2099:
            return year_int

        return None
    except ValueError:
        return None


def get_current_fiscal_year() -> int:
    """
    Get the current fiscal year based on Indian fiscal year (April to March).

    Uses the canonical implementation from core_platform.utils.fiscal_year.

    Fiscal year runs April to March:
    - Jan-Mar 2025 → FY2025
    - Apr-Dec 2025 → FY2026

    Returns:
        int: Current fiscal year (e.g., 2026 for FY2026)
    """
    from core_platform.utils.fiscal_year import get_current_fiscal_year as _get_current_fiscal_year
    return _get_current_fiscal_year()


def project_to_summary(project: Any) -> Dict[str, Any]:
    """
    Convert an AOPProject entity into a lightweight dictionary suitable for tool output.
    """
    if project is None:
        return {}

    department_name = None
    if getattr(project, "department_entity", None):
        department_name = getattr(project.department_entity, "name", None)

    years_data: list[Dict[str, Any]] = []
    years = sorted(getattr(project, "years", []) or [], key=lambda y: getattr(y, "fiscal_year", 0) or 0)
    for year in years:
        planned = decimal_to_float(getattr(year, "planned", 0))
        actuals = decimal_to_float(getattr(year, "actuals_till_date", 0))
        approved = decimal_to_float(getattr(year, "approved", 0))
        reserved = decimal_to_float(getattr(year, "reserved_amount", 0))
        available = decimal_to_float(getattr(year, "available_amount", 0))
        years_data.append(
            {
                "fiscal_year": getattr(year, "fiscal_year", None),
                "planned": planned,
                "actuals": actuals,
                "approved": approved,
                "reserved": reserved,
                "available": available,
                "planned_display": format_inr(planned),
                "actuals_display": format_inr(actuals),
                "approved_display": format_inr(approved),
                "reserved_display": format_inr(reserved),
                "available_display": format_inr(available),
            }
        )

    total_budget = decimal_to_float(getattr(project, "total_budget", 0))
    total_actuals = decimal_to_float(getattr(project, "total_actuals", 0))
    available_total = total_budget - total_actuals
    utilization = getattr(project, "budget_utilization", None)
    if utilization is not None:
        try:
            utilization = float(utilization)
        except (TypeError, ValueError):
            utilization = None

    return {
        "id": str(getattr(project, "id", "")),
        "project_no": getattr(project, "project_no", None),
        "name": getattr(project, "name", None),
        "status": getattr(project, "status", None),
        "department_name": department_name,
        "fiscal_year": getattr(project, "fiscal_year", None),
        "currency": getattr(project, "currency", "INR"),
        "total_budget": total_budget,
        "total_actuals": total_actuals,
        "total_available": available_total,
        "total_budget_display": format_inr(total_budget),
        "total_actuals_display": format_inr(total_actuals),
        "total_available_display": format_inr(available_total),
        "budget_utilization_percent": utilization,
        "year_allocations": years_data,
    }


def summarize_upload_history(records: Sequence[Dict[str, Any]]) -> str:
    """Produce a compact textual summary for upload history records."""
    if not records:
        return "I couldn't find any AOP upload history for that filter."

    lines: list[str] = []
    for record in records[:5]:
        file_name = record.get("original_filename") or record.get("filename", "Unknown file")
        uploaded_at = record.get("uploaded_at")
        uploader = record.get("uploader_name") or record.get("uploaded_by_name") or record.get("uploaded_by")
        status = record.get("status", "Unknown").title()
        projects_created = record.get("projects_created")
        projects_updated = record.get("projects_updated")
        projects_skipped = record.get("projects_skipped")

        lines.append(f"• {file_name} — {status}")
        if uploaded_at:
            lines.append(f"  Date: {uploaded_at}")
        if uploader:
            lines.append(f"  Uploaded by: {uploader}")
        parts: list[str] = []
        if projects_created:
            parts.append(f"{projects_created} created")
        if projects_updated:
            parts.append(f"{projects_updated} updated")
        if projects_skipped:
            parts.append(f"{projects_skipped} skipped")
        if parts:
            lines.append("  Activity: " + ", ".join(parts))
        lines.append("")

    remaining = max(len(records) - 5, 0)
    if remaining:
        lines.append(f"...and {remaining} more uploads.")

    return "\n".join(lines).strip()
