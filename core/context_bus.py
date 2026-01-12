"""Context Bus for real-time context sharing between parallel tasks.

This module implements a thread-safe context bus that:
- Captures file contents when tasks complete
- Stores generated code for dependent tasks to consume
- Supports real-time broadcast to active workers (Level 2)
- Enforces memory limits to prevent resource exhaustion
"""

import asyncio
import fnmatch
import hashlib
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set


@dataclass
class GeneratedFile:
    """Represents a captured file from a completed task."""

    file_path: str  # Relative path within repo
    content: str
    size_bytes: int
    task_id: str
    captured_at: datetime = field(default_factory=datetime.now)
    content_hash: str = ""  # SHA-256 for deduplication

    def __post_init__(self):
        if not self.content_hash:
            self.content_hash = hashlib.sha256(self.content.encode()).hexdigest()[:16]


@dataclass
class TaskContext:
    """Aggregated context for a single task's outputs."""

    task_id: str
    files: Dict[str, GeneratedFile] = field(default_factory=dict)  # path -> GeneratedFile
    success: bool = False
    shared_state: Dict[str, Any] = field(default_factory=dict)
    total_size_bytes: int = 0
    captured_at: Optional[datetime] = None


class ContextBusConfig:
    """Configuration for the Context Bus."""

    def __init__(
        self,
        max_file_size_kb: int = 500,  # Max size per file
        max_total_size_mb: int = 50,  # Max total memory usage
        max_files_per_task: int = 20,  # Max files to capture per task
        excluded_patterns: Optional[List[str]] = None,  # Patterns to exclude
        included_extensions: Optional[List[str]] = None,  # Extensions to include
    ):
        self.max_file_size_bytes = max_file_size_kb * 1024
        self.max_total_size_bytes = max_total_size_mb * 1024 * 1024
        self.max_files_per_task = max_files_per_task
        self.excluded_patterns = excluded_patterns or [
            "*.pyc",
            "__pycache__/*",
            ".git/*",
            "node_modules/*",
            "*.lock",
            "*.log",
            ".env*",
            "*.db",
            "*.sqlite",
        ]
        self.included_extensions = included_extensions or [
            ".py",
            ".ts",
            ".tsx",
            ".js",
            ".jsx",
            ".go",
            ".rs",
            ".java",
            ".kt",
            ".swift",
            ".rb",
            ".php",
            ".sql",
            ".yaml",
            ".yml",
            ".json",
            ".toml",
            ".md",
        ]


