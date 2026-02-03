"""Configuration management for RSS Feed Reader.

This module handles configuration file operations including feed management,
settings storage, and configuration file creation.
"""

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class FeedConfig:
    """Configuration for a single RSS feed."""

    name: str
    url: str
    enabled: bool = True
    category: Optional[str] = None
    update_interval: int = 3600  # seconds
    max_items: Optional[int] = None
    auto_mark_read: bool = False
    notes: Optional[str] = None
    added_date: Optional[str] = None

    def __post_init__(self):
        """Set default values after initialization."""
        if self.added_date is None:
            self.added_date = datetime.utcnow().isoformat()


@dataclass
class StarredConfig:
    """Configuration for starred items storage."""

    enabled: bool = True
    base_path: Optional[str] = None  # If None, uses ~/.config/prossy/starred/
    year_folder_format: str = "YYYY"  # Format for year folder
    month_folder_format: str = "MM_MMM"  # Format for month folder (e.g., "01_Jan")
    file_name_format: str = (
        "YYYY-MM-DD_DDD"  # Format for markdown file (e.g., "2025-10-06_Sun")
    )
    auto_mark_read: bool = True  # Mark starred items as read automatically
    auto_advance: bool = True  # Advance to next item after starring

    def __post_init__(self):
        """Set default base path if not provided."""
        if self.base_path is None:
            from pathlib import Path

            self.base_path = str(Path.home() / ".config" / "prossy" / "starred")


@dataclass
class NextcloudConfig:
    """Configuration for Nextcloud WebDAV sync."""

    enabled: bool = False
    url: Optional[str] = (
        None  # Nextcloud instance URL (e.g., https://cloud.example.com)
    )
    username: Optional[str] = None  # Nextcloud username
    password: Optional[str] = None  # App password or user password
    remote_path: str = (
        "starred"  # Remote folder path in Nextcloud (relative to user's root)
    )
    sync_on_exit: bool = True  # Sync automatically when exiting interactive mode
    create_remote_folder: bool = (
        True  # Create remote folder structure if it doesn't exist
    )


@dataclass
class LoggingConfig:
    """Configuration for application logging."""

    enabled: bool = True  # Enable/disable file logging
    log_path: Optional[str] = None  # Path to log file (None = use default location)
    log_level: str = "INFO"  # Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    console_output: bool = False  # Whether to also output logs to console

    def __post_init__(self):
        """Set default log path if not provided."""
        if self.log_path is None:
            import sys

            if sys.platform == "win32":
                log_dir = Path.home() / "AppData" / "Local" / "prossy" / "logs"
            else:
                log_dir = Path.home() / ".config" / "prossy" / "logs"
            self.log_path = str(log_dir / "prossy.log")


@dataclass
class AppConfig:
    """Application configuration."""

    version: str = "1.0"
    database_path: Optional[str] = None
    default_limit: Optional[int] = None
    default_update_interval: int = 3600
    auto_cleanup_days: int = 30
    auto_mark_read_days: Optional[int] = (
        None  # Auto-mark unread items as read after N days (None = disabled)
    )
    show_feed_info: bool = True
    quiet_mode: bool = False
    feeds: List[FeedConfig] = None
    starred: StarredConfig = None
    nextcloud: NextcloudConfig = None
    logging: LoggingConfig = None

    def __post_init__(self):
        """Initialize feeds list and starred config if None."""
        if self.feeds is None:
            self.feeds = []
        if self.starred is None:
            self.starred = StarredConfig()
        if self.nextcloud is None:
            self.nextcloud = NextcloudConfig()
        if self.logging is None:
            self.logging = LoggingConfig()


