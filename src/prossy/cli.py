"""Command Line Interface for Prossy.

This module provides the CLI interface using Click for the RSS Prossy.
"""

import json
import logging
import sys
from datetime import datetime

# Import metadata for version information
from importlib.metadata import version
from pathlib import Path
from typing import Optional

import click

from .configuration import ConfigManager, FeedConfig
from .database import FeedDatabase
from .formatter import FeedFormatter
from .interactive import create_interactive_session
from .logging_config import get_log_file_path, setup_logging
from .reader import FeedReader

logger = logging.getLogger(__name__)


def get_version():
    """Get the version from package metadata."""
    try:
        return version("prossy")
    except Exception:
        # Fallback version if package metadata is not available
        # This can happen during development before the package is installed
        return "1.2.0-dev"


def update_all_feeds(
    config_manager, db, reader, formatter, category=None, quiet=False, limit=None
):
    """Update all enabled feeds (optionally by category) and store new items in the database."""
    if category:
        feeds_to_update = config_manager.get_feeds_by_category(category)
        if not feeds_to_update:
            formatter.display_error(f"No enabled feeds found in category: {category}")
            return 0
    else:
        feeds_to_update = config_manager.list_feeds(enabled_only=True)
        if not feeds_to_update:
            formatter.display_error("No enabled feeds found in configuration")
            return 0

    total_articles = 0
    for feed_config in feeds_to_update:
        if not quiet:
            formatter.display_info(f"\n=== Updating feed: {feed_config.name} ===")
        try:
            feed_limit = feed_config.max_items if feed_config.max_items else limit
            feed_data = reader.read_feed(feed_config.url)
            feed_info = reader.get_feed_info(feed_data)
            entries = reader.get_entries(feed_data)
            stored_count = db.add_or_update_items(
                feed_config.url, feed_info.get("title", ""), entries
            )
            total_articles += stored_count
        except Exception as e:
            error_msg = f"Failed to update feed '{feed_config.name}' ({feed_config.url}): {str(e)}"
            logger.error(error_msg, exc_info=True)
            formatter.display_error(error_msg)
            continue
    if not quiet:
        formatter.display_success(
            f"\nUpdated {len(feeds_to_update)} feeds, {total_articles} new/updated articles"
        )
    return total_articles


def _process_single_feed(
    url: str,
    reader: FeedReader,
    db: FeedDatabase,
    formatter: FeedFormatter,
    limit: Optional[int],
    titles_only: bool,
    no_feed_info: bool,
    quiet: bool,
    unread_only: bool,
    mark_read: bool,
    auto_mark_read: bool = False,
) -> int:
    """Process a single RSS feed and return the number of articles processed."""
    # Read feed data
    feed_data = reader.read_feed(url)
    feed_info = reader.get_feed_info(feed_data)
    entries = reader.get_entries(feed_data)

    # Display feed info unless suppressed
    if not no_feed_info and not quiet:
        formatter.display_feed_info(feed_info)

    # Store/update items in database
    stored_count = db.add_or_update_items(url, feed_info.get("title", ""), entries)

    # Get entries with read status from database
    # Since we need database items, let's get them directly
    if unread_only:
        db_items = db.get_unread_items(url, limit)
        entries_with_status = [
            {**reader.convert_db_item_to_entry(item), "is_read": False}
            for item in db_items
        ]
    else:
        db_items = db.get_all_items(url, limit)
        entries_with_status = [
            {**reader.convert_db_item_to_entry(item), "is_read": item.is_read}
            for item in db_items
        ]

    # Filter for unread only if requested
    if unread_only:
        entries_with_status = [e for e in entries_with_status if not e["is_read"]]

    # Apply limit
    if limit is not None:
        entries_with_status = entries_with_status[:limit]

    # Display articles
    if entries_with_status:
        formatter.display_entries(entries_with_status, titles_only)

        # Mark as read if requested or auto-mark is enabled
        if mark_read or auto_mark_read:
            # Get the item hashes for marking as read
            item_hashes = [
                item.item_hash for item in db_items[: len(entries_with_status)]
            ]
            if item_hashes:
                read_count = db.mark_items_as_read(item_hashes)
                if not quiet:
                    formatter.display_success(f"Marked {read_count} articles as read")

    return len(entries_with_status)