class ContextBus:
    """Thread-safe context bus for sharing generated code between tasks.

    Level 1 (MVP): Store-and-retrieve model
        - Capture file contents when task completes
        - Dependent tasks retrieve on demand

    Level 2 (Advanced): Real-time broadcast
        - Subscribers receive updates as they happen
        - Useful for long-running parallel tasks
    """

    def __init__(self, config: Optional[ContextBusConfig] = None):
        """Initialize the Context Bus.

        Args:
            config: Optional configuration (uses defaults if not provided)
        """
        self.config = config or ContextBusConfig()

        # Thread-safe storage
        self._lock = asyncio.Lock()

        # Task contexts: task_id -> TaskContext
        self._contexts: Dict[str, TaskContext] = OrderedDict()

        # Total memory usage tracking
        self._total_size_bytes = 0

        # Level 2: Subscribers for real-time updates
        # subscriber_id -> (task_ids_of_interest, callback)
        self._subscribers: Dict[str, tuple] = {}

    # =========================================================================
    # Level 1: Store and Retrieve (MVP)
    # =========================================================================

    async def capture_task_output(
        self,
        task_id: str,
        worktree_path: Path,
        modified_files: List[str],
        success: bool,
        shared_state: Optional[Dict[str, Any]] = None,
    ) -> TaskContext:
        """Capture file contents from a completed task.

        This is the primary capture method called after task completion.

        Args:
            task_id: Identifier of the completed task
            worktree_path: Path to the task's worktree
            modified_files: List of modified file paths (relative to worktree)
            success: Whether the task succeeded
            shared_state: Optional shared state dict

        Returns:
            TaskContext with captured files
        """
        async with self._lock:
            context = TaskContext(
                task_id=task_id,
                success=success,
                shared_state=shared_state or {},
                captured_at=datetime.now(),
            )

            files_captured = 0

            for file_path in modified_files:
                # Enforce per-task file limit
                if files_captured >= self.config.max_files_per_task:
                    print(f"  ⚠️  ContextBus: File limit reached for {task_id}")
                    break

                # Skip excluded patterns
                if self._should_exclude(file_path):
                    continue

                # Only include allowed extensions
                if not self._should_include(file_path):
                    continue

                # Resolve full path
                if Path(file_path).is_absolute():
                    full_path = Path(file_path)
                else:
                    full_path = worktree_path / file_path

                if not full_path.exists() or not full_path.is_file():
                    continue

                try:
                    content = full_path.read_text(encoding="utf-8")
                    size_bytes = len(content.encode("utf-8"))

                    # Enforce per-file size limit
                    if size_bytes > self.config.max_file_size_bytes:
                        print(
                            f"  ⚠️  ContextBus: File too large: {file_path} ({size_bytes/1024:.1f}KB)"
                        )
                        continue

                    # Enforce total memory limit
                    if self._total_size_bytes + size_bytes > self.config.max_total_size_bytes:
                        print(f"  ⚠️  ContextBus: Memory limit reached, evicting old entries")
                        self._evict_oldest_entries(size_bytes)

                    # Create GeneratedFile
                    generated_file = GeneratedFile(
                        file_path=file_path,
                        content=content,
                        size_bytes=size_bytes,
                        task_id=task_id,
                    )

                    context.files[file_path] = generated_file
                    context.total_size_bytes += size_bytes
                    self._total_size_bytes += size_bytes
                    files_captured += 1

                    print(f"  ✓ ContextBus: Captured {file_path} ({size_bytes/1024:.1f}KB)")

                except UnicodeDecodeError:
                    # Skip binary files
                    print(f"  ⚠️  ContextBus: Skipping binary file: {file_path}")
                    continue
                except IOError as e:
                    print(f"  ⚠️  ContextBus: Could not read {file_path}: {e}")
                    continue

            # Store context
            self._contexts[task_id] = context

            # Level 2: Notify subscribers
            await self._notify_subscribers(task_id, context)

            print(
                f"  ✓ ContextBus: Captured {files_captured} files for {task_id} "
                f"({context.total_size_bytes/1024:.1f}KB)"
            )

            return context

    async def get_dependency_context(
        self,
        dependency_task_ids: List[str],
        max_total_size_kb: int = 200,
    ) -> Dict[str, str]:
        """Get aggregated file contents from dependency tasks.

        This method retrieves captured files from completed dependency tasks
        to inject into a dependent task's prompt.

        Args:
            dependency_task_ids: List of task IDs this task depends on
            max_total_size_kb: Maximum total size to return

        Returns:
            Dict mapping file_path to content (for injection into code_snippets)
        """
        async with self._lock:
            result: Dict[str, str] = {}
            total_size = 0
            max_size_bytes = max_total_size_kb * 1024

            for task_id in dependency_task_ids:
                context = self._contexts.get(task_id)
                if not context or not context.success:
                    continue

                for file_path, generated_file in context.files.items():
                    # Check size limit
                    if total_size + generated_file.size_bytes > max_size_bytes:
                        print(f"  ⚠️  ContextBus: Size limit reached for dependency context")
                        return result

                    # Skip if path already exists (first wins)
                    if file_path in result:
                        continue

                    result[file_path] = generated_file.content
                    total_size += generated_file.size_bytes

            return result

    def get_dependency_context_sync(
        self,
        dependency_task_ids: List[str],
        max_total_size_kb: int = 200,
    ) -> Dict[str, str]:
        """Synchronous version of get_dependency_context.

        Used when called from non-async context.
        """
        result: Dict[str, str] = {}
        total_size = 0
        max_size_bytes = max_total_size_kb * 1024

        for task_id in dependency_task_ids:
            context = self._contexts.get(task_id)
            if not context or not context.success:
                continue

            for file_path, generated_file in context.files.items():
                if total_size + generated_file.size_bytes > max_size_bytes:
                    return result

                if file_path in result:
                    continue

                result[file_path] = generated_file.content
                total_size += generated_file.size_bytes

        return result

    def get_context_for_task(self, task_id: str) -> Optional[TaskContext]:
        """Get the captured context for a specific task.

        Args:
            task_id: Task identifier

        Returns:
            TaskContext if available, None otherwise
        """
        return self._contexts.get(task_id)

    # =========================================================================
    # Level 2: Real-time Broadcast (Advanced)
    # =========================================================================

    async def subscribe(
        self,
        subscriber_id: str,
        task_ids_of_interest: Set[str],
        callback: Callable,
    ) -> None:
        """Subscribe to real-time updates for specific task completions.

        Used by parallel workers to receive updates as dependency tasks complete.

        Args:
            subscriber_id: Unique identifier for the subscriber
            task_ids_of_interest: Set of task IDs to watch
            callback: Async callback(task_id, context) when task completes
        """
        async with self._lock:
            self._subscribers[subscriber_id] = (task_ids_of_interest, callback)
            print(
                f"  📡 ContextBus: Subscriber {subscriber_id} watching "
                f"{len(task_ids_of_interest)} tasks"
            )

    async def unsubscribe(self, subscriber_id: str) -> None:
        """Remove a subscriber.

        Args:
            subscriber_id: Subscriber to remove
        """
        async with self._lock:
            if subscriber_id in self._subscribers:
                del self._subscribers[subscriber_id]

    async def _notify_subscribers(self, task_id: str, context: TaskContext) -> None:
        """Notify subscribers interested in a completed task.

        Called internally when a task's context is captured.
        """
        for subscriber_id, (task_ids, callback) in self._subscribers.items():
            if task_id in task_ids:
                try:
                    await callback(task_id, context)
                    print(f"  📡 ContextBus: Notified {subscriber_id} about {task_id}")
                except Exception as e:
                    print(f"  ⚠️  ContextBus: Subscriber callback failed: {e}")

    # =========================================================================
    # Memory Management
    # =========================================================================

    def _should_exclude(self, file_path: str) -> bool:
        """Check if file should be excluded based on patterns."""
        for pattern in self.config.excluded_patterns:
            if fnmatch.fnmatch(file_path, pattern):
                return True
        return False

    def _should_include(self, file_path: str) -> bool:
        """Check if file extension is in the include list."""
        ext = Path(file_path).suffix.lower()
        return ext in self.config.included_extensions

    def _evict_oldest_entries(self, required_space: int) -> None:
        """Evict oldest task contexts to free up memory.

        Uses LRU-style eviction based on capture time.
        """
        while self._total_size_bytes + required_space > self.config.max_total_size_bytes:
            if not self._contexts:
                break

            # Remove oldest (first in OrderedDict)
            oldest_task_id = next(iter(self._contexts))
            oldest_context = self._contexts.pop(oldest_task_id)
            self._total_size_bytes -= oldest_context.total_size_bytes

            print(
                f"  🗑️  ContextBus: Evicted {oldest_task_id} "
                f"({oldest_context.total_size_bytes/1024:.1f}KB)"
            )

    async def cleanup(self) -> None:
        """Clean up all stored contexts."""
        async with self._lock:
            self._contexts.clear()
            self._subscribers.clear()
            self._total_size_bytes = 0
            print("  ✓ ContextBus: Cleaned up all contexts")

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the context bus."""
        return {
            "total_tasks": len(self._contexts),
            "total_size_kb": self._total_size_bytes / 1024,
            "total_files": sum(len(c.files) for c in self._contexts.values()),
            "subscribers": len(self._subscribers),
            "config": {
                "max_file_size_kb": self.config.max_file_size_bytes / 1024,
                "max_total_size_mb": self.config.max_total_size_bytes / (1024 * 1024),
            },
        }
