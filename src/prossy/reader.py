"""RSS Feed Reader Module.

This module provides functionality to read and parse RSS feeds.
"""

import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import feedparser

logger = logging.getLogger(__name__)


class FeedReader:
    """RSS Feed Reader class for parsing and reading RSS feeds."""

    def __init__(self):
        """Initialize the FeedReader."""
        self.user_agent = "Feed Reader 0.1.0"

    def read_feed(self, url: str) -> Dict[str, Any]:
        """
        Read and parse an RSS feed from the given URL.

        Args:
            url: The URL of the RSS feed to read.

        Returns:
            A dictionary containing parsed feed data.

        Raises:
            ConnectionError: If unable to connect to the feed URL.
            ValueError: If the feed cannot be parsed or is invalid.
        """
        try:
            # Set user agent to be polite to servers
            feedparser.USER_AGENT = self.user_agent

            # Parse the feed
            feed = feedparser.parse(url)

            # Check if feed was parsed successfully
            if feed.bozo and hasattr(feed, "bozo_exception"):
                if hasattr(feed.bozo_exception, "getMessage"):
                    error_msg = feed.bozo_exception.getMessage()
                else:
                    error_msg = str(feed.bozo_exception)

                # Check if we have entries despite the parsing warning
                # Many feeds have encoding mismatches but parse fine
                if hasattr(feed, "entries") and len(feed.entries) > 0:
                    # Log as warning but continue - common for encoding mismatches
                    logger.warning(
                        f"Feed parsing warning for {url}: {error_msg} (continuing with {len(feed.entries)} entries)"
                    )
                else:
                    # Only raise error if we have no usable data
                    logger.error(f"Feed parsing error for {url}: {error_msg}")
                    raise ValueError(f"Feed parsing error: {error_msg}")

            # Check if feed has entries
            if not hasattr(feed, "entries") or len(feed.entries) == 0:
                logger.warning(f"No entries found in feed: {url}")
                raise ValueError("No entries found in feed or invalid feed format")

            logger.info(
                f"Successfully read feed from {url} with {len(feed.entries)} entries"
            )
            return feed

        except Exception as e:
            if isinstance(e, (ValueError, ConnectionError)):
                logger.error(f"Failed to read feed from {url}: {str(e)}")
                raise
            logger.error(f"Unexpected error reading feed from {url}: {str(e)}")
            raise ConnectionError(f"Unable to read feed from {url}: {str(e)}")

    def get_feed_info(self, feed: Dict[str, Any]) -> Dict[str, str]:
        """
        Extract basic information about the feed.

        Args:
            feed: Parsed feed data from feedparser.

        Returns:
            Dictionary containing feed title, description, and link.
        """
        feed_info = {
            "title": getattr(feed.feed, "title", "Unknown Feed"),
            "description": getattr(
                feed.feed, "description", "No description available"
            ),
            "link": getattr(feed.feed, "link", ""),
            "updated": getattr(feed.feed, "updated", ""),
            "language": getattr(feed.feed, "language", "Unknown"),
        }

        # Parse update time if available
        if hasattr(feed.feed, "updated_parsed") and feed.feed.updated_parsed:
            try:
                updated_time = time.mktime(feed.feed.updated_parsed)
                feed_info["updated"] = datetime.fromtimestamp(updated_time).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
            except (ValueError, OSError):
                pass

        return feed_info

    def get_entries(
        self, feed: Dict[str, Any], limit: Optional[int] = None
    ) -> List[Dict[str, str]]:
        """
        Extract entries from the feed.

        Args:
            feed: Parsed feed data from feedparser.
            limit: Maximum number of entries to return. If None, return all.

        Returns:
            List of dictionaries containing entry information.
        """
        entries = []
        feed_entries = feed.entries[:limit] if limit else feed.entries

        for entry in feed_entries:
            entry_data = {
                "title": getattr(entry, "title", "No title"),
                "link": getattr(entry, "link", ""),
                "description": getattr(entry, "description", ""),
                "summary": getattr(entry, "summary", ""),
                "author": getattr(entry, "author", "Unknown"),
                "published": getattr(entry, "published", ""),
                "updated": getattr(entry, "updated", ""),
                "id": getattr(entry, "id", ""),
                "published_parsed": getattr(entry, "published_parsed", None),
                "updated_parsed": getattr(entry, "updated_parsed", None),
            }

            # Clean up description/summary - prefer summary, fallback to description
            if entry_data["summary"]:
                entry_data["content"] = self._clean_html(entry_data["summary"])
            elif entry_data["description"]:
                entry_data["content"] = self._clean_html(entry_data["description"])
            else:
                entry_data["content"] = "No content available"

            # Parse publication time
            if hasattr(entry, "published_parsed") and entry.published_parsed:
                try:
                    pub_time = time.mktime(entry.published_parsed)
                    entry_data["published"] = datetime.fromtimestamp(pub_time).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                except (ValueError, OSError):
                    pass

            # Parse update time
            if hasattr(entry, "updated_parsed") and entry.updated_parsed:
                try:
                    upd_time = time.mktime(entry.updated_parsed)
                    entry_data["updated"] = datetime.fromtimestamp(upd_time).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                except (ValueError, OSError):
                    pass

            entries.append(entry_data)

        return entries

    def _clean_html(self, html_text: str) -> str:
        """
        Remove HTML tags from text content.

        Args:
            html_text: Text that may contain HTML tags.

        Returns:
            Clean text without HTML tags.
        """
        import re

        if not html_text:
            return ""

        # Remove HTML tags
        clean_text = re.sub(r"<[^>]+>", "", html_text)

        # Replace HTML entities
        html_entities = {
            "&amp;": "&",
            "&lt;": "<",
            "&gt;": ">",
            "&quot;": '"',
            "&apos;": "'",
            "&nbsp;": " ",
            "&#8217;": "'",
            "&#8220;": '"',
            "&#8221;": '"',
            "&#8211;": "–",
            "&#8212;": "—",
        }

        for entity, replacement in html_entities.items():
            clean_text = clean_text.replace(entity, replacement)

        # Clean up whitespace
        clean_text = " ".join(clean_text.split())

        return clean_text

    def convert_db_item_to_entry(self, db_item) -> Dict[str, Any]:
        """Convert a database FeedItem back to feed entry format.

        Args:
            db_item: FeedItem object from database

        Returns:
            Dictionary in feedparser entry format
        """
        entry = {
            "title": db_item.title,
            "link": db_item.link or "",
            "summary": db_item.description or "",
            "author": db_item.author or "",
            "id": db_item.guid or db_item.link or "",
            "published": "",
            "published_parsed": None,
        }

        # Convert published datetime back to string and struct_time
        if db_item.published:
            entry["published"] = db_item.published.strftime("%a, %d %b %Y %H:%M:%S GMT")
            entry["published_parsed"] = db_item.published.timetuple()

        return entry