@click.command()
@click.argument("url", type=str, required=False)
@click.option(
    "--limit",
    "-l",
    type=int,
    default=None,
    help="Limit the number of articles to display (default: show all)",
)
@click.option(
    "--titles-only",
    "-t",
    is_flag=True,
    help="Show only article titles and basic info, not full content",
)
@click.option(
    "--no-feed-info",
    is_flag=True,
    help="Skip displaying feed information, show only articles",
)
@click.option(
    "--quiet", "-q", is_flag=True, help="Suppress success messages and summaries"
)
@click.option(
    "--unread-only",
    "-u",
    is_flag=True,
    help="Show only unread articles (requires database)",
)
@click.option(
    "--mark-read",
    "-r",
    is_flag=True,
    help="Mark displayed articles as read after showing them",
)
@click.option(
    "--mark-all-read",
    is_flag=True,
    help="Mark all articles as read (if URL provided: only that feed; otherwise: all feeds)",
)
@click.option("--show-stats", is_flag=True, help="Show database statistics and exit")
@click.option(
    "--db-path",
    type=click.Path(path_type=Path),
    help="Custom path for the database file",
)
@click.option(
    "--cleanup",
    type=int,
    metavar="DAYS",
    help="Clean up read articles older than DAYS days",
)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    default=None,
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
@click.option(
    "--use-config",
    is_flag=True,
    help="Read all configured feeds instead of specifying URL",
)
@click.option(
    "--category",
    type=str,
    help="Read only feeds from specified category (requires --use-config)",
)
def main(
    url: Optional[str],
    limit: Optional[int],
    titles_only: bool,
    no_feed_info: bool,
    quiet: bool,
    unread_only: bool,
    mark_read: bool,
    mark_all_read: bool,
    show_stats: bool,
    db_path: Optional[Path],
    cleanup: Optional[int],
    config: Optional[Path],
    use_config: bool,
    category: Optional[str],
) -> None:
    """
    Read and display RSS feeds from the command line with read/unread tracking.

    URL: The URL of the RSS feed to read (optional when using --use-config)

    Examples:

        # Basic usage
        prossy https://rss.cnn.com/rss/edition.rss

        # Show only unread articles
        prossy https://feeds.arstechnica.com/arstechnica/index --unread-only

        # Mark articles as read after showing them
        prossy https://example.com/feed.xml --mark-read

        # Show database statistics
        prossy --show-stats

        # Clean up old read articles
        prossy --cleanup 30

        # Read all configured feeds
        prossy --use-config

        # Read feeds from specific category
        prossy --use-config --category Technology
    """
    formatter = FeedFormatter()
    reader = FeedReader()

    # Initialize configuration manager first to get logging config
    try:
        config_manager = ConfigManager(config)
    except Exception as e:
        # If config fails, setup basic logging and exit
        setup_logging(log_level="INFO")
        logger.error(f"Configuration error: {str(e)}", exc_info=True)
        formatter.display_error(f"Configuration error: {str(e)}")
        sys.exit(1)

    # Initialize logging with config settings
    try:
        if config_manager.config.logging.enabled:
            log_path = (
                Path(config_manager.config.logging.log_path)
                if config_manager.config.logging.log_path
                else None
            )
            setup_logging(
                log_level=config_manager.config.logging.log_level,
                log_file=log_path,
                console_output=config_manager.config.logging.console_output,
            )
            logger.info("Prossy CLI started")
        else:
            # Logging is disabled, but we still need basic setup for error handling
            # Setup a null handler to suppress logging output
            import logging

            logging.getLogger().addHandler(logging.NullHandler())
    except Exception as e:
        # If logging setup fails, continue anyway but warn the user
        formatter.display_error(f"Warning: Could not initialize logging: {str(e)}")

    # Initialize database
    try:
        # Use database path from config if not specified
        database_path = db_path or config_manager.config.database_path
        db = FeedDatabase(database_path)
    except Exception as e:
        logger.error(f"Database initialization error: {str(e)}", exc_info=True)
        formatter.display_error(f"Database initialization error: {str(e)}")
        sys.exit(1)

    try:
        # Handle special operations that don't require URL
        if show_stats:
            stats = db.get_stats()
            formatter.display_info("[Database Statistics]")
            formatter.display_info(f"  Total items: {stats['total_items']}")
            formatter.display_info(f"  Read items: {stats['read_items']}")
            formatter.display_info(f"  Unread items: {stats['unread_items']}")
            formatter.display_info(f"  Unique feeds: {stats['unique_feeds']}")
            formatter.display_info(f"  Database: {stats['database_path']}")
            return

        if cleanup is not None:
            removed_count = db.cleanup_old_items(cleanup)
            formatter.display_info(
                f"Cleaned up {removed_count} old read items (older than {cleanup} days)"
            )
            return

        # Handle mark-all-read operation (without specific URL)
        if mark_all_read and not url:
            marked_count = db.mark_all_as_read()
            if not quiet:
                formatter.display_success(
                    f"Marked {marked_count} items as read across all feeds"
                )
            return

        # Auto-mark old unread items as read if configured
        if config_manager.config.auto_mark_read_days:
            auto_marked = db.mark_old_items_as_read(
                config_manager.config.auto_mark_read_days
            )
            if auto_marked > 0 and not quiet:
                formatter.display_info(
                    f"Auto-marked {auto_marked} old unread items as read (>{config_manager.config.auto_mark_read_days} days old)"
                )

        # Handle configuration-based reading
        if use_config:
            # Always update feeds before reading
            update_all_feeds(
                config_manager,
                db,
                reader,
                formatter,
                category=category,
                quiet=quiet,
                limit=limit,
            )

            feeds_to_read = (
                config_manager.get_feeds_by_category(category)
                if category
                else config_manager.list_feeds(enabled_only=True)
            )
            if not feeds_to_read:
                formatter.display_error(
                    f"No enabled feeds found in configuration{f' for category {category}' if category else ''}"
                )
                sys.exit(1)

            total_articles = 0
            for feed_config in feeds_to_read:
                if not quiet:
                    formatter.display_info(
                        f"\n=== Reading feed: {feed_config.name} ==="
                    )
                try:
                    feed_limit = (
                        feed_config.max_items if feed_config.max_items else limit
                    )
                    articles_processed = _process_single_feed(
                        feed_config.url,
                        reader,
                        db,
                        formatter,
                        feed_limit,
                        titles_only,
                        no_feed_info,
                        quiet,
                        unread_only,
                        mark_read,
                        feed_config.auto_mark_read,
                    )
                    total_articles += articles_processed
                except Exception as e:
                    formatter.display_error(
                        f"Failed to read feed '{feed_config.name}' ({feed_config.url}): {str(e)}"
                    )
                    continue
            if not quiet:
                formatter.display_success(
                    f"\nProcessed {len(feeds_to_read)} feeds, {total_articles} total articles"
                )
            return

        # URL is required for single feed operations
        if not url:
            formatter.display_error(
                "URL is required (use --use-config to read configured feeds)"
            )
            sys.exit(1)

        # Validate URL format
        if not url.startswith(("http://", "https://", "file://")):
            formatter.display_error("URL must start with http://, https://, or file://")
            sys.exit(1)

        # Handle mark-all-read operation for specific feed
        if mark_all_read:
            # Read feed first to get entries and ensure they're in database
            try:
                feed_data = reader.read_feed(url)
                feed_info = reader.get_feed_info(feed_data)
                entries = reader.get_entries(feed_data)
                db.add_or_update_items(url, feed_info.get("title", ""), entries)
            except Exception as e:
                if not quiet:
                    formatter.display_warning(
                        f"Could not fetch feed (will mark existing items): {str(e)}"
                    )

            # Mark all as read for this feed
            marked_count = db.mark_all_as_read(url)
            if not quiet:
                formatter.display_success(
                    f"Marked {marked_count} items as read for this feed"
                )
            return

        # Process single feed
        if not quiet:
            formatter.display_info(f"Reading feed from: {url}")

        articles_processed = _process_single_feed(
            url,
            reader,
            db,
            formatter,
            limit,
            titles_only,
            no_feed_info,
            quiet,
            unread_only,
            mark_read,
            False,
        )

        if not quiet:
            formatter.display_success(f"Processed {articles_processed} articles")

    except ConnectionError as e:
        formatter.display_error(f"Connection error: {str(e)}")
        sys.exit(1)
    except ValueError as e:
        formatter.display_error(f"Feed parsing error: {str(e)}")
        sys.exit(1)
    except KeyboardInterrupt:
        formatter.display_info("Operation cancelled by user")
        sys.exit(0)
    except Exception as e:
        formatter.display_error(f"Unexpected error: {str(e)}")
        if not quiet:
            import traceback

            formatter.display_error(f"Debug info: {traceback.format_exc()}")
        sys.exit(1)


