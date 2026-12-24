"""Simple terminal chat that uses the same pipeline as the future UI."""

import asyncio

from app.config import DEFAULT_EMPLOYEE_ID
from app.pipeline import handle_message


async def chat() -> None:
    """Read questions until the user types quit."""
    employee_id = DEFAULT_EMPLOYEE_ID
    history: list[dict[str, str]] = []
    print(f"Nimbus Helpdesk (employee {employee_id}). Type 'quit' to exit.")
    while True:
        question = input("You: ").strip()
        if question.lower() in {"quit", "exit"}:
            return
        result = await handle_message(question, employee_id, history)
        provider = result.provider or "Code guard / unavailable"
        print(f"Helpdesk ({provider}): {result.answer}\n")
        if result.verdict == "error":
            print(f"Debug error type: {result.debug.get('error', 'unknown')}\n")
        history.extend([
            {"role": "user", "content": question},
            {"role": "assistant", "content": result.answer},
        ])
        history = history[-12:]


def main() -> None:
    """Start the asynchronous terminal loop."""
    asyncio.run(chat())


if __name__ == "__main__":
    main()
