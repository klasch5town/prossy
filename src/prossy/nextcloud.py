"""Nextcloud WebDAV sync for starred items.

This module handles syncing starred feed items markdown files to a Nextcloud
instance via WebDAV protocol using pyocclient.
"""

import logging
import os
from pathlib import Path
from typing import List, Optional

try:
    import owncloud

    OWNCLOUD_AVAILABLE = True
except ImportError:
    OWNCLOUD_AVAILABLE = False

from .configuration import ConfigManager

logger = logging.getLogger(__name__)


class NextcloudSyncError(Exception):
    """Exception raised for Nextcloud sync errors."""

    pass


class NextcloudSync:
    """Manages syncing starred items to Nextcloud via WebDAV."""

    def __init__(self, config_manager: ConfigManager):
        """Initialize Nextcloud sync manager.

        Args:
            config_manager: Configuration manager instance

        Raises:
            NextcloudSyncError: If pyocclient is not installed
        """
        if not OWNCLOUD_AVAILABLE:
            raise NextcloudSyncError(
                "pyocclient library is not installed. "
                "Install it with: pip install pyocclient"
            )

        self.config_manager = config_manager
        self.nextcloud_config = config_manager.config.nextcloud
        self.starred_config = config_manager.config.starred
        self._client = None

    def _get_client(self):
        """Get or create Nextcloud client.

        Returns:
            owncloud.Client instance

        Raises:
            NextcloudSyncError: If connection fails or credentials are missing
        """
        if self._client is not None:
            return self._client

        if not self.nextcloud_config.enabled:
            raise NextcloudSyncError("Nextcloud sync is disabled in configuration")

        if not self.nextcloud_config.url:
            raise NextcloudSyncError("Nextcloud URL is not configured")

        if not self.nextcloud_config.username or not self.nextcloud_config.password:
            raise NextcloudSyncError("Nextcloud username or password is not configured")

        try:
            # Create Nextcloud/ownCloud client
            client = owncloud.Client(self.nextcloud_config.url)
            client.login(self.nextcloud_config.username, self.nextcloud_config.password)

            # Test connection by checking user info
            user_info = client.get_user(self.nextcloud_config.username)

            self._client = client
            logger.info(
                f"Successfully connected to Nextcloud: {self.nextcloud_config.url}"
            )
            return self._client

        except Exception as e:
            raise NextcloudSyncError(f"Failed to connect to Nextcloud: {str(e)}")

    def _ensure_remote_directory(self, remote_path: str) -> bool:
        """Ensure remote directory exists, create if needed.

        Args:
            remote_path: Remote directory path

        Returns:
            True if directory exists or was created successfully

        Raises:
            NextcloudSyncError: If directory creation fails
        """
        client = self._get_client()

        try:
            # Check if directory exists
            client.file_info(remote_path)
            logger.debug(f"Remote directory exists: {remote_path}")
            return True
        except Exception:
            # Directory doesn't exist, try to create it
            if self.nextcloud_config.create_remote_folder:
                try:
                    # Create directory recursively
                    parts = remote_path.strip("/").split("/")
                    current_path = ""

                    for part in parts:
                        current_path = (
                            f"{current_path}/{part}" if current_path else part
                        )
                        try:
                            client.file_info(current_path)
                        except Exception:
                            client.mkdir(current_path)
                            logger.debug(f"Created remote directory: {current_path}")

                    logger.info(f"Created remote directory structure: {remote_path}")
                    return True

                except Exception as e:
                    raise NextcloudSyncError(
                        f"Failed to create remote directory {remote_path}: {str(e)}"
                    )
            else:
                raise NextcloudSyncError(
                    f"Remote directory {remote_path} does not exist and "
                    "create_remote_folder is disabled"
                )

    def sync_file(self, local_path: Path, remote_path: Optional[str] = None) -> bool:
        """Sync a single file to Nextcloud.

        Args:
            local_path: Local file path to sync
            remote_path: Optional remote path (relative to Nextcloud user root).
                        If None, maintains same folder structure relative to base_path

        Returns:
            True if sync successful

        Raises:
            NextcloudSyncError: If sync fails
        """
        if not local_path.exists():
            raise NextcloudSyncError(f"Local file does not exist: {local_path}")

        if not local_path.is_file():
            raise NextcloudSyncError(f"Path is not a file: {local_path}")

        client = self._get_client()

        # Determine remote path
        if remote_path is None:
            # Calculate relative path from base_path
            base_path = Path(self.starred_config.base_path)
            try:
                relative_path = local_path.relative_to(base_path)
                remote_path = (
                    f"{self.nextcloud_config.remote_path}/{relative_path.as_posix()}"
                )
            except ValueError:
                # File is not under base_path, use just the filename
                remote_path = f"{self.nextcloud_config.remote_path}/{local_path.name}"
        else:
            # Ensure remote path includes configured base path
            if not remote_path.startswith(self.nextcloud_config.remote_path):
                remote_path = f"{self.nextcloud_config.remote_path}/{remote_path}"

        # Ensure remote directory exists
        remote_dir = os.path.dirname(remote_path)
        if remote_dir:
            self._ensure_remote_directory(remote_dir)

        try:
            # Upload file
            client.put_file(remote_path, str(local_path))
            logger.info(f"Synced file to Nextcloud: {local_path} -> {remote_path}")
            return True

        except Exception as e:
            raise NextcloudSyncError(f"Failed to upload file {local_path}: {str(e)}")

    def sync_directory(self, local_dir: Optional[Path] = None) -> int:
        """Sync entire directory of starred items to Nextcloud.

        Args:
            local_dir: Local directory to sync. If None, uses starred base_path

        Returns:
            Number of files synced successfully

        Raises:
            NextcloudSyncError: If sync fails
        """
        if local_dir is None:
            local_dir = Path(self.starred_config.base_path)

        if not local_dir.exists():
            logger.warning(f"Local directory does not exist: {local_dir}")
            return 0

        if not local_dir.is_dir():
            raise NextcloudSyncError(f"Path is not a directory: {local_dir}")

        synced_count = 0
        errors = []

        # Find all markdown files
        markdown_files = list(local_dir.rglob("*.md"))

        if not markdown_files:
            logger.info("No markdown files found to sync")
            return 0

        logger.info(f"Found {len(markdown_files)} markdown files to sync")

        # Sync each file
        for file_path in markdown_files:
            try:
                self.sync_file(file_path)
                synced_count += 1
            except NextcloudSyncError as e:
                error_msg = f"Failed to sync {file_path}: {str(e)}"
                logger.error(error_msg)
                errors.append(error_msg)
                continue

        if errors:
            error_summary = "\n".join(errors)
            logger.warning(f"Completed with {len(errors)} errors:\n{error_summary}")

        return synced_count

    def sync_latest_file(self) -> bool:
        """Sync the most recently modified markdown file.

        This is useful for syncing just the current day's starred items
        after an interactive session.

        Returns:
            True if sync successful

        Raises:
            NextcloudSyncError: If sync fails or no files found
        """
        base_path = Path(self.starred_config.base_path)

        if not base_path.exists():
            logger.warning(f"Starred items directory does not exist: {base_path}")
            return False

        # Find all markdown files
        markdown_files = list(base_path.rglob("*.md"))

        if not markdown_files:
            logger.info("No markdown files found to sync")
            return False

        # Get the most recently modified file
        latest_file = max(markdown_files, key=lambda p: p.stat().st_mtime)

        logger.info(f"Syncing latest file: {latest_file}")
        self.sync_file(latest_file)
        return True

    def test_connection(self) -> bool:
        """Test connection to Nextcloud.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            client = self._get_client()
            user_info = client.get_user(self.nextcloud_config.username)
            logger.info(
                f"Successfully connected as user: {self.nextcloud_config.username}"
            )
            return True
        except Exception as e:
            logger.error(f"Connection test failed: {str(e)}")
            return False

    def is_configured(self) -> bool:
        """Check if Nextcloud sync is properly configured.

        Returns:
            True if all required settings are present
        """
        return (
            self.nextcloud_config.enabled
            and bool(self.nextcloud_config.url)
            and bool(self.nextcloud_config.username)
            and bool(self.nextcloud_config.password)
        )
