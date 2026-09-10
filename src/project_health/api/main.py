"""Minimal local API entry point for the project skeleton."""

from fastapi import FastAPI

app = FastAPI(
    title="Open Source Project Health API",
    version="0.1.0",
    description="Local development API for project activity and health analysis.",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return a lightweight readiness response."""

    return {"status": "ok"}
