"""Launch either the FastAPI web UI or the fallback Streamlit UI."""

import os
import subprocess
import sys

from app.config import UI


def main() -> None:
    """Select the UI backend from the UI environment variable."""
    mode = (os.getenv("UI") or UI or "web").strip().lower()
    if mode == "streamlit":
        cmd = [
            sys.executable, "-m", "streamlit", "run", "app/main.py",
            "--server.address=0.0.0.0", "--server.port=7860", "--server.headless=true",
        ]
    else:
        cmd = [
            sys.executable, "-m", "uvicorn", "app.web.api:app",
            "--host", "0.0.0.0", "--port", "7860",
        ]
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
