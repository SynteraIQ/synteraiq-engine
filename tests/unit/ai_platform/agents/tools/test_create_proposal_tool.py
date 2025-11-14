import pytest

from ai_platform.agents.tools.proposals import CreateProposalTool


@pytest.mark.parametrize(
    "message,expected",
    [
        (
            "create proposal unbudgeted with name Mamamia description \"New production line\" "
            "justification because we need more capacity amount 120k payback ROI 18 months "
            "start date 2025-01-01 end date 2025-12-31",
            {
                "category": "unbudgeted",
                "name": "Mamamia",
                "description": "New production line",
                "justification": "because we need more capacity",
                "amount": 120000.0,
                "payback_roi": "18 months",
                "proposed_start_date": "2025-01-01",
                "proposed_end_date": "2025-12-31",
            },
        ),
        (
            "Please create proposal budgeted titled \"Data Center Refresh\" total budget 4M "
            "amount 2.5M proposed start date 2025-02-01 proposed end date 2026-03-01 "
            "description Upgrade all core racks justification due to growth payback 3 years",
            {
                "category": "budgeted",
                "name": "Data Center Refresh",
                "description": "Upgrade all core racks",
                "justification": "due to growth",
                "amount": 2_500_000.0,
                "total_budget": 4_000_000.0,
                "proposed_start_date": "2025-02-01",
                "proposed_end_date": "2026-03-01",
                "payback_roi": "3 years",
            },
        ),
    ],
)
def test_match_intent_populates_initial_data(message: str, expected: dict[str, object]) -> None:
    tool = CreateProposalTool()

    payload = tool.match_intent(message)

    assert payload is not None
    initial_data = payload.get("initial_data")
    assert initial_data, "initial_data should be populated"

    for key, value in expected.items():
        assert initial_data.get(key) == value, f"{key} mismatch"


def test_match_intent_returns_none_without_create_keyword() -> None:
    tool = CreateProposalTool()

    payload = tool.match_intent("Can you show proposals with amount 5k?")

    assert payload is None

