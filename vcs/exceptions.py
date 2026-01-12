"""Exceptions for VCS operations.

This module defines custom exceptions for git and worktree operations,
providing clear error messages and context for debugging.
"""

from pathlib import Path
from typing import Optional


class VCSError(Exception):
    """Base exception for all VCS operations."""
    pass


class WorktreeError(VCSError):
    """Base exception for worktree operations."""
    pass


class WorktreeCreationError(WorktreeError):
    """Failed to create a git worktree.

    Raised when `git worktree add` fails due to:
    - Invalid parent branch
    - Disk space issues
    - Permission problems
    - Git lock contention
    """

    def __init__(
        self,
        task_id: str,
        reason: str,
        worktree_path: Optional[Path] = None,
        parent_branch: Optional[str] = None,
    ):
        self.task_id = task_id
        self.reason = reason
        self.worktree_path = worktree_path
        self.parent_branch = parent_branch

        message = f"Failed to create worktree for task '{task_id}': {reason}"
        if parent_branch:
            message += f" (parent branch: {parent_branch})"
        if worktree_path:
            message += f" (path: {worktree_path})"

        super().__init__(message)


class WorktreeCleanupError(WorktreeError):
    """Failed to remove a git worktree.

    Raised when `git worktree remove` fails due to:
    - Worktree has uncommitted changes
    - Directory locked by another process
    - Permission issues
    """

    def __init__(
        self,
        task_id: str,
        reason: str,
        worktree_path: Optional[Path] = None,
    ):
        self.task_id = task_id
        self.reason = reason
        self.worktree_path = worktree_path

        message = f"Failed to cleanup worktree for task '{task_id}': {reason}"
        if worktree_path:
            message += f" (path: {worktree_path})"

        super().__init__(message)


class ParentBranchNotFoundError(WorktreeError):
    """Parent branch doesn't exist locally or remotely.

    This typically occurs in stacked PR workflows when:
    - Parent task hasn't completed yet
    - Parent task's branch hasn't been pushed
    - Parent branch was deleted

    The recommended handling is to retry with exponential backoff,
    as the parent task may still be in progress.
    """

    def __init__(
        self,
        parent_branch: str,
        parent_task_id: Optional[str] = None,
        searched_locations: Optional[list] = None,
    ):
        self.parent_branch = parent_branch
        self.parent_task_id = parent_task_id
        self.searched_locations = searched_locations or ["local", "origin"]

        if parent_task_id:
            message = (
                f"Parent branch '{parent_branch}' from task '{parent_task_id}' not found. "
                f"Searched: {', '.join(self.searched_locations)}. "
                "The parent task may still be in progress."
            )
        else:
            message = (
                f"Branch '{parent_branch}' not found. "
                f"Searched: {', '.join(self.searched_locations)}."
            )

        super().__init__(message)


class WorktreeLimitExceededError(WorktreeError):
    """Maximum number of concurrent worktrees exceeded.

    Raised when trying to create more worktrees than the configured limit.
    This prevents resource exhaustion on the filesystem.
    """

    def __init__(self, current_count: int, max_count: int):
        self.current_count = current_count
        self.max_count = max_count

        message = (
            f"Worktree limit exceeded: {current_count} active worktrees, "
            f"maximum is {max_count}. Wait for tasks to complete or increase limit."
        )

        super().__init__(message)


class WorktreeLockError(WorktreeError):
    """Failed to acquire lock for worktree operation.

    Raised when concurrent operations conflict. The operation should
    be retried after a brief delay.
    """

    def __init__(self, operation: str, timeout_seconds: float):
        self.operation = operation
        self.timeout_seconds = timeout_seconds

        message = (
            f"Failed to acquire lock for '{operation}' after {timeout_seconds}s. "
            "Another worktree operation may be in progress."
        )

        super().__init__(message)
