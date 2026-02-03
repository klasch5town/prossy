"""Centralized logging configuration for Prossy.

This module sets up logging for the entire application, including:
- Console logging for immediate feedback
- File logging for persistent error tracking
- Automatic log rotation to prevent excessive disk usage
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional


def setup_logging(
    log_level: str = "INFO",
    log_file: Optional[Path] = None,
    console_output: bool = False,
) -> None:
    """
    Configure logging for the Prossy application.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file. If None, uses default location.
        console_output: Whether to also output logs to console (for debugging)
    """
    # Determine log file path
    if log_file is None:
        # Default to user's config directory
        if sys.platform == "win32":
            log_dir = Path.home() / "AppData" / "Local" / "prossy" / "logs"
        else:
            log_dir = Path.home() / ".config" / "prossy" / "logs"

        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "prossy.log"
    else:
        # Ensure parent directory exists
        log_file.parent.mkdir(parents=True, exist_ok=True)

    # Convert log level string to logging constant
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # Create formatter
    formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Remove existing handlers to avoid duplicates
    root_logger.handlers.clear()

    # File handler with rotation (max 5MB per file, keep 5 backup files)
    file_handler = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"  # 5 MB
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    # Console handler (only if requested, for debugging)
    if console_output:
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

    # Log the initialization
    logging.info(f"Logging initialized - Level: {log_level}, File: {log_file}")


def get_log_file_path() -> Path:
    """
    Get the default log file path.

    Returns:
        Path to the log file
    """
    if sys.platform == "win32":
        log_dir = Path.home() / "AppData" / "Local" / "prossy" / "logs"
    else:
        log_dir = Path.home() / ".config" / "prossy" / "logs"

    return log_dir / "prossy.log"


def get_recent_errors(num_lines: int = 50) -> list[str]:
    """
    Retrieve recent error messages from the log file.

    Args:
        num_lines: Number of recent lines to retrieve

    Returns:
        List of recent log lines containing errors
    """
    log_file = get_log_file_path()

    if not log_file.exists():
        return []

    try:
        with open(log_file, "r", encoding="utf-8") as f:
            all_lines = f.readlines()
            # Get last num_lines
            recent_lines = (
                all_lines[-num_lines:] if len(all_lines) > num_lines else all_lines
            )
            # Filter for ERROR and CRITICAL level messages
            error_lines = [
                line.strip()
                for line in recent_lines
                if " - ERROR - " in line or " - CRITICAL - " in line
            ]
            return error_lines
    except Exception:
        return []
