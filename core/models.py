"""Core Pydantic models for Aether task orchestration."""

from enum import Enum
from typing import Any, Dict, List, Optional, Set
from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class AgentRole(str, Enum):
    """Specialized agent roles for different types of tasks."""

    BACKEND = "backend"
    FRONTEND = "frontend"
    FULLSTACK = "fullstack"
    TEST = "test"
    DEVOPS = "devops"
    DATABASE = "database"
    DOCUMENTATION = "documentation"


class TaskStatus(str, Enum):
    """Status of a task in the execution lifecycle."""

    PENDING = "pending"
    READY = "ready"  # Dependencies satisfied, ready to execute
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class TaskNode(BaseModel):
    """Represents a single task in the dependency graph."""

    id: str = Field(..., description="Unique identifier for the task")
    title: str = Field(..., description="Human-readable task title")
    description: str = Field(..., description="Detailed task description")
    role: AgentRole = Field(..., description="Agent role best suited for this task")
    estimated_complexity: int = Field(
        default=1, ge=1, le=10, description="Complexity score (1-10)"
    )
    dependencies: List[str] = Field(
        default_factory=list, description="List of task IDs this task depends on"
    )
    branch_name: Optional[str] = Field(
        default=None, description="Git branch name for this task"
    )
    parent_branch: Optional[str] = Field(
        default=None, description="Parent branch to checkout from (for stacked PRs)"
    )
    status: TaskStatus = Field(default=TaskStatus.PENDING)
    result: Optional[Dict[str, Any]] = Field(default=None, description="Task execution result")
    error: Optional[str] = Field(default=None, description="Error message if task failed")
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        """Ensure task ID is valid."""
        if not v or not v.strip():
            raise ValueError("Task ID cannot be empty")
        return v.strip()

    def can_execute(self, completed_tasks: Set[str]) -> bool:
        """Check if all dependencies are satisfied."""
        return all(dep_id in completed_tasks for dep_id in self.dependencies)


class TaskEdge(BaseModel):
    """Represents a dependency edge between two tasks."""

    from_task: str = Field(..., description="ID of the task that must complete first")
    to_task: str = Field(..., description="ID of the task that depends on from_task")
    edge_type: str = Field(default="dependency", description="Type of dependency relationship")


class TaskGraph(BaseModel):
    """Complete task dependency graph (DAG)."""

    ticket_id: str = Field(..., description="Linear ticket ID this graph was created from")
    title: str = Field(..., description="Overall title/goal from the ticket")
    description: str = Field(..., description="Full ticket description")
    nodes: List[TaskNode] = Field(..., description="All tasks in the graph")
    edges: List[TaskEdge] = Field(default_factory=list, description="Task dependencies")
    created_at: datetime = Field(default_factory=datetime.now)

    @field_validator("nodes")
    @classmethod
    def validate_nodes(cls, v: List[TaskNode]) -> List[TaskNode]:
        """Ensure at least one task exists and IDs are unique."""
        if not v:
            raise ValueError("Task graph must contain at least one task")
        ids = [node.id for node in v]
        if len(ids) != len(set(ids)):
            raise ValueError("Task IDs must be unique")
        return v

    @field_validator("edges")
    @classmethod
    def validate_edges(cls, v: List[TaskEdge], info) -> List[TaskEdge]:
        """Ensure edges reference valid task IDs."""
        if "nodes" not in info.data:
            return v
        node_ids = {node.id for node in info.data["nodes"]}
        for edge in v:
            if edge.from_task not in node_ids:
                raise ValueError(f"Edge references unknown task: {edge.from_task}")
            if edge.to_task not in node_ids:
                raise ValueError(f"Edge references unknown task: {edge.to_task}")
        return v

    def get_task(self, task_id: str) -> Optional[TaskNode]:
        """Get a task by ID."""
        return next((node for node in self.nodes if node.id == task_id), None)

    def get_ready_tasks(self) -> List[TaskNode]:
        """Get all tasks that are ready to execute (dependencies satisfied)."""
        completed = {node.id for node in self.nodes if node.status == TaskStatus.COMPLETED}
        return [
            node
            for node in self.nodes
            if node.status == TaskStatus.PENDING and node.can_execute(completed)
        ]

    def is_complete(self) -> bool:
        """Check if all tasks are complete."""
        return all(
            node.status in [TaskStatus.COMPLETED, TaskStatus.SKIPPED] for node in self.nodes
        )

    def has_failures(self) -> bool:
        """Check if any tasks have failed."""
        return any(node.status == TaskStatus.FAILED for node in self.nodes)


class WorkspaceConfig(BaseModel):
    """Configuration for a workspace (GitHub repo + E2B sandbox)."""

    repo_url: str = Field(..., description="GitHub repository URL")
    repo_name: str = Field(..., description="Repository name (owner/repo)")
    base_branch: str = Field(default="main", description="Base branch for PRs")
    clone_path: Optional[str] = Field(default=None, description="Local clone path")
    e2b_template: str = Field(
        default="code-interpreter-python", description="E2B sandbox template"
    )


class ExecutionContext(BaseModel):
    """Runtime context for task execution."""

    task_graph: TaskGraph
    workspace: WorkspaceConfig
    max_parallel: int = Field(default=4, ge=1, le=10)
    timeout_seconds: int = Field(default=300, ge=60, le=3600)
    dry_run: bool = Field(default=False, description="If True, don't actually execute")
    human_approval_required: bool = Field(default=True)


class AgentMessage(BaseModel):
    """Message from an agent during task execution."""

    task_id: str
    timestamp: datetime = Field(default_factory=datetime.now)
    role: AgentRole
    message_type: str  # "status", "log", "error", "output"
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PRStackItem(BaseModel):
    """Represents a single PR in a stacked PR chain."""

    task_id: str
    branch_name: str
    parent_branch: str
    pr_number: Optional[int] = None
    pr_url: Optional[str] = None
    status: str = Field(default="draft")  # draft, ready, approved, merged
