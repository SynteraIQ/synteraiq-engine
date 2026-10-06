"""Read the checked-in agent specifications for the authenticated agent catalog."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import TypedDict

logger = logging.getLogger(__name__)
AGENT_SPEC_DIRECTORY = Path(__file__).resolve().parent


class AgentSpec(TypedDict):
    id: str
    name: str
    kind: str
    purpose: str
    inputs: list[str]
    loop_steps: list[str]
    boundaries: list[str]
    output: str


def load_agent_specs() -> list[AgentSpec]:
    """Load agent descriptions and observable execution steps from agent.md files."""
    specs = [
        parsed
        for spec_path in sorted(AGENT_SPEC_DIRECTORY.glob("*/agent.md"))
        if (parsed := _parse_agent_spec(spec_path)) is not None
    ]
    return sorted(specs, key=lambda spec: (spec["kind"] != "planner", spec["id"]))


def _parse_agent_spec(spec_path: Path) -> AgentSpec | None:
    try:
        markdown = spec_path.read_text(encoding="utf-8")
    except OSError:
        logger.exception("Could not read agent specification", extra={"path": str(spec_path)})
        return None

    title, sections = _parse_sections(markdown)
    kind = sections.get("classification", "").strip().lower()
    purpose = _clean_text(sections.get("purpose", ""))
    inputs = _parse_bullet_list(sections.get("inputs", ""))
    loop_steps = _parse_numbered_list(sections.get("observable execution loop", ""))
    boundaries = _parse_bullet_list(sections.get("boundaries", ""))
    output = _clean_text(sections.get("output", ""))

    if not title or kind not in {"planner", "specialist"} or not purpose or not inputs or not loop_steps:
        logger.warning(
            "Skipping incomplete agent specification",
            extra={"path": str(spec_path)},
        )
        return None

    return {
        "id": spec_path.parent.name,
        "name": title,
        "kind": kind,
        "purpose": purpose,
        "inputs": inputs,
        "loop_steps": loop_steps,
        "boundaries": boundaries,
        "output": output,
    }


def _parse_sections(markdown: str) -> tuple[str, dict[str, str]]:
    title = ""
    active_section = ""
    sections: dict[str, list[str]] = {}

    for line in markdown.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
        elif line.startswith("## "):
            active_section = line[3:].strip().lower()
            sections[active_section] = []
        elif active_section:
            sections[active_section].append(line)

    return title, {
        section: "\n".join(lines).strip()
        for section, lines in sections.items()
    }


def _parse_numbered_list(section: str) -> list[str]:
    items: list[str] = []
    for line in section.splitlines():
        match = re.match(r"\s*\d+\.\s+(.+)", line)
        if match:
            items.append(_clean_text(match.group(1)))
        elif items and line.strip():
            items[-1] = f"{items[-1]} {_clean_text(line)}"
    return items


def _parse_bullet_list(section: str) -> list[str]:
    items: list[str] = []
    for line in section.splitlines():
        match = re.match(r"\s*[-*]\s+(.+)", line)
        if match:
            items.append(_clean_text(match.group(1)))
        elif items and line.strip():
            items[-1] = f"{items[-1]} {_clean_text(line)}"
    return items


def _clean_text(value: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", value)
    text = re.sub(r"`(.+?)`", r"\1", text)
    return " ".join(text.split())
