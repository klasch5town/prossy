"""Interactive mode for RSS Feed Reader.

This module provides an interactive browsing experience for RSS feed items,
allowing users to navigate through items one by one with keyboard controls.
"""

import logging
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Platform-specific imports
try:
    import msvcrt  # Windows

    WINDOWS = True
except ImportError:
    WINDOWS = False
    try:
        import select
        import termios
        import tty
    except ImportError:
        # Fallback for systems without proper terminal support
        pass

from .configuration import ConfigManager
from .database import FeedDatabase
from .formatter import FeedFormatter
from .nextcloud import NextcloudSync, NextcloudSyncError
from .starred import StarredManager


@dataclass
class InteractiveItem:
    """Represents a feed item in interactive mode."""

    feed_name: str
    feed_url: str
    title: str
    link: str
    description: str
    published: str
    item_hash: str
    is_read: bool
    content: Optional[str] = None


class InteractiveKeyboard:
    """Cross-platform keyboard input handler."""

    def __init__(self):
        self.old_settings = None

    def __enter__(self):
        if not WINDOWS:
            try:
                self.old_settings = termios.tcgetattr(sys.stdin)
                tty.cbreak(sys.stdin.fileno())
            except (NameError, AttributeError):
                # Fallback for systems without proper terminal support
                pass
        return self

    def __exit__(self, type, value, traceback):
        if not WINDOWS and self.old_settings:
            try:
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.old_settings)
            except (NameError, AttributeError):
                pass

    def get_key(self, timeout: float = None) -> Optional[str]:
        """Get a single key press with optional timeout."""
        try:
            if WINDOWS:
                return self._get_key_windows(timeout)
            else:
                return self._get_key_unix(timeout)
        except Exception as e:
            # Fallback for terminal environments that don't support raw input
            if timeout is None:
                try:
                    print(
                        f"⌨️  Keyboard input not available, using fallback. Press Enter after typing: ",
                        end="",
                    )
                    key = input()
                    return key[:1] if key else "q"
                except (EOFError, KeyboardInterrupt):
                    return "q"
            return None

    def _get_key_windows(self, timeout: float = None) -> Optional[str]:
        """Windows implementation of get_key."""
        if timeout is None:
            # Block until key is pressed - use a more reliable approach
            try:
                key = msvcrt.getch()
                # Handle special keys
                if key == b"\x00" or key == b"\xe0":  # Special key prefix
                    key = msvcrt.getch()  # Get the actual key code
                    return None  # Ignore special keys for now
                return key.decode("utf-8", errors="ignore")
            except Exception:
                # Fallback for cases where msvcrt doesn't work properly
                return input("Press key: ")[:1] if input else "q"

        start_time = time.time()
        while time.time() - start_time < timeout:
            if msvcrt.kbhit():
                try:
                    key = msvcrt.getch()
                    # Handle special keys
                    if key == b"\x00" or key == b"\xe0":  # Special key prefix
                        key = msvcrt.getch()  # Get the actual key code
                        return None  # Ignore special keys for now
                    return key.decode("utf-8", errors="ignore")
                except Exception:
                    return None
            time.sleep(0.01)
        return None

    def _get_key_unix(self, timeout: float = None) -> Optional[str]:
        """Unix implementation of get_key."""
        try:
            if timeout is None:
                # Block until key is pressed
                return sys.stdin.read(1)

            ready, _, _ = select.select([sys.stdin], [], [], timeout)
            if ready:
                return sys.stdin.read(1)
            return None
        except (NameError, AttributeError):
            # Fallback to simple input() for systems without proper terminal support
            if timeout is None:
                try:
                    key = input("Press key (n/p/o/r/q): ")
                    return key[:1] if key else None
                except (EOFError, KeyboardInterrupt):
                    return "q"  # Exit on EOF or interrupt
            return None


