"""Workspace boundary validation to prevent git operations outside designated repositories.

This module ensures that all git operations stay within the intended repository boundaries
and do not leak into parent directories or user home folders.

Supports both main repository paths and git worktree paths for parallel execution.
"""

import os
from pathlib import Path
from typing import List, Set, Optional


class WorkspaceBoundaryViolation(Exception):
    """Raised when a git operation attempts to escape workspace boundaries."""
    pass


def find_git_repository(start_path: Optional[str] = None) -> Optional[str]:
    """Auto-detect git repository by searching upward from start path.

    Args:
        start_path: Directory to start search from (defaults to CWD)

    Returns:
        Absolute path to git repository root, or None if not found

    Example:
        >>> repo_path = find_git_repository()
        >>> if repo_path:
        >>>     print(f"Found repo at {repo_path}")
    """
    current = Path(start_path or os.getcwd()).resolve()
    home_dir = Path.home()

    # Search upward for .git folder, but stop at home directory
    while current != current.parent:
        # Don't search in or above home directory
        if current == home_dir or current in home_dir.parents:
            return None

        git_dir = current / ".git"
        if git_dir.exists() and git_dir.is_dir():
            return str(current)

        current = current.parent

    return None


class WorkspaceValidator:
    """Validates that file operations stay within workspace boundaries.

    Supports both the main repository path and registered worktree paths
    for parallel task execution.
    """

    # Files that should NEVER be staged
    FORBIDDEN_PATTERNS: Set[str] = {
        ".DS_Store",
        "*.pyc",
        "__pycache__",
        ".env",
        ".env.local",
        "*.log",
        "node_modules",
        "dist",
        "coverage",
        "build",
        ".venv",
        "venv",
        ".idea",
        ".vscode",
        "*.swp",
        "*.swo",
        "*~",
    }

    # File extensions to block
    FORBIDDEN_EXTENSIONS: Set[str] = {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".exe",
        ".dll",
        ".so",
        ".dylib",
    }

    def __init__(self, repo_path: str, worktree_paths: Optional[Set[Path]] = None):
        """Initialize workspace validator.

        Args:
            repo_path: Absolute path to the repository
            worktree_paths: Optional set of valid worktree paths

        Raises:
            WorkspaceBoundaryViolation: If repo_path is invalid
        """
        # Check if original path is absolute BEFORE resolving
        original_path = Path(repo_path)
        if not original_path.is_absolute():
            raise WorkspaceBoundaryViolation(
                f"Repository path must be absolute: {repo_path}"
            )

        # Now resolve to canonical absolute path
        self.repo_path = original_path.resolve()

        # Initialize worktree paths
        self.worktree_paths: Set[Path] = worktree_paths or set()

        # Check it's not home directory
        home_dir = Path.home()
        if self.repo_path == home_dir or self.repo_path in home_dir.parents:
            raise WorkspaceBoundaryViolation(
                f"Repository cannot be in or above home directory: {repo_path}"
            )

        # Verify .git exists (could be file for worktree or directory for main repo)
        git_dir = self.repo_path / ".git"
        if not git_dir.exists():
            raise WorkspaceBoundaryViolation(
                f"Not a git repository (no .git folder): {repo_path}"
            )

    def register_worktree(self, worktree_path: Path) -> None:
        """Register a worktree path as a valid workspace boundary.

        Args:
            worktree_path: Absolute path to a git worktree
        """
        resolved = worktree_path.resolve() if isinstance(worktree_path, Path) else Path(worktree_path).resolve()
        self.worktree_paths.add(resolved)

    def unregister_worktree(self, worktree_path: Path) -> None:
        """Unregister a worktree path.

        Args:
            worktree_path: Path to remove from valid boundaries
        """
        resolved = worktree_path.resolve() if isinstance(worktree_path, Path) else Path(worktree_path).resolve()
        self.worktree_paths.discard(resolved)

    def validate_cwd(self, cwd: str) -> None:
        """Validate that current working directory is within repo or worktree bounds.

        Args:
            cwd: Current working directory to validate

        Raises:
            WorkspaceBoundaryViolation: If cwd is outside repo and all worktrees
        """
        cwd_path = Path(cwd).resolve()

        # Check if within main repo_path
        try:
            cwd_path.relative_to(self.repo_path)
            return  # Valid - within main repo
        except ValueError:
            pass  # Not in main repo, check worktrees

        # Check if within any registered worktree
        for worktree_path in self.worktree_paths:
            try:
                cwd_path.relative_to(worktree_path)
                return  # Valid - within a worktree
            except ValueError:
                continue

        # Not in repo or any worktree
        worktree_info = f" or any of {len(self.worktree_paths)} registered worktrees" if self.worktree_paths else ""
        raise WorkspaceBoundaryViolation(
            f"Working directory {cwd} is outside repository {self.repo_path}{worktree_info}"
        )

    def validate_file(self, file_path: str) -> None:
        """Validate that a file is safe to stage.

        Args:
            file_path: Relative or absolute file path

        Raises:
            WorkspaceBoundaryViolation: If file should not be staged
        """
        file_name = Path(file_path).name
        file_ext = Path(file_path).suffix

        # Check forbidden patterns
        for pattern in self.FORBIDDEN_PATTERNS:
            if pattern.startswith("*"):
                if file_name.endswith(pattern[1:]):
                    raise WorkspaceBoundaryViolation(
                        f"Cannot stage forbidden file: {file_path} (matches {pattern})"
                    )
            else:
                if file_name == pattern or pattern in file_path:
                    raise WorkspaceBoundaryViolation(
                        f"Cannot stage forbidden file: {file_path} (matches {pattern})"
                    )

        # Check forbidden extensions
        if file_ext in self.FORBIDDEN_EXTENSIONS:
            raise WorkspaceBoundaryViolation(
                f"Cannot stage binary/media file: {file_path} (extension {file_ext})"
            )

    def filter_files(self, files: List[str]) -> List[str]:
        """Filter a list of files, removing forbidden ones.

        Args:
            files: List of file paths to filter

        Returns:
            Filtered list of safe files
        """
        safe_files = []

        for file_path in files:
            try:
                self.validate_file(file_path)
                safe_files.append(file_path)
            except WorkspaceBoundaryViolation as e:
                print(f"  ⚠️  Skipping file: {e}")

        return safe_files

    def get_absolute_path(self) -> Path:
        """Get the absolute repository path.

        Returns:
            Absolute path to repository
        """
        return self.repo_path
