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


def format_inr(value: Any) -> str:
    """Format amounts using INR-friendly units (₹, Lakhs, Crores)."""
    amount = Decimal(str(value or 0))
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
    """Return the first 4-digit year that looks like a fiscal year."""
    if not text:
        return None
    match = re.search(r"\b(20[2-9][0-9])\b", text)
    if match:
        try:
            return int(match.group(1))
        except ValueError:
            return None
    return None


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
