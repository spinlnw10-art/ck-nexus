from __future__ import annotations

import os

import uvicorn

from creator_app.api import create_app
from creator_app.unified_control import install_unified_control

app = install_unified_control(create_app())


def main() -> None:
    uvicorn.run(
        app,
        # Bind with the exact host validated by Settings.validate_startup().
        host=app.state.settings.bind_host,
        port=int(os.getenv("PORT", "8000")),
    )


if __name__ == "__main__":
    main()
