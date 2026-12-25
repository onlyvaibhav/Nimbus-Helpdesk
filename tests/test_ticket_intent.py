"""Require clear intent and useful details before creating support tickets."""

from app.agent import (
    TICKET_CLARIFICATION,
    _has_ticket_details,
    _is_explicit_ticket_request,
    _is_ticket_followup,
)


def test_clear_ticket_request_allows_ticket_tool() -> None:
    assert _is_explicit_ticket_request("Please raise a ticket for me.")
    assert _is_explicit_ticket_request("I want to raise a complaint.")
    assert _is_explicit_ticket_request("Please log a complain about my laptop.")


def test_leave_request_does_not_allow_ticket_tool() -> None:
    assert not _is_explicit_ticket_request("I want a casual leave.")


def test_leave_balance_question_does_not_allow_ticket_tool() -> None:
    assert not _is_explicit_ticket_request("Tell me about my leave.")


def test_ticket_request_without_issue_details_needs_clarification() -> None:
    assert _is_explicit_ticket_request("Raise a ticket for my laptop complaint.")
    assert not _has_ticket_details("Raise a ticket for my laptop complaint.")


def test_ticket_request_with_issue_details_can_be_created() -> None:
    assert _has_ticket_details("My laptop will not turn on. Please raise a ticket.")


def test_detailed_answer_to_ticket_clarification_is_a_ticket_followup() -> None:
    history = [
        {"role": "user", "content": "Raise a ticket for my laptop complaint."},
        {"role": "assistant", "content": TICKET_CLARIFICATION},
    ]
    assert _is_ticket_followup("It will not turn on since this morning.", history)