class ConfigManager:
    """Manages RSS Feed Reader configuration."""

    def __init__(self, config_path: Optional[Path] = None):
        """Initialize configuration manager.

        Args:
            config_path: Path to configuration file. If None, uses default location.
        """
        if config_path is None:
            # Default location: ~/.config/prossy/config.json
            home_dir = Path.home()
            config_dir = home_dir / ".config" / "prossy"
            config_dir.mkdir(parents=True, exist_ok=True)
            config_path = config_dir / "config.json"

        self.config_path = config_path
        self.config = AppConfig()
        self.load_config()

    def load_config(self) -> None:
        """Load configuration from file."""
        if not self.config_path.exists():
            logger.info(
                f"Configuration file not found, creating default: {self.config_path}"
            )
            self.save_config()
            return

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Convert feed data to FeedConfig objects
            feeds_data = data.pop("feeds", [])
            feeds = []
            for feed_data in feeds_data:
                # Handle both dict and already converted FeedConfig objects
                if isinstance(feed_data, dict):
                    feeds.append(FeedConfig(**feed_data))
                else:
                    feeds.append(feed_data)

            # Convert starred data to StarredConfig object
            starred_data = data.pop("starred", {})
            starred_config = None
            if starred_data:
                if isinstance(starred_data, dict):
                    starred_config = StarredConfig(**starred_data)
                else:
                    starred_config = starred_data

            # Convert nextcloud data to NextcloudConfig object
            nextcloud_data = data.pop("nextcloud", {})
            nextcloud_config = None
            if nextcloud_data:
                if isinstance(nextcloud_data, dict):
                    nextcloud_config = NextcloudConfig(**nextcloud_data)
                else:
                    nextcloud_config = nextcloud_data

            # Convert logging data to LoggingConfig object
            logging_data = data.pop("logging", {})
            logging_config = None
            if logging_data:
                if isinstance(logging_data, dict):
                    logging_config = LoggingConfig(**logging_data)
                else:
                    logging_config = logging_data

            # Create AppConfig with feeds and starred config
            self.config = AppConfig(**data)
            self.config.feeds = feeds
            if starred_config:
                self.config.starred = starred_config
            if nextcloud_config:
                self.config.nextcloud = nextcloud_config
            if logging_config:
                self.config.logging = logging_config

            logger.info(f"Loaded configuration from: {self.config_path}")

        except (json.JSONDecodeError, TypeError, ValueError) as e:
            logger.error(f"Error loading configuration: {e}")
            logger.info("Using default configuration")
            self.config = AppConfig()

    def save_config(self) -> None:
        """Save configuration to file."""
        try:
            # Convert to dictionary for JSON serialization
            config_dict = asdict(self.config)

            # Ensure directory exists
            self.config_path.parent.mkdir(exist_ok=True)

            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(config_dict, f, indent=2, ensure_ascii=False)

            logger.info(f"Configuration saved to: {self.config_path}")

        except (OSError, TypeError) as e:
            logger.error(f"Error saving configuration: {e}")
            raise

    def add_feed(self, name: str, url: str, **kwargs) -> bool:
        """Add a new feed to the configuration.

        Args:
            name: Display name for the feed
            url: RSS feed URL
            **kwargs: Additional feed configuration options

        Returns:
            True if feed was added, False if feed already exists
        """
        # Check if feed already exists (by URL)
        for feed in self.config.feeds:
            if feed.url == url:
                logger.warning(f"Feed with URL already exists: {url}")
                return False

        # Check if name already exists
        for feed in self.config.feeds:
            if feed.name == name:
                logger.warning(f"Feed with name already exists: {name}")
                return False

        # Create new feed
        feed_config = FeedConfig(name=name, url=url, **kwargs)
        self.config.feeds.append(feed_config)

        logger.info(f"Added feed: {name} ({url})")
        return True

    def remove_feed(self, identifier: str) -> bool:
        """Remove a feed by name or URL.

        Args:
            identifier: Feed name or URL

        Returns:
            True if feed was removed, False if not found
        """
        for i, feed in enumerate(self.config.feeds):
            if feed.name == identifier or feed.url == identifier:
                removed_feed = self.config.feeds.pop(i)
                logger.info(f"Removed feed: {removed_feed.name} ({removed_feed.url})")
                return True

        logger.warning(f"Feed not found: {identifier}")
        return False

    def get_feed(self, identifier: str) -> Optional[FeedConfig]:
        """Get a feed by name or URL.

        Args:
            identifier: Feed name or URL

        Returns:
            FeedConfig if found, None otherwise
        """
        for feed in self.config.feeds:
            if feed.name == identifier or feed.url == identifier:
                return feed
        return None

    def list_feeds(self, enabled_only: bool = False) -> List[FeedConfig]:
        """Get list of configured feeds.

        Args:
            enabled_only: If True, only return enabled feeds

        Returns:
            List of FeedConfig objects
        """
        if enabled_only:
            return [feed for feed in self.config.feeds if feed.enabled]
        return self.config.feeds.copy()

    def enable_feed(self, identifier: str) -> bool:
        """Enable a feed.

        Args:
            identifier: Feed name or URL

        Returns:
            True if feed was found and enabled
        """
        feed = self.get_feed(identifier)
        if feed:
            feed.enabled = True
            logger.info(f"Enabled feed: {feed.name}")
            return True
        return False

    def disable_feed(self, identifier: str) -> bool:
        """Disable a feed.

        Args:
            identifier: Feed name or URL

        Returns:
            True if feed was found and disabled
        """
        feed = self.get_feed(identifier)
        if feed:
            feed.enabled = False
            logger.info(f"Disabled feed: {feed.name}")
            return True
        return False

    def update_feed(self, identifier: str, **kwargs) -> bool:
        """Update feed configuration.

        Args:
            identifier: Feed name or URL
            **kwargs: Configuration fields to update

        Returns:
            True if feed was found and updated
        """
        feed = self.get_feed(identifier)
        if not feed:
            return False

        # Update allowed fields
        allowed_fields = {
            "name",
            "url",
            "enabled",
            "category",
            "update_interval",
            "max_items",
            "auto_mark_read",
            "notes",
        }

        for key, value in kwargs.items():
            if key in allowed_fields:
                setattr(feed, key, value)
                logger.info(f"Updated feed {feed.name}: {key} = {value}")

        return True

    def get_feeds_by_category(self, category: str) -> List[FeedConfig]:
        """Get feeds by category.

        Args:
            category: Category name

        Returns:
            List of feeds in the category
        """
        return [
            feed
            for feed in self.config.feeds
            if feed.category == category and feed.enabled
        ]

    def get_categories(self) -> List[str]:
        """Get list of all categories.

        Returns:
            List of unique category names
        """
        categories = set()
        for feed in self.config.feeds:
            if feed.category:
                categories.add(feed.category)
        return sorted(list(categories))

    def import_opml(self, opml_path: Path) -> int:
        """Import feeds from OPML file.

        Args:
            opml_path: Path to OPML file

        Returns:
            Number of feeds imported
        """
        try:
            import xml.etree.ElementTree as ET

            tree = ET.parse(opml_path)
            root = tree.getroot()

            imported_count = 0

            # Find all outline elements with xmlUrl
            for outline in root.findall(".//outline[@xmlUrl]"):
                name = outline.get("title") or outline.get("text", "Untitled Feed")
                url = outline.get("xmlUrl")
                category = outline.get("category")

                if url and self.add_feed(name, url, category=category):
                    imported_count += 1

            logger.info(f"Imported {imported_count} feeds from OPML")
            return imported_count

        except Exception as e:
            logger.error(f"Error importing OPML: {e}")
            raise

    def export_opml(self, opml_path: Path) -> bool:
        """Export feeds to OPML file.

        Args:
            opml_path: Path where to save OPML file

        Returns:
            True if export successful
        """
        try:
            import xml.etree.ElementTree as ET
            from xml.dom import minidom

            # Create OPML structure
            opml = ET.Element("opml")
            opml.set("version", "1.0")

            head = ET.SubElement(opml, "head")
            title = ET.SubElement(head, "title")
            title.text = "RSS Feed Reader Subscriptions"

            body = ET.SubElement(opml, "body")

            # Group by category
            categories = {}
            uncategorized = []

            for feed in self.config.feeds:
                if feed.category:
                    if feed.category not in categories:
                        categories[feed.category] = []
                    categories[feed.category].append(feed)
                else:
                    uncategorized.append(feed)

            # Add categorized feeds
            for category_name, feeds in sorted(categories.items()):
                category_outline = ET.SubElement(body, "outline")
                category_outline.set("text", category_name)
                category_outline.set("title", category_name)

                for feed in feeds:
                    feed_outline = ET.SubElement(category_outline, "outline")
                    feed_outline.set("text", feed.name)
                    feed_outline.set("title", feed.name)
                    feed_outline.set("type", "rss")
                    feed_outline.set("xmlUrl", feed.url)

            # Add uncategorized feeds
            for feed in uncategorized:
                feed_outline = ET.SubElement(body, "outline")
                feed_outline.set("text", feed.name)
                feed_outline.set("title", feed.name)
                feed_outline.set("type", "rss")
                feed_outline.set("xmlUrl", feed.url)

            # Pretty format and save
            rough_string = ET.tostring(opml, "unicode")
            reparsed = minidom.parseString(rough_string)
            pretty = reparsed.toprettyxml(indent="  ")

            with open(opml_path, "w", encoding="utf-8") as f:
                f.write(pretty)

            logger.info(f"Exported {len(self.config.feeds)} feeds to OPML: {opml_path}")
            return True

        except Exception as e:
            logger.error(f"Error exporting OPML: {e}")
            return False

    def create_sample_config(self) -> None:
        """Create a sample configuration with popular feeds."""
        sample_feeds = [
            FeedConfig(
                name="BBC News",
                url="http://feeds.bbci.co.uk/news/rss.xml",
                category="News",
                notes="International news",
            ),
            FeedConfig(
                name="TechCrunch",
                url="https://techcrunch.com/feed/",
                category="Technology",
                notes="Technology news and startup coverage",
            ),
            FeedConfig(
                name="Hacker News",
                url="https://hnrss.org/frontpage",
                category="Technology",
                max_items=20,
                notes="Tech community discussions",
            ),
            FeedConfig(
                name="NASA News",
                url="https://www.nasa.gov/rss/dyn/breaking_news.rss",
                category="Science",
                notes="Space and science news",
            ),
            FeedConfig(
                name="ArsTechnica",
                url="https://feeds.arstechnica.com/arstechnica/index",
                category="Technology",
                notes="In-depth technology coverage",
            ),
        ]

        self.config.feeds.extend(sample_feeds)
        logger.info(f"Added {len(sample_feeds)} sample feeds to configuration")
