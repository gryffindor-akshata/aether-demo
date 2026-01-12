"""Git Worktree Manager for parallel task execution.

This module provides thread-safe management of git worktrees, enabling
multiple AI agents to work on different branches simultaneously without
conflicts.

Each parallel task gets its own isolated worktree directory, eliminating
race conditions that occur when multiple agents try to checkout different
branches in the same working directory.

Example:
    >>> manager = WorktreeManager("/path/to/repo")
    >>> info = await manager.create_worktree("task-001", "feature-branch", "main")
    >>> print(f"Agent should work in: {info.worktree_path}")
    >>> # ... agent does work ...
    >>> await manager.remove_worktree("task-001")
"""

import asyncio
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set

from git import Repo
from git.exc import GitCommandError, InvalidGitRepositoryError

from aether.vcs.exceptions import (
    ParentBranchNotFoundError,
    WorktreeCreationError,
    WorktreeCleanupError,
    WorktreeLimitExceededError,
    WorktreeLockError,
)


@dataclass
class WorktreeInfo:
    """Information about a created worktree."""

    task_id: str
    worktree_path: Path
    branch_name: str
    parent_branch: str
    created_at: datetime = field(default_factory=datetime.now)
    is_active: bool = True

    def __post_init__(self):
        """Ensure worktree_path is a Path object."""
        if isinstance(self.worktree_path, str):
            self.worktree_path = Path(self.worktree_path)


@dataclass
class WorktreeConfig:
    """Configuration for worktree management."""

    # Directory name for worktrees (relative to repo root)
    worktree_dir: str = ".aether-worktrees"

    # Whether to cleanup worktrees on task failure
    cleanup_on_failure: bool = True

    # Maximum concurrent worktrees (prevents resource exhaustion)
    max_worktrees: int = 10

    # Lock timeout for concurrent operations
    lock_timeout_seconds: float = 30.0

    # Retry settings for parent branch availability
    max_retries: int = 3
    retry_base_delay: float = 2.0  # seconds


