"""Prossy - A command-line RSS feed reader."""

# Version is managed in pyproject.toml and accessed via importlib.metadata
try:
    from importlib.metadata import version

    __version__ = version("prossy")
except Exception:
    # Fallback version during development
    __version__ = "1.2.0-dev"

__author__ = "Your Name"
__email__ = "your.email@example.com"
