"""Output formatter for RSS feed data.

This module provides functionality to format and display RSS feed data
in a user-friendly way using Rich library for colorful terminal output.
"""

import textwrap
from typing import Any, Dict, List, Optional

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text


class FeedFormatter:
    """Formatter class for RSS feed output."""

    def __init__(self):
        """Initialize the formatter with a Rich console."""
        self.console = Console()

    def display_feed_info(self, feed_info: Dict[str, str]) -> None:
        """
        Display basic feed information.

        Args:
            feed_info: Dictionary containing feed metadata.
        """
        title = Text(feed_info.get("title", "Unknown Feed"), style="bold blue")

        info_text = []
        if feed_info.get("description"):
            info_text.append(f"📝 {feed_info['description']}")
        if feed_info.get("link"):
            info_text.append(f"🔗 {feed_info['link']}")
        if feed_info.get("updated"):
            info_text.append(f"🕒 Last updated: {feed_info['updated']}")
        if feed_info.get("language"):
            info_text.append(f"🌐 Language: {feed_info['language']}")

        content = (
            "\n".join(info_text) if info_text else "No additional information available"
        )

        panel = Panel(content, title=title, border_style="blue", padding=(1, 2))

        self.console.print()
        self.console.print(panel)
        self.console.print()

    def display_entries(
        self, entries: List[Dict[str, str]], titles_only: bool = False
    ) -> None:
        """
        Display feed entries.

        Args:
            entries: List of feed entries to display.
            titles_only: If True, display only titles. Otherwise, display full entries.
        """
        if not entries:
            self.console.print("📭 No entries found in this feed.", style="yellow")
            return

        if titles_only:
            self._display_titles_only(entries)
        else:
            self._display_full_entries(entries)

    def _display_titles_only(self, entries: List[Dict[str, str]]) -> None:
        """
        Display only entry titles in a compact format.

        Args:
            entries: List of feed entries to display.
        """
        self.console.print(f"📰 Found {len(entries)} articles:", style="bold green")
        self.console.print()

        for i, entry in enumerate(entries, 1):
            title = entry.get("title", "No title")
            link = entry.get("link", "")
            published = entry.get("published", "")

            # Create title with numbering
            title_text = Text(f"{i:2d}. {title}", style="bright_blue")

            # Add publication date if available
            meta_info = []
            if published:
                meta_info.append(f"📅 {published}")
            if link:
                meta_info.append(f"🔗 {link}")

            self.console.print(title_text)
            if meta_info:
                meta_text = " | ".join(meta_info)
                self.console.print(f"    {meta_text}", style="dim")
            self.console.print()

    def _display_full_entries(self, entries: List[Dict[str, str]]) -> None:
        """
        Display full entry information including content.

        Args:
            entries: List of feed entries to display.
        """
        self.console.print(f"📰 Found {len(entries)} articles:", style="bold green")
        self.console.print()

        for i, entry in enumerate(entries, 1):
            self._display_single_entry(entry, i)

    def _display_single_entry(self, entry: Dict[str, str], index: int) -> None:
        """
        Display a single feed entry with full formatting.

        Args:
            entry: Dictionary containing entry data.
            index: Entry number for display.
        """
        title = entry.get("title", "No title")
        link = entry.get("link", "")
        author = entry.get("author", "")
        published = entry.get("published", "")
        content = entry.get("content", "No content available")

        # Create header with title and index
        header = Text(f"Article {index}: {title}", style="bold bright_blue")

        # Create metadata section
        metadata = []
        if author and author != "Unknown":
            metadata.append(f"👤 Author: {author}")
        if published:
            metadata.append(f"📅 Published: {published}")
        if link:
            metadata.append(f"🔗 Link: {link}")

        # Prepare content
        # Wrap content to fit terminal width
        content_lines = textwrap.fill(content, width=80).split("\n")
        content_text = "\n".join(content_lines[:5])  # Limit to first 5 lines

        if len(content_lines) > 5:
            content_text += "\n[...content truncated...]"

        # Combine all parts
        panel_content = []
        if metadata:
            panel_content.append("\n".join(metadata))
            panel_content.append("")  # Empty line

        panel_content.append(content_text)

        # Create and display panel
        panel = Panel(
            "\n".join(panel_content),
            title=header,
            border_style="cyan",
            padding=(1, 2),
            box=box.ROUNDED,
        )

        self.console.print(panel)
        self.console.print()

    def display_error(self, error_message: str) -> None:
        """
        Display an error message.

        Args:
            error_message: The error message to display.
        """
        error_panel = Panel(
            f"❌ {error_message}", title="Error", border_style="red", padding=(1, 2)
        )
        self.console.print()
        self.console.print(error_panel)
        self.console.print()

    def display_success(self, message: str) -> None:
        """
        Display a success message.

        Args:
            message: The success message to display.
        """
        """
        success_panel = Panel(
            f"✅ {message}",
            title="Success",
            border_style="green",
            padding=(1, 2)
        )
        self.console.print()
        self.console.print(success_panel)
        self.console.print()
        """
        print(
            f"✅ {message}",
        )

    def display_info(self, message: str) -> None:
        """
        Display an informational message.

        Args:
            message: The info message to display.
        """
        """
        info_panel = Panel(
            f"ℹ️  {message}",
            title="Info",
            border_style="blue",
            padding=(1, 2)
        )
        self.console.print()
        self.console.print(info_panel)
        self.console.print()
        """
        print(
            f"ℹ️  {message}",
        )

    def display_warning(self, message: str) -> None:
        """
        Display a warning message.

        Args:
            message: The warning message to display.
        """
        print(f"⚠️  {message}")

    def display_separator(self, title: str = "") -> None:
        """
        Display a separator line.

        Args:
            title: Optional title for the separator.
        """
        if title:
            self.console.print(Rule(title, style="blue"))
        else:
            self.console.print(Rule(style="dim"))

    def display_summary(
        self,
        feed_info: Dict[str, str],
        entry_count: int,
        unread_count: Optional[int] = None,
    ) -> None:
        """
        Display a summary of the feed reading operation.

        Args:
            feed_info: Dictionary containing feed metadata.
            entry_count: Number of entries processed.
            unread_count: Number of unread items remaining (optional).
        """
        summary_text = [
            f"📊 Summary:",
            f"   • Feed: {feed_info.get('title', 'Unknown')}",
            f"   • Articles processed: {entry_count}",
        ]

        if unread_count is not None:
            summary_text.append(f"   • Unread articles remaining: {unread_count}")

        summary_text.append(f"   • Last updated: {feed_info.get('updated', 'Unknown')}")

        self.console.print()
        self.display_separator("Processing Complete")
        for line in summary_text:
            self.console.print(line, style="green")
        self.console.print()
