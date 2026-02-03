"""Starred items management for RSS Feed Reader.

This module handles starring of feed items and manages the markdown file storage
with configurable folder structure and naming conventions.
"""

import calendar
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from .configuration import ConfigManager, StarredConfig

logger = logging.getLogger(__name__)


class StarredManager:
    """Manages starred feed items and their storage."""

    def __init__(self, config_manager: ConfigManager):
        """Initialize starred manager.

        Args:
            config_manager: Configuration manager instance
        """
        self.config_manager = config_manager
        self.starred_config = config_manager.config.starred

    def star_item(
        self,
        item_title: str,
        item_url: str,
        feed_name: str,
        published_date: Optional[str] = None,
    ) -> bool:
        """Star a feed item and save it to markdown.

        Args:
            item_title: Title of the feed item
            item_url: URL of the feed item
            feed_name: Name of the source feed
            published_date: Published date of the item (optional)

        Returns:
            True if successful, False otherwise
        """
        if not self.starred_config.enabled:
            logger.info("Starred items feature is disabled")
            return False

        try:
            # Get current date for file organization
            now = datetime.now()

            # Create folder structure
            base_path = Path(self.starred_config.base_path)
            year_folder = self._format_year_folder(now)
            month_folder = self._format_month_folder(now)

            folder_path = base_path / year_folder / month_folder
            folder_path.mkdir(parents=True, exist_ok=True)

            # Create markdown file path
            file_name = self._format_file_name(now)
            file_path = folder_path / f"{file_name}.md"

            # Create or append to markdown file
            self._write_to_markdown(
                file_path, now, item_title, item_url, feed_name, published_date
            )

            logger.info(f"Starred item saved to: {file_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to star item: {e}")
            return False

    def _format_year_folder(self, date: datetime) -> str:
        """Format year folder name based on configuration.

        Args:
            date: Date to format

        Returns:
            Formatted year folder name
        """
        format_str = self.starred_config.year_folder_format
        return format_str.replace("YYYY", date.strftime("%Y"))

    def _format_month_folder(self, date: datetime) -> str:
        """Format month folder name based on configuration.

        Args:
            date: Date to format

        Returns:
            Formatted month folder name
        """
        format_str = self.starred_config.month_folder_format

        # Replace format tokens in correct order (longer patterns first)
        formatted = format_str.replace("MMM", date.strftime("%b"))
        formatted = formatted.replace("MM", date.strftime("%m"))

        return formatted

    def _format_file_name(self, date: datetime) -> str:
        """Format file name based on configuration.

        Args:
            date: Date to format

        Returns:
            Formatted file name (without extension)
        """
        format_str = self.starred_config.file_name_format

        # Replace format tokens in correct order (longer patterns first)
        formatted = format_str.replace("YYYY", date.strftime("%Y"))
        formatted = formatted.replace("DDD", date.strftime("%a"))
        formatted = formatted.replace("MM", date.strftime("%m"))
        formatted = formatted.replace("DD", date.strftime("%d"))

        return formatted

    def _write_to_markdown(
        self,
        file_path: Path,
        date: datetime,
        title: str,
        url: str,
        feed_name: str,
        published_date: Optional[str] = None,
    ) -> None:
        """Write or append starred item to markdown file.

        Args:
            file_path: Path to the markdown file
            date: Date for the headline
            title: Item title
            url: Item URL
            feed_name: Source feed name
            published_date: Published date of the item
        """
        # Check if file exists
        file_exists = file_path.exists()

        # Prepare the content
        if not file_exists:
            # Create new file with headline
            headline = f"# {date.strftime('%Y-%m-%d')}\n\n"
            content = headline
        else:
            content = ""

        # Format the list item
        published_info = (
            f" (Published: {published_date})"
            if published_date and published_date != "Unknown"
            else ""
        )
        list_item = f"- [{title}]({url}) - *{feed_name}*{published_info}\n"

        content += list_item

        # Write to file
        mode = "a" if file_exists else "w"
        with open(file_path, mode, encoding="utf-8") as f:
            f.write(content)

    def get_starred_file_path(self, date: Optional[datetime] = None) -> Path:
        """Get the path to the starred file for a given date.

        Args:
            date: Date to get path for (default: today)

        Returns:
            Path to the markdown file
        """
        if date is None:
            date = datetime.now()

        base_path = Path(self.starred_config.base_path)
        year_folder = self._format_year_folder(date)
        month_folder = self._format_month_folder(date)
        file_name = self._format_file_name(date)

        return base_path / year_folder / month_folder / f"{file_name}.md"
