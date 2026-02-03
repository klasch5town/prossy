"""Database module for tracking read/unread feed items.

This module handles the SQLite database operations for storing and retrieving
information about RSS feed items and their read status.
"""

import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Set
from urllib.parse import urlparse

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, declarative_base, sessionmaker

logger = logging.getLogger(__name__)

Base = declarative_base()


class FeedItem(Base):
    """Database model for RSS feed items."""

    __tablename__ = "feed_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # Unique identifier based on feed URL + item GUID/link
    item_hash = Column(String(64), unique=True, nullable=False, index=True)
    feed_url = Column(String(500), nullable=False, index=True)
    feed_title = Column(String(200), nullable=True)

    # Item details
    title = Column(String(500), nullable=False)
    link = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    author = Column(String(200), nullable=True)
    guid = Column(String(500), nullable=True)

    # Timestamps
    published = Column(DateTime, nullable=True)
    first_seen = Column(DateTime, nullable=False, default=datetime.utcnow)
    last_updated = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Read status
    is_read = Column(Boolean, nullable=False, default=False)
    read_at = Column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<FeedItem(hash='{self.item_hash}', title='{self.title[:50]}...', read={self.is_read})>"


class FeedDatabase:
    """Database manager for feed items."""

    def __init__(self, db_path: Optional[Path] = None):
        """Initialize the database connection.

        Args:
            db_path: Path to the SQLite database file. If None, uses default location.
        """
        if db_path is None:
            # Default location: ~/.config/prossy/feeds.db
            home_dir = Path.home()
            db_dir = home_dir / ".config" / "prossy"
            db_dir.mkdir(parents=True, exist_ok=True)
            db_path = db_dir / "feeds.db"

        self.db_path = db_path
        self.engine = create_engine(f"sqlite:///{db_path}", echo=False)
        self.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )

        # Create tables if they don't exist
        Base.metadata.create_all(bind=self.engine)
        logger.info(f"Database initialized at: {db_path}")

    def close(self):
        """Close the database connection and dispose of the engine."""
        self.engine.dispose()

    def _generate_item_hash(
        self, feed_url: str, item_guid: Optional[str], item_link: Optional[str]
    ) -> str:
        """Generate a unique hash for a feed item.

        Args:
            feed_url: URL of the RSS feed
            item_guid: GUID of the item (preferred)
            item_link: Link of the item (fallback)

        Returns:
            SHA256 hash string
        """
        # Use GUID if available, otherwise use link
        unique_id = item_guid or item_link or ""
        combined = f"{feed_url}::{unique_id}"
        return hashlib.sha256(combined.encode("utf-8")).hexdigest()

    def get_session(self) -> Session:
        """Get a database session."""
        return self.SessionLocal()

    def add_or_update_items(
        self, feed_url: str, feed_title: str, items: List[dict]
    ) -> int:
        """Add new items or update existing ones from a feed.

        Args:
            feed_url: URL of the RSS feed
            feed_title: Title of the RSS feed
            items: List of feed item dictionaries

        Returns:
            Number of new items added
        """
        new_items_count = 0
        seen_hashes = set()  # Track hashes in this batch to avoid duplicates

        with self.get_session() as session:
            try:
                for item_data in items:
                    item_hash = self._generate_item_hash(
                        feed_url, item_data.get("id"), item_data.get("link")
                    )

                    # Skip if we've already processed this hash in this batch
                    if item_hash in seen_hashes:
                        logger.warning(
                            f"Skipping duplicate item hash in batch: {item_hash}"
                        )
                        continue
                    seen_hashes.add(item_hash)

                    # Parse published date once
                    published_date = self._parse_published_date(item_data)

                    # Check if item already exists
                    existing_item = (
                        session.query(FeedItem).filter_by(item_hash=item_hash).first()
                    )

                    if existing_item:
                        # Update existing item (in case content changed)
                        existing_item.title = item_data.get("title", "")[:500]
                        existing_item.description = item_data.get("summary", "")
                        existing_item.author = item_data.get("author", "")[:200]
                        existing_item.last_updated = datetime.utcnow()

                        # Update published date if not already set
                        if existing_item.published is None and published_date:
                            existing_item.published = published_date
                    else:
                        # Create new item
                        new_item = FeedItem(
                            item_hash=item_hash,
                            feed_url=feed_url,
                            feed_title=feed_title[:200] if feed_title else None,
                            title=item_data.get("title", "")[:500],
                            link=item_data.get("link", "")[:500],
                            description=item_data.get("summary", ""),
                            author=item_data.get("author", "")[:200],
                            guid=item_data.get("id", "")[:500],
                            published=published_date,
                        )
                        session.add(new_item)
                        new_items_count += 1

                session.commit()
                logger.info(f"Added {new_items_count} new items from {feed_url}")

            except SQLAlchemyError as e:
                session.rollback()
                logger.error(f"Database error while adding items: {e}")
                raise

        return new_items_count

    def _parse_published_date(self, item_data: dict) -> Optional[datetime]:
        """Parse published date from item data.

        Args:
            item_data: Dictionary containing item data

        Returns:
            Parsed datetime or None if parsing fails
        """
        published_date = None

        # Try to parse published date from multiple sources
        if "published_parsed" in item_data and item_data["published_parsed"]:
            try:
                from time import struct_time

                if isinstance(item_data["published_parsed"], struct_time):
                    import time

                    published_date = datetime.fromtimestamp(
                        time.mktime(item_data["published_parsed"])
                    )
            except (ValueError, TypeError, OSError):
                pass

        # If published_parsed didn't work, try the published string
        if (
            published_date is None
            and "published" in item_data
            and item_data["published"]
        ):
            try:
                # Try common date formats
                published_str = item_data["published"].strip()
                if published_str:
                    # Try ISO format first (YYYY-MM-DD HH:MM:SS)
                    try:
                        published_date = datetime.strptime(
                            published_str, "%Y-%m-%d %H:%M:%S"
                        )
                    except ValueError:
                        # Try other common formats
                        for fmt in [
                            "%a, %d %b %Y %H:%M:%S %Z",
                            "%a, %d %b %Y %H:%M:%S GMT",
                            "%Y-%m-%dT%H:%M:%SZ",
                            "%Y-%m-%dT%H:%M:%S%z",
                        ]:
                            try:
                                published_date = datetime.strptime(published_str, fmt)
                                break
                            except ValueError:
                                continue
            except (ValueError, TypeError):
                pass

        return published_date

    def get_unread_items(
        self, feed_url: Optional[str] = None, limit: Optional[int] = None
    ) -> List[FeedItem]:
        """Get unread items from the database.

        Args:
            feed_url: Filter by specific feed URL (optional)
            limit: Maximum number of items to return (optional)

        Returns:
            List of unread FeedItem objects
        """
        with self.get_session() as session:
            query = session.query(FeedItem).filter_by(is_read=False)

            if feed_url:
                query = query.filter_by(feed_url=feed_url)

            # Order by published date (newest first), then by first_seen
            query = query.order_by(
                FeedItem.published.desc().nullslast(), FeedItem.first_seen.desc()
            )

            if limit:
                query = query.limit(limit)

            return query.all()

    def get_all_items(
        self, feed_url: Optional[str] = None, limit: Optional[int] = None
    ) -> List[FeedItem]:
        """Get all items from the database.

        Args:
            feed_url: Filter by specific feed URL (optional)
            limit: Maximum number of items to return (optional)

        Returns:
            List of FeedItem objects
        """
        with self.get_session() as session:
            query = session.query(FeedItem)

            if feed_url:
                query = query.filter_by(feed_url=feed_url)

            # Order by published date (newest first), then by first_seen
            query = query.order_by(
                FeedItem.published.desc().nullslast(), FeedItem.first_seen.desc()
            )

            if limit:
                query = query.limit(limit)

            return query.all()

    def mark_items_as_read(self, item_hashes: List[str]) -> int:
        """Mark items as read by their hash.

        Args:
            item_hashes: List of item hashes to mark as read

        Returns:
            Number of items marked as read
        """
        if not item_hashes:
            return 0

        with self.get_session() as session:
            try:
                updated_count = (
                    session.query(FeedItem)
                    .filter(
                        FeedItem.item_hash.in_(item_hashes), FeedItem.is_read == False
                    )
                    .update(
                        {"is_read": True, "read_at": datetime.utcnow()},
                        synchronize_session=False,
                    )
                )

                session.commit()
                logger.info(f"Marked {updated_count} items as read")
                return updated_count

            except SQLAlchemyError as e:
                session.rollback()
                logger.error(f"Database error while marking items as read: {e}")
                raise

    def mark_all_as_read(self, feed_url: Optional[str] = None) -> int:
        """Mark all items as read.

        Args:
            feed_url: If provided, only mark items from this feed as read

        Returns:
            Number of items marked as read
        """
        with self.get_session() as session:
            try:
                query = session.query(FeedItem).filter_by(is_read=False)

                if feed_url:
                    query = query.filter_by(feed_url=feed_url)

                updated_count = query.update(
                    {"is_read": True, "read_at": datetime.utcnow()},
                    synchronize_session=False,
                )

                session.commit()
                logger.info(f"Marked {updated_count} items as read")
                return updated_count

            except SQLAlchemyError as e:
                session.rollback()
                logger.error(f"Database error while marking items as read: {e}")
                raise

    def mark_old_items_as_read(self, days: int) -> int:
        """Mark unread items older than specified days as read.

        Args:
            days: Number of days - items older than this will be marked as read

        Returns:
            Number of items marked as read
        """
        if days <= 0:
            return 0

        from datetime import timedelta

        cutoff_date = datetime.utcnow() - timedelta(days=days)

        with self.get_session() as session:
            try:
                # Mark items as read where:
                # - is_read is False
                # - first_seen is older than cutoff date
                updated_count = (
                    session.query(FeedItem)
                    .filter(
                        FeedItem.is_read == False, FeedItem.first_seen < cutoff_date
                    )
                    .update(
                        {"is_read": True, "read_at": datetime.utcnow()},
                        synchronize_session=False,
                    )
                )

                session.commit()
                logger.info(
                    f"Auto-marked {updated_count} old unread items as read (older than {days} days)"
                )
                return updated_count

            except SQLAlchemyError as e:
                session.rollback()
                logger.error(f"Database error while marking all items as read: {e}")
                raise

    def get_read_item_hashes(self, feed_url: str) -> Set[str]:
        """Get hashes of all read items for a specific feed.

        Args:
            feed_url: URL of the RSS feed

        Returns:
            Set of item hashes that have been read
        """
        with self.get_session() as session:
            read_hashes = (
                session.query(FeedItem.item_hash)
                .filter_by(feed_url=feed_url, is_read=True)
                .all()
            )

            return {hash_tuple[0] for hash_tuple in read_hashes}

    def get_stats(self) -> dict:
        """Get database statistics.

        Returns:
            Dictionary with statistics about stored items
        """
        with self.get_session() as session:
            total_items = session.query(FeedItem).count()
            read_items = session.query(FeedItem).filter_by(is_read=True).count()
            unread_items = total_items - read_items

            # Count unique feeds
            unique_feeds = session.query(FeedItem.feed_url).distinct().count()

            return {
                "total_items": total_items,
                "read_items": read_items,
                "unread_items": unread_items,
                "unique_feeds": unique_feeds,
                "database_path": str(self.db_path),
            }

    def cleanup_old_items(self, days_old: int = 30) -> int:
        """Remove old read items from the database.

        Args:
            days_old: Remove read items older than this many days

        Returns:
            Number of items removed
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_old)

        with self.get_session() as session:
            try:
                deleted_count = (
                    session.query(FeedItem)
                    .filter(FeedItem.is_read == True, FeedItem.read_at < cutoff_date)
                    .delete(synchronize_session=False)
                )

                session.commit()
                logger.info(f"Cleaned up {deleted_count} old items")
                return deleted_count

            except SQLAlchemyError as e:
                session.rollback()
                logger.error(f"Database error during cleanup: {e}")
                raise


# Import timedelta for cleanup method
from datetime import timedelta