@click.command()
@click.argument("url", type=str)
@click.option(
    "--output", "-o", type=click.File("w"), help="Output file (default: stdout)"
)
def export_feed(url: str, output) -> None:
    """
    Export feed data to a file in a structured format.

    URL: The URL of the RSS feed to export
    """
    import json
    from datetime import datetime

    formatter = FeedFormatter()
    reader = FeedReader()

    try:
        if not url.startswith(("http://", "https://")):
            formatter.display_error("URL must start with http:// or https://")
            sys.exit(1)

        formatter.display_info(f"Exporting feed from: {url}")

        # Read the feed
        feed_data = reader.read_feed(url)
        feed_info = reader.get_feed_info(feed_data)
        entries = reader.get_entries(feed_data)

        # Prepare export data
        export_data = {
            "export_timestamp": datetime.now().isoformat(),
            "feed_url": url,
            "feed_info": feed_info,
            "entries_count": len(entries),
            "entries": entries,
        }

        # Write to output
        if output:
            json.dump(export_data, output, indent=2, ensure_ascii=False)
            formatter.display_success(f"Feed exported to {output.name}")
        else:
            click.echo(json.dumps(export_data, indent=2, ensure_ascii=False))

    except Exception as e:
        formatter.display_error(f"Export failed: {str(e)}")
        sys.exit(1)


