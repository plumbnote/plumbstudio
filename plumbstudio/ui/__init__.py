"""Native Qt 6 desktop UI for PlumbStudio."""

__all__ = ["main", "PlumbStudioMainWindow"]


def __getattr__(name: str):
    # Lazy imports keep ``python -m plumbstudio.ui.app`` free of runpy warnings.
    if name == "main":
        from .app import main

        return main
    if name == "PlumbStudioMainWindow":
        from .main_window import PlumbStudioMainWindow

        return PlumbStudioMainWindow
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
