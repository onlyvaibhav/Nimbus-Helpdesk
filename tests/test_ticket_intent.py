"""Keep casual leave requests from creating support tickets."""

from app.agent import _is_explicit_ticket_request


def test_clear_ticket_request_allows_ticket_tool() -> None:
    assert _is_explicit_ticket_request("Please raise a ticket for me.")


def test_leave_request_does_not_allow_ticket_tool() -> None:
    assert not _is_explicit_ticket_request("I want a casual leave.")


def test_leave_balance_question_does_not_allow_ticket_tool() -> None:
    assert not _is_explicit_ticket_request("Tell me about my leave.")