class InteractiveMode:
    """Interactive mode controller for browsing RSS feed items."""

    def __init__(
        self,
        config_manager: ConfigManager,
        database: FeedDatabase,
        formatter: FeedFormatter,
        auto_mark_time: int = 5,
    ):
        """Initialize interactive mode.

        Args:
            config_manager: Configuration manager instance
            database: Database instance
            formatter: Formatter instance
            auto_mark_time: Seconds to auto-mark items as read (0 to disable)
        """
        self.config_manager = config_manager
        self.database = database
        self.formatter = formatter
        self.auto_mark_time = auto_mark_time
        self.starred_manager = StarredManager(config_manager)

        self.items: List[InteractiveItem] = []
        self.current_index = 0
        self.start_time = None
        self.running = False

    def load_items(
        self, category: Optional[str] = None, unread_only: bool = True
    ) -> int:
        """Load feed items for interactive browsing.

        Args:
            category: Optional category filter
            unread_only: Whether to load only unread items

        Returns:
            Number of items loaded
        """
        self.items = []

        # Get feeds to process
        if category:
            feeds = self.config_manager.get_feeds_by_category(category)
        else:
            feeds = self.config_manager.list_feeds(enabled_only=True)

        if not feeds:
            return 0

        # Load items from each feed
        for feed_config in feeds:
            try:
                if unread_only:
                    db_items = self.database.get_unread_items(feed_config.url)
                else:
                    db_items = self.database.get_all_items(feed_config.url)

                for db_item in db_items:
                    interactive_item = InteractiveItem(
                        feed_name=feed_config.name,
                        feed_url=feed_config.url,
                        title=db_item.title,
                        link=db_item.link,
                        description=db_item.description or "",
                        published=(
                            db_item.published.strftime("%Y-%m-%d %H:%M:%S")
                            if db_item.published
                            else "Unknown"
                        ),
                        item_hash=db_item.item_hash,
                        is_read=db_item.is_read,
                        content=getattr(db_item, "content", None),
                    )
                    self.items.append(interactive_item)

            except Exception as e:
                error_msg = f"Error loading items from {feed_config.name}: {str(e)}"
                logger.error(error_msg, exc_info=True)
                self.formatter.display_error(error_msg)
                # Pause to let user read the error message
                input("\n⚠️  Press Enter to continue...")
                continue

        # Sort by publication date (newest first)
        self.items.sort(key=lambda x: x.published, reverse=True)

        return len(self.items)

    def display_item(self, item: InteractiveItem):
        """Display a single feed item."""
        # Clear screen
        print("\033[2J\033[H", end="")

        # Display header
        print("=" * 80)
        print(
            f"📰 Interactive Feed Reader - Item {self.current_index + 1} of {len(self.items)}"
        )
        print("=" * 80)
        print()

        # Feed info
        status_icon = "📖" if not item.is_read else "✅"
        print(f"🏷️  {status_icon} {item.feed_name}")
        print(f"📅 {item.published}")
        print()

        # Article title
        print("📰 " + "=" * 70)
        print(f"   {item.title}")
        print("=" * 72)
        print()

        # Description/content
        if item.description:
            # Clean and wrap description
            description = item.description.replace("\n", " ").strip()
            if len(description) > 400:
                description = description[:400] + "..."

            # Word wrap
            words = description.split()
            lines = []
            current_line = ""

            for word in words:
                if len(current_line + " " + word) <= 70:
                    current_line += (" " if current_line else "") + word
                else:
                    if current_line:
                        lines.append(current_line)
                    current_line = word

            if current_line:
                lines.append(current_line)

            for line in lines[:8]:  # Limit to 8 lines
                print(f"   {line}")

            if len(lines) > 8:
                print(f"   ... ({len(lines) - 8} more lines)")

        print()
        print(f"🔗 {item.link}")
        print()

        # Controls
        print("-" * 80)
        print(
            "Controls: [n]ext | [p]revious | [o]pen in browser | [r]ead | [s]tar | [q]uit"
        )
        if self.auto_mark_time > 0:
            print(f"Auto-mark as read in {self.auto_mark_time} seconds...")
        print("-" * 80)

    def mark_as_read(self, item: InteractiveItem):
        """Mark an item as read."""
        if not item.is_read:
            try:
                self.database.mark_items_as_read([item.item_hash])
                item.is_read = True
                print(f"\n✅ Marked as read: {item.title[:50]}...")
                time.sleep(0.5)  # Brief pause to show the message
            except Exception as e:
                error_msg = f"Error marking as read: {str(e)}"
                logger.error(error_msg, exc_info=True)
                print(f"\n❌ {error_msg}")
                time.sleep(1)

    def open_in_browser(self, item: InteractiveItem):
        """Open item link in default browser."""
        try:
            webbrowser.open(item.link)
            print(f"\n🌐 Opening in browser: {item.link}")
            time.sleep(1)
        except Exception as e:
            print(f"\n❌ Error opening browser: {str(e)}")
            time.sleep(1)

    def star_item(self, item: InteractiveItem):
        """Star an item and save it to markdown.

        Returns:
            bool: True if the item was starred successfully, False otherwise
        """
        try:
            success = self.starred_manager.star_item(
                item_title=item.title,
                item_url=item.link,
                feed_name=item.feed_name,
                published_date=item.published if item.published != "Unknown" else None,
            )

            if success:
                print(f"\n⭐ Starred: {item.title[:50]}...")

                # Mark as read if configured to do so
                starred_config = self.config_manager.config.starred
                if starred_config.auto_mark_read and not item.is_read:
                    self.mark_as_read(item)
                    print(f"✅ Also marked as read")

                time.sleep(0.5)  # Brief pause to show the message
                return True
            else:
                print(f"\n❌ Failed to star item")
                time.sleep(1)
                return False
        except Exception as e:
            print(f"\n❌ Error starring item: {str(e)}")
            time.sleep(1)
            return False

    def next_item(self):
        """Move to next item."""
        if self.current_index < len(self.items) - 1:
            self.current_index += 1
            return True
        return False

    def previous_item(self):
        """Move to previous item."""
        if self.current_index > 0:
            self.current_index -= 1
            return True
        return False

    def run(self, category: Optional[str] = None, unread_only: bool = True) -> bool:
        """Run interactive mode.

        Args:
            category: Optional category filter
            unread_only: Whether to show only unread items

        Returns:
            True if successful, False if no items to show
        """
        # Load items
        item_count = self.load_items(category, unread_only)

        if item_count == 0:
            filter_desc = f" in category '{category}'" if category else ""
            status_desc = "unread " if unread_only else ""
            self.formatter.display_info(f"No {status_desc}items found{filter_desc}")
            return False

        self.formatter.display_success(
            f"Loaded {item_count} items for interactive browsing"
        )
        time.sleep(1)

        self.running = True
        self.current_index = 0

        try:
            with InteractiveKeyboard() as keyboard:
                while self.running and self.current_index < len(self.items):
                    current_item = self.items[self.current_index]

                    # Display current item
                    self.display_item(current_item)
                    self.start_time = time.time()

                    # Handle input with timeout for auto-mark
                    input_handled = False

                    while not input_handled:
                        # Check for auto-mark timeout
                        if (
                            self.auto_mark_time > 0
                            and not current_item.is_read
                            and time.time() - self.start_time >= self.auto_mark_time
                        ):
                            self.mark_as_read(current_item)
                            # Auto-advance to next item after marking as read
                            if not self.next_item():
                                # If we can't advance (last item), exit
                                self.running = False
                            input_handled = True
                            break  # Move to next item automatically

                        # Get key input with timeout for auto-mark checking
                        if self.auto_mark_time > 0:
                            key = keyboard.get_key(
                                0.1
                            )  # 100ms timeout for responsive auto-mark
                        else:
                            key = (
                                keyboard.get_key()
                            )  # Block indefinitely if no auto-mark

                        if key is None:
                            continue  # Timeout occurred, check auto-mark again

                        key = key.lower()

                        if key == "q" or key == "\x1b":  # q or ESC
                            self.running = False
                            input_handled = True
                        elif key == "n" or key == " ":  # n or SPACE
                            if self.next_item():
                                input_handled = True
                            else:
                                print("\n📄 Last item reached. Press 'q' to quit.")
                                time.sleep(1)
                                self.display_item(current_item)
                        elif key == "p":
                            if self.previous_item():
                                input_handled = True
                            else:
                                print("\n📄 First item reached.")
                                time.sleep(1)
                                self.display_item(current_item)
                        elif key == "r":
                            self.mark_as_read(current_item)
                            # Mark as read and advance to next item like 'n' key
                            if self.next_item():
                                input_handled = True
                            else:
                                print("\n📄 Last item reached. Press 'q' to quit.")
                                time.sleep(1)
                                self.display_item(current_item)
                        elif key == "o":
                            self.open_in_browser(current_item)
                            # Redisplay after opening browser
                            self.display_item(current_item)
                        elif key == "s":
                            starred_success = self.star_item(current_item)

                            # Auto-advance to next item if configured and starring succeeded
                            starred_config = self.config_manager.config.starred
                            if starred_success and starred_config.auto_advance:
                                if self.next_item():
                                    input_handled = True
                                else:
                                    print("\n📄 Last item reached. Press 'q' to quit.")
                                    time.sleep(1)
                                    self.display_item(current_item)
                            else:
                                # Redisplay current item if not auto-advancing
                                self.display_item(current_item)
                        elif key in ["\r", "\n"]:  # Enter - ignore
                            continue
                        else:
                            # Invalid key - show brief message
                            print(f"\n❓ Unknown key: '{key}'. Use n/p/o/r/s/q")
                            time.sleep(0.5)
                            self.display_item(current_item)

        except KeyboardInterrupt:
            self.running = False

        # Clear screen and show summary
        print("\033[2J\033[H", end="")

        if self.running:
            self.formatter.display_success("🎉 Reached end of items!")
        else:
            self.formatter.display_info("👋 Interactive mode ended")

        # Show summary statistics
        read_count = sum(1 for item in self.items if item.is_read)
        unread_count = len(self.items) - read_count

        self.formatter.display_info(f"📊 Session summary:")
        self.formatter.display_info(f"   Total items: {len(self.items)}")
        self.formatter.display_info(f"   Read items: {read_count}")
        self.formatter.display_info(f"   Unread items: {unread_count}")

        # Sync starred items to Nextcloud if configured
        self._sync_to_nextcloud()

        return True

    def stop(self):
        """Stop interactive mode."""
        self.running = False

    def _sync_to_nextcloud(self):
        """Sync starred items to Nextcloud after interactive session ends."""
        # Check if Nextcloud sync is configured and enabled
        nextcloud_config = self.config_manager.config.nextcloud

        if not nextcloud_config.enabled:
            logger.debug("Nextcloud sync is disabled")
            return

        if not nextcloud_config.sync_on_exit:
            logger.debug("Sync on exit is disabled")
            return

        # Only sync if starred items are also enabled
        if not self.starred_manager.starred_config.enabled:
            logger.debug("Starred items are disabled, skipping Nextcloud sync")
            return

        try:
            self.formatter.display_info("\n☁️  Syncing starred items to Nextcloud...")

            # Create NextcloudSync instance
            nextcloud_sync = NextcloudSync(self.config_manager)

            # Test if properly configured
            if not nextcloud_sync.is_configured():
                self.formatter.display_error(
                    "❌ Nextcloud sync is enabled but not properly configured. "
                    "Check your config file."
                )
                return

            # Sync the latest starred file (most recent one from this session)
            if nextcloud_sync.sync_latest_file():
                self.formatter.display_success("✅ Successfully synced to Nextcloud!")
            else:
                self.formatter.display_info("ℹ️  No starred files to sync")

        except NextcloudSyncError as e:
            self.formatter.display_error(f"❌ Nextcloud sync failed: {str(e)}")
            logger.error(f"Nextcloud sync error: {str(e)}")
        except Exception as e:
            self.formatter.display_error(
                f"❌ Unexpected error during Nextcloud sync: {str(e)}"
            )
            logger.exception("Unexpected error during Nextcloud sync")


def create_interactive_session(
    config_path: Optional[Path] = None,
    db_path: Optional[Path] = None,
    auto_mark_time: int = 5,
) -> InteractiveMode:
    """Create an interactive session.

    Args:
        config_path: Optional path to configuration file
        db_path: Optional path to database file
        auto_mark_time: Seconds to auto-mark items as read

    Returns:
        Configured InteractiveMode instance
    """
    # Initialize components
    config_manager = ConfigManager(config_path)

    # Use database path from config if not specified
    database_path = db_path or config_manager.config.database_path
    database = FeedDatabase(database_path)

    formatter = FeedFormatter()

    return InteractiveMode(config_manager, database, formatter, auto_mark_time)