class WorktreeManager:
    """Thread-safe manager for git worktrees in parallel task execution.

    This class handles the lifecycle of git worktrees:
    - Creation with proper branch setup
    - Tracking of active worktrees
    - Cleanup after task completion
    - Stale worktree removal

    Thread Safety:
        All public methods are protected by asyncio.Lock to prevent
        race conditions during parallel task execution.
    """

    def __init__(
        self,
        repo_path: str,
        config: Optional[WorktreeConfig] = None,
    ):
        """Initialize the worktree manager.

        Args:
            repo_path: Absolute path to the main git repository
            config: Optional configuration (uses defaults if not provided)

        Raises:
            ValueError: If repo_path is not absolute or not a git repository
        """
        self.repo_path = Path(repo_path).resolve()
        self.config = config or WorktreeConfig()

        # Validate repository
        if not self.repo_path.is_absolute():
            raise ValueError(f"repo_path must be absolute: {repo_path}")

        git_dir = self.repo_path / ".git"
        if not git_dir.exists():
            raise ValueError(f"Not a git repository: {repo_path}")

        # Initialize GitPython repo
        try:
            self.repo = Repo(str(self.repo_path))
        except InvalidGitRepositoryError:
            raise ValueError(f"Invalid git repository: {repo_path}")

        # Track active worktrees
        self.worktrees: Dict[str, WorktreeInfo] = {}

        # Async lock for thread safety
        self._lock = asyncio.Lock()

        # Ensure worktree directory exists
        self.worktree_base_path.mkdir(parents=True, exist_ok=True)

    @property
    def worktree_base_path(self) -> Path:
        """Get the base directory for all worktrees."""
        return self.repo_path / self.config.worktree_dir

    def _generate_worktree_path(self, task_id: str) -> Path:
        """Generate a unique worktree path for a task.

        Args:
            task_id: Task identifier (e.g., "task_001_create_api")

        Returns:
            Absolute path to the worktree directory
        """
        # Sanitize task_id for filesystem
        safe_id = task_id.replace("/", "-").replace("\\", "-")
        return self.worktree_base_path / safe_id

    def _generate_branch_name(self, task_id: str) -> str:
        """Generate a branch name from task ID with timestamp.

        Args:
            task_id: Task identifier

        Returns:
            Branch name in format: aether/{task_id}/{timestamp}
        """
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        task_slug = task_id.replace("_", "-")
        return f"aether/{task_slug}/{timestamp}"

    async def _wait_for_parent_branch(
        self,
        parent_branch: str,
        parent_task_id: Optional[str] = None,
    ) -> bool:
        """Wait for parent branch to become available.

        Uses exponential backoff to wait for a parent branch that may
        still be in progress from a dependent task.

        Args:
            parent_branch: Name of the parent branch to wait for
            parent_task_id: Optional task ID that should create the parent

        Returns:
            True if branch became available, False otherwise

        Raises:
            ParentBranchNotFoundError: If branch not found after all retries
        """
        for attempt in range(self.config.max_retries):
            # Check local branches
            if parent_branch in [h.name for h in self.repo.heads]:
                return True

            # Check remote branches
            try:
                self.repo.remote("origin").fetch()
                remote_refs = [ref.name.replace("origin/", "") for ref in self.repo.remote("origin").refs]
                if parent_branch in remote_refs:
                    return True
            except Exception:
                pass  # Remote fetch failed, continue with retries

            # Wait before retrying
            if attempt < self.config.max_retries - 1:
                delay = self.config.retry_base_delay * (2 ** attempt)
                print(f"  ⏳ Waiting {delay}s for parent branch '{parent_branch}'...")
                await asyncio.sleep(delay)

        raise ParentBranchNotFoundError(
            parent_branch=parent_branch,
            parent_task_id=parent_task_id,
        )

    async def create_worktree(
        self,
        task_id: str,
        branch_name: Optional[str] = None,
        parent_branch: str = "main",
        parent_task_id: Optional[str] = None,
        wait_for_parent: bool = True,
    ) -> WorktreeInfo:
        """Create an isolated worktree for a task.

        This is the primary method for setting up parallel task execution.
        Each task gets its own directory with a separate git working tree.

        Args:
            task_id: Unique task identifier
            branch_name: Branch to create (auto-generated if None)
            parent_branch: Branch to base from (for stacked PRs)
            parent_task_id: Parent task ID (for better error messages)
            wait_for_parent: Whether to wait for parent branch availability

        Returns:
            WorktreeInfo with paths and metadata

        Raises:
            WorktreeCreationError: If worktree cannot be created
            WorktreeLimitExceededError: If max_worktrees limit reached
            ParentBranchNotFoundError: If parent branch unavailable
        """
        async with self._lock:
            # Check worktree limit
            active_count = len([w for w in self.worktrees.values() if w.is_active])
            if active_count >= self.config.max_worktrees:
                raise WorktreeLimitExceededError(active_count, self.config.max_worktrees)

            # Generate branch name if not provided
            if not branch_name:
                branch_name = self._generate_branch_name(task_id)

            # Generate worktree path
            worktree_path = self._generate_worktree_path(task_id)

            # Wait for parent branch if needed
            if wait_for_parent:
                try:
                    await self._wait_for_parent_branch(parent_branch, parent_task_id)
                except ParentBranchNotFoundError:
                    # Fall back to base branch if parent not found
                    print(f"  ⚠️  Parent branch '{parent_branch}' not found, using 'main'")
                    parent_branch = "main"

            # Remove existing worktree if it exists
            if worktree_path.exists():
                print(f"  ⚠️  Removing existing worktree at {worktree_path}")
                await self._remove_worktree_path(worktree_path, force=True)

            # Create the worktree
            try:
                print(f"  📁 Creating worktree: {worktree_path}")
                print(f"     Branch: {branch_name} (from {parent_branch})")

                # Ensure parent branch is checked out locally if it's remote-only
                if parent_branch not in [h.name for h in self.repo.heads]:
                    try:
                        self.repo.git.checkout("-b", parent_branch, f"origin/{parent_branch}")
                        self.repo.git.checkout("-")  # Go back to previous branch
                    except GitCommandError:
                        pass  # Branch might already exist or other issue

                # Check if branch already exists
                existing_branches = [h.name for h in self.repo.heads]
                if branch_name in existing_branches:
                    print(f"  ⚠️  Branch '{branch_name}' already exists, deleting it first")
                    try:
                        # Check if it's checked out in any worktree
                        worktree_output = self.repo.git.worktree("list", "--porcelain")
                        if branch_name in worktree_output:
                            # Branch is in a worktree, generate unique name
                            timestamp = datetime.now().strftime("%H%M%S")
                            branch_name = f"{branch_name}-{timestamp}"
                            print(f"  ℹ️  Using unique branch name: {branch_name}")
                        else:
                            # Safe to delete
                            self.repo.git.branch("-D", branch_name)
                    except GitCommandError as e:
                        # Generate unique name if delete fails
                        timestamp = datetime.now().strftime("%H%M%S")
                        branch_name = f"{branch_name}-{timestamp}"
                        print(f"  ℹ️  Using unique branch name: {branch_name}")

                # Create worktree with new branch
                # git worktree add <path> -b <new-branch> <start-point>
                self.repo.git.worktree(
                    "add",
                    str(worktree_path),
                    "-b", branch_name,
                    parent_branch,
                )

                print(f"  ✓ Worktree created successfully")

            except GitCommandError as e:
                raise WorktreeCreationError(
                    task_id=task_id,
                    reason=str(e),
                    worktree_path=worktree_path,
                    parent_branch=parent_branch,
                )

            # Track the worktree
            info = WorktreeInfo(
                task_id=task_id,
                worktree_path=worktree_path,
                branch_name=branch_name,
                parent_branch=parent_branch,
            )
            self.worktrees[task_id] = info

            return info

    async def _remove_worktree_path(self, worktree_path: Path, force: bool = False) -> None:
        """Remove a worktree by path (internal helper).

        Args:
            worktree_path: Path to the worktree
            force: If True, force removal even with changes
        """
        try:
            if force:
                self.repo.git.worktree("remove", "--force", str(worktree_path))
            else:
                self.repo.git.worktree("remove", str(worktree_path))
        except GitCommandError:
            # If git worktree remove fails, try manual cleanup
            if worktree_path.exists():
                shutil.rmtree(str(worktree_path), ignore_errors=True)

        # Prune worktree references
        try:
            self.repo.git.worktree("prune")
        except GitCommandError:
            pass

    async def remove_worktree(self, task_id: str, force: bool = False) -> None:
        """Remove a worktree after task completion.

        This should be called in a finally block to ensure cleanup
        even if the task fails.

        Args:
            task_id: Task identifier
            force: If True, force removal even with uncommitted changes

        Raises:
            WorktreeCleanupError: If removal fails and force=False
        """
        async with self._lock:
            if task_id not in self.worktrees:
                return  # Already removed or never created

            info = self.worktrees[task_id]
            worktree_path = info.worktree_path

            print(f"  🧹 Removing worktree for task {task_id}")

            try:
                await self._remove_worktree_path(worktree_path, force=force)
                print(f"  ✓ Worktree removed: {worktree_path}")

            except Exception as e:
                if not force:
                    raise WorktreeCleanupError(
                        task_id=task_id,
                        reason=str(e),
                        worktree_path=worktree_path,
                    )
                # Force cleanup - remove directory manually
                if worktree_path.exists():
                    shutil.rmtree(str(worktree_path), ignore_errors=True)

            finally:
                # Always remove from tracking
                info.is_active = False
                del self.worktrees[task_id]

    async def cleanup_all(self) -> int:
        """Remove all active worktrees.

        Called during orchestrator shutdown to ensure clean state.

        Returns:
            Number of worktrees removed
        """
        async with self._lock:
            task_ids = list(self.worktrees.keys())

        removed = 0
        for task_id in task_ids:
            try:
                await self.remove_worktree(task_id, force=True)
                removed += 1
            except Exception as e:
                print(f"  ⚠️  Failed to remove worktree for {task_id}: {e}")

        # Final prune
        try:
            self.repo.git.worktree("prune")
        except GitCommandError:
            pass

        print(f"  ✓ Cleaned up {removed} worktrees")
        return removed

    async def cleanup_stale_worktrees(self, max_age_hours: int = 24) -> int:
        """Remove worktrees older than the specified age.

        Useful for cleaning up orphaned worktrees from crashed runs.

        Args:
            max_age_hours: Maximum age in hours before cleanup

        Returns:
            Number of worktrees removed
        """
        cutoff = datetime.now().timestamp() - (max_age_hours * 3600)
        removed = 0

        # Check filesystem for stale worktrees
        if self.worktree_base_path.exists():
            for entry in self.worktree_base_path.iterdir():
                if entry.is_dir():
                    try:
                        mtime = entry.stat().st_mtime
                        if mtime < cutoff:
                            print(f"  🧹 Removing stale worktree: {entry.name}")
                            await self._remove_worktree_path(entry, force=True)
                            removed += 1
                    except Exception as e:
                        print(f"  ⚠️  Failed to check/remove {entry}: {e}")

        if removed > 0:
            print(f"  ✓ Removed {removed} stale worktrees")

        return removed

    def get_worktree_path(self, task_id: str) -> Optional[Path]:
        """Get the worktree path for a task.

        Args:
            task_id: Task identifier

        Returns:
            Path to worktree, or None if not exists
        """
        info = self.worktrees.get(task_id)
        return info.worktree_path if info and info.is_active else None

    def is_worktree_active(self, task_id: str) -> bool:
        """Check if a worktree exists and is active.

        Args:
            task_id: Task identifier

        Returns:
            True if worktree is active
        """
        info = self.worktrees.get(task_id)
        return info is not None and info.is_active

    def get_active_worktrees(self) -> List[WorktreeInfo]:
        """Get all active worktrees.

        Returns:
            List of active WorktreeInfo objects
        """
        return [w for w in self.worktrees.values() if w.is_active]

    def list_worktrees(self) -> str:
        """Get a string representation of all worktrees.

        Useful for debugging and logging.

        Returns:
            Formatted string showing worktree status
        """
        lines = ["Active Worktrees:", "=" * 50]

        for task_id, info in self.worktrees.items():
            status = "🟢" if info.is_active else "🔴"
            lines.append(f"  {status} {task_id}")
            lines.append(f"     Path: {info.worktree_path}")
            lines.append(f"     Branch: {info.branch_name} <- {info.parent_branch}")
            lines.append(f"     Created: {info.created_at.strftime('%Y-%m-%d %H:%M:%S')}")

        if not self.worktrees:
            lines.append("  (no active worktrees)")

        return "\n".join(lines)