# Configuration Management Commands


@click.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def list_feeds(config: Optional[Path]) -> None:
    """List all configured feeds."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)
        feeds = config_manager.list_feeds()

        if not feeds:
            formatter.display_info("No feeds configured")
            return

        formatter.display_info(f"Configured feeds ({len(feeds)} total):")
        formatter.display_info("")

        # Group by category
        categories = {}
        uncategorized = []

        for feed in feeds:
            if feed.category:
                if feed.category not in categories:
                    categories[feed.category] = []
                categories[feed.category].append(feed)
            else:
                uncategorized.append(feed)

        # Display categorized feeds
        for category, cat_feeds in sorted(categories.items()):
            formatter.display_info(f"[{category}]")
            for feed in cat_feeds:
                status = "✓" if feed.enabled else "✗"
                formatter.display_info(f"  {status} {feed.name}")
                formatter.display_info(f"    URL: {feed.url}")
                if feed.notes:
                    formatter.display_info(f"    Notes: {feed.notes}")
            formatter.display_info("")

        # Display uncategorized feeds
        if uncategorized:
            formatter.display_info("[Uncategorized]")
            for feed in uncategorized:
                status = "✓" if feed.enabled else "✗"
                formatter.display_info(f"  {status} {feed.name}")
                formatter.display_info(f"    URL: {feed.url}")
                if feed.notes:
                    formatter.display_info(f"    Notes: {feed.notes}")

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.argument("name", type=str)
@click.argument("url", type=str)
@click.option("--category", type=str, help="Feed category")
@click.option("--notes", type=str, help="Feed notes/description")
@click.option("--max-items", type=int, help="Maximum items to show for this feed")
@click.option(
    "--auto-mark-read",
    is_flag=True,
    help="Automatically mark items as read when displayed",
)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def add_feed(
    name: str,
    url: str,
    category: Optional[str],
    notes: Optional[str],
    max_items: Optional[int],
    auto_mark_read: bool,
    config: Optional[Path],
) -> None:
    """Add a new feed to the configuration."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)

        # Validate URL format
        if not url.startswith(("http://", "https://", "file://")):
            formatter.display_error("URL must start with http://, https://, or file://")
            sys.exit(1)

        kwargs = {}
        if category:
            kwargs["category"] = category
        if notes:
            kwargs["notes"] = notes
        if max_items:
            kwargs["max_items"] = max_items
        if auto_mark_read:
            kwargs["auto_mark_read"] = auto_mark_read

        success = config_manager.add_feed(name, url, **kwargs)

        if success:
            config_manager.save_config()
            formatter.display_success(f"Feed '{name}' added successfully")
        else:
            formatter.display_error("Feed already exists (name or URL)")
            sys.exit(1)

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.argument("identifier", type=str)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def remove_feed(identifier: str, config: Optional[Path]) -> None:
    """Remove a feed by name or URL."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)

        success = config_manager.remove_feed(identifier)

        if success:
            config_manager.save_config()
            formatter.display_success(f"Feed '{identifier}' removed successfully")
        else:
            formatter.display_error(f"Feed not found: {identifier}")
            sys.exit(1)

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.argument("identifier", type=str)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def enable_feed(identifier: str, config: Optional[Path]) -> None:
    """Enable a feed."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)

        success = config_manager.enable_feed(identifier)

        if success:
            config_manager.save_config()
            formatter.display_success(f"Feed '{identifier}' enabled")
        else:
            formatter.display_error(f"Feed not found: {identifier}")
            sys.exit(1)

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.argument("identifier", type=str)
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def disable_feed(identifier: str, config: Optional[Path]) -> None:
    """Disable a feed."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)

        success = config_manager.disable_feed(identifier)

        if success:
            config_manager.save_config()
            formatter.display_success(f"Feed '{identifier}' disabled")
        else:
            formatter.display_error(f"Feed not found: {identifier}")
            sys.exit(1)

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def create_sample_config(config: Optional[Path]) -> None:
    """Create a sample configuration with popular feeds."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)
        config_manager.create_sample_config()
        config_manager.save_config()
        formatter.display_success("Sample configuration created with popular feeds")
        formatter.display_info("Use 'prossy list-feeds' to see the added feeds")

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.argument("opml_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def import_opml(opml_file: Path, config: Optional[Path]) -> None:
    """Import feeds from an OPML file."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)
        imported_count = config_manager.import_opml(opml_file)
        config_manager.save_config()
        formatter.display_success(f"Imported {imported_count} feeds from {opml_file}")

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.argument("opml_file", type=click.Path(path_type=Path))
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
def export_opml(opml_file: Path, config: Optional[Path]) -> None:
    """Export feeds to an OPML file."""
    formatter = FeedFormatter()

    try:
        config_manager = ConfigManager(config)
        success = config_manager.export_opml(opml_file)

        if success:
            formatter.display_success(f"Feeds exported to {opml_file}")
        else:
            formatter.display_error("Export failed")
            sys.exit(1)

    except Exception as e:
        formatter.display_error(f"Error: {str(e)}")
        sys.exit(1)


@click.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=False, path_type=Path),
    help="Path to configuration file (default: ~/.config/prossy/config.json)",
)
@click.option(
    "--db-path",
    type=click.Path(path_type=Path),
    help="Custom path for the database file",
)
@click.option("--category", type=str, help="Show only feeds from specified category")
@click.option(
    "--all-items",
    is_flag=True,
    help="Show all items (including read ones), not just unread",
)
@click.option(
    "--auto-mark-time",
    type=int,
    default=10,
    help="Seconds to auto-mark items as read (0 to disable, default: 10)",
)
def interactive(
    config: Optional[Path],
    db_path: Optional[Path],
    category: Optional[str],
    all_items: bool,
    auto_mark_time: int,
) -> None:
    """
    Launch interactive mode for browsing RSS feed items.

    Interactive mode allows you to browse through feed items one by one with
    keyboard controls:

    - 'n' or SPACE: Next item
    - 'p': Previous item
    - 'o': Open item in browser
    - 'r': Mark item as read
    - 's': Star item (save to markdown)
    - 'q' or ESC: Quit interactive mode

    Items are automatically marked as read after the specified time
    (default 5 seconds, use --auto-mark-time 0 to disable).

    Examples:

        # Browse all unread items interactively
        prossy interactive

        # Browse items from Technology category only
        prossy interactive --category Technology

        # Include read items and disable auto-marking
        prossy interactive --all-items --auto-mark-time 0

        # Use custom configuration and database
        prossy interactive --config /path/to/config.json --db-path /path/to/db.sqlite
    """
    formatter = FeedFormatter()

    # Initialize configuration manager first to get logging config
    try:
        from .configuration import ConfigManager

        config_manager = ConfigManager(config)
    except Exception as e:
        # If config fails, setup basic logging and exit
        setup_logging(log_level="INFO")
        logger.error(f"Configuration error: {str(e)}", exc_info=True)
        formatter.display_error(f"Configuration error: {str(e)}")
        sys.exit(1)

    # Initialize logging with config settings
    try:
        if config_manager.config.logging.enabled:
            log_path = (
                Path(config_manager.config.logging.log_path)
                if config_manager.config.logging.log_path
                else None
            )
            setup_logging(
                log_level=config_manager.config.logging.log_level,
                log_file=log_path,
                console_output=config_manager.config.logging.console_output,
            )
            logger.info("Prossy interactive mode started")
        else:
            # Logging is disabled, setup null handler
            import logging

            logging.getLogger().addHandler(logging.NullHandler())
    except Exception as e:
        # If logging setup fails, continue anyway but warn the user
        formatter.display_error(f"Warning: Could not initialize logging: {str(e)}")

    try:
        # Create interactive session
        interactive_session = create_interactive_session(
            config_path=config, db_path=db_path, auto_mark_time=auto_mark_time
        )

        # Check if we have configured feeds
        feeds = interactive_session.config_manager.list_feeds(enabled_only=True)
        if not feeds:
            formatter.display_error("No enabled feeds found in configuration.")
            formatter.display_info("Use 'prossy create-sample-config' to get started,")
            formatter.display_info("or 'prossy add-feed' to add feeds manually.")
            sys.exit(1)

        # Always update feeds before interactive session
        try:
            update_all_feeds(
                interactive_session.config_manager,
                interactive_session.database,
                FeedReader(),
                formatter,
                category=category,
                quiet=False,
            )
        except Exception as e:
            error_msg = f"Error updating feeds: {str(e)}"
            logger.error(error_msg, exc_info=True)
            formatter.display_error(error_msg)
            formatter.display_info(
                f"\n📋 Error details have been logged to: {get_log_file_path()}"
            )
            input("\n⚠️  Press Enter to continue with cached items or Ctrl+C to exit...")

        # Show startup info
        filter_desc = f" from category '{category}'" if category else ""
        status_desc = "all items" if all_items else "unread items"

        formatter.display_info(f"🚀 Starting interactive mode...")
        formatter.display_info(f"📚 Showing {status_desc}{filter_desc}")
        formatter.display_info(
            f"⏱️  Auto-mark time: {auto_mark_time}s {'(disabled)' if auto_mark_time == 0 else ''}"
        )
        formatter.display_info("")
        formatter.display_info("Loading feed items...")

        # Run interactive mode
        success = interactive_session.run(category=category, unread_only=not all_items)

        if not success:
            sys.exit(1)

    except KeyboardInterrupt:
        formatter.display_info("\n👋 Interactive mode cancelled by user")
        sys.exit(0)
    except Exception as e:
        error_msg = f"Interactive mode failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        formatter.display_error(error_msg)
        formatter.display_info(
            f"\n📋 Error details have been logged to: {get_log_file_path()}"
        )
        sys.exit(1)


@click.command()
@click.option("--errors-only", is_flag=True, help="Show only error messages")
@click.option(
    "--lines",
    type=int,
    default=50,
    help="Number of recent log lines to show (default: 50)",
)
def view_logs(errors_only: bool, lines: int) -> None:
    """
    View recent log entries.

    This command displays recent log entries from the Prossy log file,
    which is useful for troubleshooting errors that occur during feed updates.

    Examples:

        # View last 50 log lines
        prossy view-logs

        # View only errors
        prossy view-logs --errors-only

        # View last 100 lines
        prossy view-logs --lines 100
    """
    formatter = FeedFormatter()
    log_file = get_log_file_path()

    if not log_file.exists():
        formatter.display_info(f"📋 Log file not found at: {log_file}")
        formatter.display_info("No logs have been generated yet.")
        return

    formatter.display_info(f"📋 Log file: {log_file}")
    formatter.display_info("=" * 80)

    try:
        if errors_only:
            from .logging_config import get_recent_errors

            error_lines = get_recent_errors(lines)
            if not error_lines:
                formatter.display_info("No errors found in recent log entries.")
                return

            formatter.display_info(f"\n🔴 Recent Errors ({len(error_lines)} found):\n")
            for line in error_lines:
                print(line)
        else:
            with open(log_file, "r", encoding="utf-8") as f:
                all_lines = f.readlines()
                recent_lines = (
                    all_lines[-lines:] if len(all_lines) > lines else all_lines
                )

                if not recent_lines:
                    formatter.display_info("Log file is empty.")
                    return

                formatter.display_info(
                    f"\n📄 Recent Log Entries (last {len(recent_lines)} lines):\n"
                )
                for line in recent_lines:
                    print(line.rstrip())
    except Exception as e:
        formatter.display_error(f"Error reading log file: {str(e)}")
        sys.exit(1)

    formatter.display_info("\n" + "=" * 80)


@click.group()
@click.version_option(version=get_version(), prog_name="prossy")
def cli():
    """Prossy - A modern RSS feed reader for the command line."""
    pass


# Add commands to the group
cli.add_command(main, name="read")
cli.add_command(interactive, name="interactive")
cli.add_command(export_feed, name="export")
cli.add_command(list_feeds, name="list-feeds")
cli.add_command(add_feed, name="add-feed")
cli.add_command(remove_feed, name="remove-feed")
cli.add_command(enable_feed, name="enable-feed")
cli.add_command(disable_feed, name="disable-feed")
cli.add_command(create_sample_config, name="create-sample-config")
cli.add_command(import_opml, name="import-opml")
cli.add_command(export_opml, name="export-opml")
cli.add_command(view_logs, name="view-logs")


# Default command when called directly
if __name__ == "__main__":
    main()
