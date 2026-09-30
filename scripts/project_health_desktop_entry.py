"""PyInstaller entry point for the Windows desktop application."""

from project_health.desktop_app import main


if __name__ == "__main__":
    raise SystemExit(main())
