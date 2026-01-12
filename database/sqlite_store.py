"""SQLite-based persistence layer for Aether using LangGraph checkpointing.

This module provides state persistence for the orchestration system, allowing:
- Resume from crashes using thread_id
- Store agent outputs and shared memory
- Track execution history
"""

import asyncio
import json
import sqlite3
from typing import Any, Dict, Optional
from datetime import datetime
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from aether.workers.agent_factory import AgentOutputContract


class AetherStatePersistence:
    """Manages state persistence for Aether orchestration.

    Uses LangGraph's AsyncSqliteSaver for checkpoint management and
    additional tables for Aether-specific state.
    """

    def __init__(self, db_path: str = ".aether/state.db"):
        """Initialize the persistence layer.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        # LangGraph checkpointer for state graph
        self.checkpointer = AsyncSqliteSaver.from_conn_string(str(self.db_path))

        # Initialize Aether-specific tables
        self._init_aether_tables()

    def _init_aether_tables(self) -> None:
        """Initialize Aether-specific tables for tracking execution state."""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        # Execution threads table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS execution_threads (
                thread_id TEXT PRIMARY KEY,
                ticket_id TEXT NOT NULL,
                ticket_title TEXT,
                ticket_description TEXT,
                status TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP
            )
        """)

        # Task outputs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS task_outputs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                thread_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                success INTEGER NOT NULL,
                output TEXT,
                files_modified TEXT,
                commands_executed TEXT,
                validations TEXT,
                artifacts TEXT,
                shared_state TEXT,
                error TEXT,
                execution_time_seconds REAL,
                cost_estimate REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (thread_id) REFERENCES execution_threads(thread_id),
                UNIQUE(thread_id, task_id)
            )
        """)

        # Shared memory table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shared_memory (
                thread_id TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (thread_id, key),
                FOREIGN KEY (thread_id) REFERENCES execution_threads(thread_id)
            )
        """)

        # Git branch tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS git_branches (
                thread_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                branch_name TEXT NOT NULL,
                parent_branch TEXT,
                commit_sha TEXT,
                pr_number INTEGER,
                pr_url TEXT,
                status TEXT DEFAULT 'created',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (thread_id, task_id),
                FOREIGN KEY (thread_id) REFERENCES execution_threads(thread_id)
            )
        """)

        conn.commit()
        conn.close()

    async def create_thread(
        self,
        ticket_id: str,
        ticket_title: str,
        ticket_description: str,
        thread_id: Optional[str] = None,
    ) -> str:
        """Create a new execution thread.

        Args:
            ticket_id: Linear ticket ID
            ticket_title: Ticket title
            ticket_description: Full ticket description
            thread_id: Optional thread ID (if not provided, will be generated)

        Returns:
            thread_id for this execution
        """
        # Generate thread_id from ticket_id and timestamp if not provided
        if thread_id is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            thread_id = f"{ticket_id}_{timestamp}"

        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO execution_threads
            (thread_id, ticket_id, ticket_title, ticket_description, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (thread_id, ticket_id, ticket_title, ticket_description, "created"),
        )

        conn.commit()
        conn.close()

        return thread_id

    async def update_thread_status(self, thread_id: str, status: str) -> None:
        """Update the status of an execution thread.

        Args:
            thread_id: Thread identifier
            status: New status (created, running, completed, failed, paused)
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE execution_threads
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE thread_id = ?
            """,
            (status, thread_id),
        )

        if status == "completed":
            cursor.execute(
                """
                UPDATE execution_threads
                SET completed_at = CURRENT_TIMESTAMP
                WHERE thread_id = ?
                """,
                (thread_id,),
            )

        conn.commit()
        conn.close()

    async def save_task_output(
        self,
        thread_id: str,
        task_id: str,
        output: AgentOutputContract,
    ) -> None:
        """Save an agent's output to the database.

        Args:
            thread_id: Thread identifier
            task_id: Task identifier
            output: Agent output contract
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT OR REPLACE INTO task_outputs
            (thread_id, task_id, success, output, files_modified, commands_executed,
             validations, artifacts, shared_state, error, execution_time_seconds, cost_estimate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                thread_id,
                task_id,
                1 if output.success else 0,
                output.output,
                json.dumps(output.files_modified),
                json.dumps(output.commands_executed),
                json.dumps([v.dict() for v in output.validations]),
                json.dumps(output.artifacts),
                json.dumps(output.shared_state),
                output.error,
                output.execution_time_seconds,
                output.cost_estimate,
            ),
        )

        conn.commit()
        conn.close()

    async def get_task_output(
        self,
        thread_id: str,
        task_id: str,
    ) -> Optional[AgentOutputContract]:
        """Retrieve a task's output from the database.

        Args:
            thread_id: Thread identifier
            task_id: Task identifier

        Returns:
            AgentOutputContract if found, None otherwise
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT * FROM task_outputs
            WHERE thread_id = ? AND task_id = ?
            """,
            (thread_id, task_id),
        )

        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return AgentOutputContract(
            success=bool(row["success"]),
            output=row["output"],
            files_modified=json.loads(row["files_modified"]),
            commands_executed=json.loads(row["commands_executed"]),
            validations=json.loads(row["validations"]),
            artifacts=json.loads(row["artifacts"]),
            shared_state=json.loads(row["shared_state"]),
            error=row["error"],
            execution_time_seconds=row["execution_time_seconds"],
            cost_estimate=row["cost_estimate"],
        )

    async def get_completed_tasks(self, thread_id: str) -> Dict[str, AgentOutputContract]:
        """Get all completed tasks for a thread.

        Args:
            thread_id: Thread identifier

        Returns:
            Dict mapping task_id to AgentOutputContract
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT * FROM task_outputs
            WHERE thread_id = ?
            """,
            (thread_id,),
        )

        rows = cursor.fetchall()
        conn.close()

        results = {}
        for row in rows:
            results[row["task_id"]] = AgentOutputContract(
                success=bool(row["success"]),
                output=row["output"],
                files_modified=json.loads(row["files_modified"]),
                commands_executed=json.loads(row["commands_executed"]),
                validations=json.loads(row["validations"]),
                artifacts=json.loads(row["artifacts"]),
                shared_state=json.loads(row["shared_state"]),
                error=row["error"],
                execution_time_seconds=row["execution_time_seconds"],
                cost_estimate=row["cost_estimate"],
            )

        return results

    async def save_shared_memory(
        self,
        thread_id: str,
        key: str,
        value: Any,
    ) -> None:
        """Save a value to shared memory.

        Args:
            thread_id: Thread identifier
            key: Memory key
            value: Value to store (will be JSON serialized)
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT OR REPLACE INTO shared_memory
            (thread_id, key, value, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (thread_id, key, json.dumps(value)),
        )

        conn.commit()
        conn.close()

    async def get_shared_memory(self, thread_id: str) -> Dict[str, Any]:
        """Get all shared memory for a thread.

        Args:
            thread_id: Thread identifier

        Returns:
            Dict of all shared memory
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT key, value FROM shared_memory
            WHERE thread_id = ?
            """,
            (thread_id,),
        )

        rows = cursor.fetchall()
        conn.close()

        return {row["key"]: json.loads(row["value"]) for row in rows}

    async def save_git_branch(
        self,
        thread_id: str,
        task_id: str,
        branch_name: str,
        parent_branch: str,
        commit_sha: Optional[str] = None,
    ) -> None:
        """Save Git branch information.

        Args:
            thread_id: Thread identifier
            task_id: Task identifier
            branch_name: Name of the created branch
            parent_branch: Parent branch
            commit_sha: Commit SHA (optional)
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT OR REPLACE INTO git_branches
            (thread_id, task_id, branch_name, parent_branch, commit_sha, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (thread_id, task_id, branch_name, parent_branch, commit_sha, "created"),
        )

        conn.commit()
        conn.close()

    async def update_git_branch(
        self,
        thread_id: str,
        task_id: str,
        commit_sha: Optional[str] = None,
        pr_number: Optional[int] = None,
        pr_url: Optional[str] = None,
        status: Optional[str] = None,
    ) -> None:
        """Update Git branch information.

        Args:
            thread_id: Thread identifier
            task_id: Task identifier
            commit_sha: Commit SHA
            pr_number: Pull request number
            pr_url: Pull request URL
            status: Branch status
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        updates = []
        params = []

        if commit_sha:
            updates.append("commit_sha = ?")
            params.append(commit_sha)
        if pr_number:
            updates.append("pr_number = ?")
            params.append(pr_number)
        if pr_url:
            updates.append("pr_url = ?")
            params.append(pr_url)
        if status:
            updates.append("status = ?")
            params.append(status)

        if updates:
            params.extend([thread_id, task_id])
            cursor.execute(
                f"""
                UPDATE git_branches
                SET {', '.join(updates)}
                WHERE thread_id = ? AND task_id = ?
                """,
                params,
            )

        conn.commit()
        conn.close()

    async def get_git_branch(self, thread_id: str, task_id: str) -> Optional[Dict[str, Any]]:
        """Get Git branch information for a task.

        Args:
            thread_id: Thread identifier
            task_id: Task identifier

        Returns:
            Dict with branch information or None
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT * FROM git_branches
            WHERE thread_id = ? AND task_id = ?
            """,
            (thread_id, task_id),
        )

        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        return dict(row)

    async def can_resume(self, thread_id: str) -> bool:
        """Check if a thread can be resumed.

        Args:
            thread_id: Thread identifier

        Returns:
            True if thread exists and can be resumed
        """
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT status FROM execution_threads
            WHERE thread_id = ?
            """,
            (thread_id,),
        )

        row = cursor.fetchone()
        conn.close()

        if not row:
            return False

        status = row[0]
        return status in ["created", "running", "paused"]

    async def get_thread_summary(self, thread_id: str) -> Dict[str, Any]:
        """Get a summary of thread execution.

        Args:
            thread_id: Thread identifier

        Returns:
            Summary dict with statistics
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Get thread info
        cursor.execute(
            """
            SELECT * FROM execution_threads
            WHERE thread_id = ?
            """,
            (thread_id,),
        )
        thread = cursor.fetchone()

        # Get task statistics
        cursor.execute(
            """
            SELECT
                COUNT(*) as total_tasks,
                SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successful_tasks,
                SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as failed_tasks,
                SUM(execution_time_seconds) as total_time,
                SUM(cost_estimate) as total_cost
            FROM task_outputs
            WHERE thread_id = ?
            """,
            (thread_id,),
        )
        stats = cursor.fetchone()

        conn.close()

        return {
            "thread_id": thread_id,
            "ticket_id": thread["ticket_id"] if thread else None,
            "status": thread["status"] if thread else "unknown",
            "created_at": thread["created_at"] if thread else None,
            "total_tasks": stats["total_tasks"] if stats else 0,
            "successful_tasks": stats["successful_tasks"] if stats else 0,
            "failed_tasks": stats["failed_tasks"] if stats else 0,
            "total_time_seconds": stats["total_time"] if stats else 0,
            "total_cost": stats["total_cost"] if stats else 0,
        }


# Global instance
_persistence: Optional[AetherStatePersistence] = None


def get_persistence(db_path: Optional[str] = None) -> AetherStatePersistence:
    """Get or create the global persistence instance.

    Args:
        db_path: Path to SQLite database (if None, uses default in project root)

    Returns:
        AetherStatePersistence instance
    """
    global _persistence
    if _persistence is None:
        if db_path is None:
            # Use absolute path relative to project root
            project_root = Path(__file__).parent.parent.parent
            db_path = str(project_root / ".aether" / "state.db")
        _persistence = AetherStatePersistence(db_path)
    return _persistence
