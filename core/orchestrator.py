"""LangGraph-based orchestrator for parallel task execution."""

import asyncio
from typing import Any, Dict, List, Optional, TypedDict
from datetime import datetime

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from aether.core.models import (
    TaskGraph,
    TaskNode,
    TaskStatus,
    ExecutionContext,
    AgentMessage,
)
from aether.workers.sandbox import Workspace
from aether.workers.agent_factory import AgentFactory, OrchestrationLoop, AgentInputContract, AgentOutputContract
from aether.vcs.git_manager import GitManager
from aether.vcs.git_stacker import GitStacker
from aether.vcs.workspace_validator import WorkspaceBoundaryViolation, find_git_repository
from aether.vcs.worktree_manager import WorktreeManager, WorktreeConfig
from aether.database.sqlite_store import get_persistence
from aether.core.context_bus import ContextBus, ContextBusConfig


class OrchestratorState(TypedDict):
    """State for the orchestrator graph."""

    task_graph: TaskGraph
    execution_context: ExecutionContext
    current_batch: List[str]  # Task IDs currently being executed
    completed_tasks: List[str]  # Task IDs that have completed
    failed_tasks: List[str]  # Task IDs that have failed
    messages: List[AgentMessage]  # Messages from agents
    task_outputs: Dict[str, AgentOutputContract]  # Outputs from completed tasks
    task_worktrees: Dict[str, str]  # Task ID -> worktree path (for parallel execution)
    error: Optional[str]
    awaiting_approval: bool


class Orchestrator:
    """Orchestrates parallel execution of tasks using LangGraph."""

    def __init__(
        self,
        execution_context: ExecutionContext,
        thread_id: Optional[str] = None,
        repo_path: Optional[str] = None,
    ):
        """Initialize the orchestrator.

        Args:
            execution_context: Execution context with task graph and settings
            thread_id: Optional thread ID for persistence
            repo_path: Optional absolute path to git repository. If not provided,
                      auto-detects from current working directory.

        Raises:
            WorkspaceBoundaryViolation: If repo_path is invalid
            ValueError: If git operations required but no repo found
        """
        self.context = execution_context
        self.task_graph = execution_context.task_graph
        self.workspace: Optional[Workspace] = None
        self.git_manager: Optional[GitManager] = None
        self.git_stacker: Optional[GitStacker] = None
        self.worktree_manager: Optional[WorktreeManager] = None
        self.semaphore: Optional[asyncio.Semaphore] = None
        self.thread_id = thread_id
        self.persistence = get_persistence()

        # Initialize Context Bus for sharing generated code between tasks
        self.context_bus = ContextBus(
            config=ContextBusConfig(
                max_file_size_kb=500,
                max_total_size_mb=50,
                max_files_per_task=20,
            )
        )
        print("✓ Context Bus initialized for cross-task code sharing")

        # Initialize GitStacker with auto-detection or explicit path
        if execution_context.workspace:
            import os

            # Auto-detect repo path if not provided
            detected_repo_path = repo_path
            if not detected_repo_path:
                detected_repo_path = find_git_repository()
                if detected_repo_path:
                    print(f"🔍 Auto-detected git repository: {detected_repo_path}")
                else:
                    print("⚠️  No git repository found - git operations will be disabled")
                    print("   Run from within a git repository or provide repo_path explicitly")

            # Initialize GitStacker and WorktreeManager if we have a valid repo path
            if detected_repo_path:
                try:
                    # Initialize WorktreeManager for parallel execution
                    self.worktree_manager = WorktreeManager(
                        repo_path=detected_repo_path,
                        config=WorktreeConfig(
                            worktree_dir=".aether-worktrees",
                            max_worktrees=execution_context.max_parallel + 2,  # buffer
                            cleanup_on_failure=True,
                        ),
                    )
                    print(f"✓ Worktree manager initialized (max: {execution_context.max_parallel + 2})")

                    # Note: Stale worktree cleanup is done in _initialize_node (async context)

                    # Initialize GitStacker with worktree manager
                    self.git_stacker = GitStacker(
                        repo_path=detected_repo_path,
                        workspace_config=execution_context.workspace,
                        github_token=os.getenv("GITHUB_TOKEN"),
                        worktree_manager=self.worktree_manager,
                    )
                    print(f"✓ Git operations enabled for: {detected_repo_path}")
                except WorkspaceBoundaryViolation as e:
                    print(f"⚠️  Git repository validation failed: {e}")
                    print("   Git operations will be disabled")
                    self.git_stacker = None
                    self.worktree_manager = None
                except Exception as e:
                    print(f"⚠️  Failed to initialize worktree manager: {e}")
                    print("   Falling back to single-worktree mode")
                    # Fall back to GitStacker without worktree manager
                    self.git_stacker = GitStacker(
                        repo_path=detected_repo_path,
                        workspace_config=execution_context.workspace,
                        github_token=os.getenv("GITHUB_TOKEN"),
                    )
                    self.worktree_manager = None

        # Build the LangGraph state machine
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state machine.

        Returns:
            Configured StateGraph
        """
        workflow = StateGraph(OrchestratorState)

        # Add nodes for each stage
        workflow.add_node("initialize", self._initialize_node)
        workflow.add_node("schedule", self._schedule_node)
        workflow.add_node("execute_batch", self._execute_batch_node)
        workflow.add_node("check_completion", self._check_completion_node)
        workflow.add_node("create_prs", self._create_prs_node)
        workflow.add_node("await_approval", self._await_approval_node)
        workflow.add_node("finalize", self._finalize_node)

        # Define the flow
        workflow.set_entry_point("initialize")

        workflow.add_edge("initialize", "schedule")
        workflow.add_edge("schedule", "execute_batch")
        workflow.add_edge("execute_batch", "check_completion")

        # Conditional: if complete, create PRs, else schedule more
        workflow.add_conditional_edges(
            "check_completion",
            lambda state: "create_prs" if self._is_complete(state) else "schedule",
        )

        workflow.add_edge("create_prs", "await_approval")

        # Conditional: if approval required, wait, else finalize
        workflow.add_conditional_edges(
            "await_approval",
            lambda state: "finalize" if not state.get("awaiting_approval", False) else END,
        )

        workflow.add_edge("finalize", END)

        return workflow.compile(checkpointer=MemorySaver())

    async def _initialize_node(self, state: OrchestratorState) -> Dict[str, Any]:
        """Initialize the execution environment.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        print("🚀 Initializing Aether orchestrator...")

        # Initialize workspace
        self.workspace = Workspace(self.context.workspace)
        await self.workspace.start()

        # Initialize Git manager
        self.git_manager = GitManager(self.context.workspace)

        # Initialize semaphore for rate limiting
        self.semaphore = asyncio.Semaphore(self.context.max_parallel)

        print(f"✓ Workspace initialized")
        print(f"✓ Max parallel tasks: {self.context.max_parallel}")

        # Ensure main repo is on base branch before starting
        if self.git_stacker:
            base_branch = self.context.workspace.base_branch
            try:
                repo = self.git_stacker.repo
                current_branch = repo.active_branch.name
                if current_branch != base_branch:
                    print(f"📍 Switching from {current_branch} to {base_branch}")
                    if base_branch in repo.heads:
                        repo.heads[base_branch].checkout()
                    else:
                        # Try to checkout from remote
                        try:
                            origin = repo.remote("origin")
                            origin.fetch()
                            repo.git.checkout(f"origin/{base_branch}", b=base_branch)
                        except Exception:
                            print(f"⚠️  Could not checkout {base_branch}, continuing on {current_branch}")
                    print(f"✓ On base branch: {base_branch}")
            except Exception as e:
                print(f"⚠️  Could not verify base branch: {e}")

        if self.worktree_manager:
            print(f"✓ Parallel execution via worktrees enabled")
            # Cleanup stale worktrees from previous runs
            try:
                removed = await self.worktree_manager.cleanup_stale_worktrees(max_age_hours=24)
                if removed > 0:
                    print(f"✓ Cleaned up {removed} stale worktrees from previous runs")
            except Exception as e:
                print(f"⚠️  Stale worktree cleanup failed: {e}")

        return {
            **state,
            "current_batch": [],
            "completed_tasks": [],
            "failed_tasks": [],
            "messages": [],
            "task_outputs": {},
            "task_worktrees": {},
            "awaiting_approval": False,
        }

    async def _schedule_node(self, state: OrchestratorState) -> Dict[str, Any]:
        """Schedule the next batch of tasks to execute.

        Args:
            state: Current state

        Returns:
            Updated state with current_batch set
        """
        print("\n📋 Scheduling next batch of tasks...")

        # Get tasks that are ready to execute
        ready_tasks = self.task_graph.get_ready_tasks()

        # Limit to max_parallel
        batch = ready_tasks[: self.context.max_parallel]
        batch_ids = [task.id for task in batch]

        if not batch:
            print("✓ No more tasks ready to execute")
            return {**state, "current_batch": []}

        print(f"✓ Scheduled {len(batch)} tasks:")
        for task in batch:
            print(f"  - [{task.role.value}] {task.title}")

        # Mark tasks as in progress
        for task in batch:
            task.status = TaskStatus.IN_PROGRESS
            task.started_at = datetime.now()

        return {**state, "current_batch": batch_ids}

    async def _execute_batch_node(self, state: OrchestratorState) -> Dict[str, Any]:
        """Execute the current batch of tasks in parallel.

        Args:
            state: Current state

        Returns:
            Updated state with execution results
        """
        batch_ids = state.get("current_batch", [])
        if not batch_ids:
            return state

        print(f"\n⚡ Executing {len(batch_ids)} tasks in parallel...")

        if self.context.dry_run:
            print("🔍 DRY RUN MODE - Simulating execution...")
            # Simulate execution
            for task_id in batch_ids:
                task = self.task_graph.get_task(task_id)
                if task:
                    task.status = TaskStatus.COMPLETED
                    task.completed_at = datetime.now()
                    task.result = {"success": True, "output": "Simulated execution"}
                    state["completed_tasks"].append(task_id)
            return state

        # Execute tasks in parallel
        tasks_to_execute = [self.task_graph.get_task(tid) for tid in batch_ids]
        tasks_to_execute = [t for t in tasks_to_execute if t is not None]

        results = await asyncio.gather(
            *[self._execute_single_task(task, state) for task in tasks_to_execute],
            return_exceptions=True,
        )

        # Process results
        completed = state.get("completed_tasks", [])
        failed = state.get("failed_tasks", [])
        task_outputs = state.get("task_outputs", {})

        for task, result in zip(tasks_to_execute, results):
            if isinstance(result, Exception):
                print(f"✗ Task {task.id} failed: {result}")
                task.status = TaskStatus.FAILED
                task.error = str(result)
                failed.append(task.id)
            elif isinstance(result, AgentOutputContract):
                # Store output for dependent tasks
                task_outputs[task.id] = result

                # Handle AgentOutputContract
                if result.success:
                    print(f"✓ Task {task.id} completed")
                    task.status = TaskStatus.COMPLETED
                    task.result = result.dict()  # Convert to dict for storage
                    completed.append(task.id)

                    # Save to database for UI
                    if self.thread_id:
                        await self.persistence.save_task_output(self.thread_id, task.id, result)
                else:
                    print(f"✗ Task {task.id} failed: {result.error}")
                    task.status = TaskStatus.FAILED
                    task.error = result.error or "Unknown error"
                    failed.append(task.id)

                    # Save failed task to database for UI
                    if self.thread_id:
                        await self.persistence.save_task_output(self.thread_id, task.id, result)
            elif isinstance(result, dict):
                # Handle dict result (fallback)
                if result.get("success"):
                    print(f"✓ Task {task.id} completed")
                    task.status = TaskStatus.COMPLETED
                    task.result = result
                    completed.append(task.id)
                else:
                    print(f"✗ Task {task.id} failed: {result.get('error')}")
                    task.status = TaskStatus.FAILED
                    task.error = result.get("error", "Unknown error")
                    failed.append(task.id)

            task.completed_at = datetime.now()

        return {
            **state,
            "completed_tasks": completed,
            "failed_tasks": failed,
            "task_outputs": task_outputs,
            "current_batch": [],
        }

    async def _execute_single_task(self, task: TaskNode, state: OrchestratorState) -> Dict[str, Any]:
        """Execute a single task with an agent.

        Uses git worktrees for parallel execution when WorktreeManager is available.
        Each task gets its own isolated worktree directory.

        Args:
            task: The task to execute
            state: Current orchestrator state

        Returns:
            Execution result
        """
        if not self.workspace or not self.semaphore:
            raise RuntimeError("Workspace not initialized")

        async with self.semaphore:
            print(f"  → Executing: {task.title}")

            worktree_path = None  # Track worktree for cleanup

            try:
                # Build context bundle with outputs from completed dependency tasks
                task_outputs = state.get("task_outputs", {})
                completed_deps = {
                    dep_id: task_outputs[dep_id]
                    for dep_id in task.dependencies
                    if dep_id in task_outputs
                }

                # Debug logging
                print(f"  📊 Task dependencies: {task.dependencies}")
                print(f"  📊 Available task outputs: {list(task_outputs.keys())}")
                print(f"  📊 Matched dependencies: {list(completed_deps.keys())}")

                # Determine working directory (worktree or main repo)
                working_directory = None
                if self.git_stacker:
                    if self.worktree_manager:
                        # Create isolated worktree for parallel execution
                        parent_task_id = task.dependencies[0] if task.dependencies else None
                        try:
                            branch_name, worktree_path = await self.git_stacker.prepare_task_branch_with_worktree(
                                task_id=task.id,
                                parent_task_id=parent_task_id,
                                branch_name=task.branch_name,
                            )
                            task.branch_name = branch_name
                            working_directory = str(worktree_path)
                            print(f"  📁 Using worktree: {worktree_path}")
                        except Exception as e:
                            print(f"  ⚠️  Worktree creation failed: {e}")
                            print(f"  ⚠️  Falling back to main repo")
                            working_directory = str(self.git_stacker.repo_path)
                    else:
                        # No worktree manager - use main repo (legacy mode)
                        working_directory = str(self.git_stacker.repo_path)

                context = OrchestrationLoop.build_context_bundle(
                    task=task,
                    task_graph=state["task_graph"],
                    workspace_config=None,
                    completed_tasks=completed_deps,
                    repo_path=working_directory,  # Use worktree path if available
                    is_worktree=worktree_path is not None,
                    context_bus=self.context_bus,  # Inject generated code from dependencies
                )

                # Create specialized agent
                agent = AgentFactory.create_agent_for_task(
                    task=task,
                    workspace=self.workspace,
                    context_bundle=context,
                )

                # Create input contract
                input_contract = AgentInputContract(
                    task=task,
                    context_bundle=context,
                    shared_memory={},
                )

                # Execute the task
                result = await agent.execute(input_contract)

                # If successful, commit and push changes to Git
                if result.success and not self.context.dry_run:
                    if worktree_path:
                        # Commit in worktree (also captures files to ContextBus)
                        await self._commit_and_push_in_worktree(task, worktree_path, result.files_modified, result)
                    else:
                        # Legacy: commit in main repo
                        await self._commit_and_push_changes(task, result.files_modified)

                return result

            except Exception as e:
                return {"success": False, "error": str(e)}

            finally:
                # Cleanup worktree after task completion (success or failure)
                if worktree_path and self.git_stacker:
                    try:
                        await self.git_stacker.cleanup_worktree(task.id, force=True)
                    except Exception as cleanup_error:
                        print(f"  ⚠️  Worktree cleanup failed: {cleanup_error}")

    async def _commit_and_push_changes(self, task: TaskNode, modified_files: List[str]) -> None:
        """Commit and push changes for a completed task using GitStacker.

        Args:
            task: The completed task
            modified_files: List of files that were modified by the task

        Raises:
            RuntimeError: If GitStacker is not initialized
            WorkspaceBoundaryViolation: If operations escape workspace
        """
        if not self.git_stacker:
            print("  ⚠️  GitStacker not initialized - skipping commit")
            return

        try:
            print(f"  📦 Committing changes for: {task.title}")

            # Determine parent task ID for stacking
            parent_task_id = task.dependencies[0] if task.dependencies else None

            # Prepare branch using GitStacker (with workspace validation)
            branch_name = self.git_stacker.prepare_task_branch(
                task_id=task.id,
                parent_task_id=parent_task_id,
                branch_name=task.branch_name,
            )

            # Update task with branch name
            task.branch_name = branch_name

            # Only commit if there are files to commit
            if not modified_files:
                print("  ⚠️  No modified files - skipping commit")
                return

            # Commit and push using GitStacker (with file validation)
            commit_message = f"""[Aether] {task.role.value}: {task.title}

Task ID: {task.id}
Role: {task.role.value}

Modified {len(modified_files)} file(s)
"""

            commit_sha = self.git_stacker.commit_and_push(
                task_id=task.id,
                modified_files=modified_files,
                message=commit_message,
                author_name="Aether Agent",
                author_email="agent@aether.ai",
            )

            # Determine parent branch for PR creation
            parent_branch = self.context.workspace.base_branch
            if parent_task_id and parent_task_id in self.git_stacker.branch_stack:
                parent_branch = self.git_stacker.branch_stack[parent_task_id].branch_name

            # Save branch info to database for UI
            if self.thread_id:
                await self.persistence.save_git_branch(
                    thread_id=self.thread_id,
                    task_id=task.id,
                    branch_name=branch_name,
                    parent_branch=parent_branch,
                    commit_sha=commit_sha,
                )

            print(f"  ✅ Changes committed and pushed to: {branch_name}")

        except WorkspaceBoundaryViolation as e:
            print(f"  🚨 SECURITY: Workspace boundary violation blocked!")
            print(f"     {e}")
            raise
        except Exception as e:
            print(f"  ⚠️  Failed to commit/push: {e}")
            # Don't fail the task if git operations fail
            import traceback
            print(f"     {traceback.format_exc()}")

    async def _commit_and_push_in_worktree(
        self,
        task: TaskNode,
        worktree_path,
        modified_files: List[str],
        result: AgentOutputContract,
    ) -> None:
        """Commit and push changes from a worktree.

        This method is used for parallel execution where each task
        has its own isolated worktree. Also captures file contents to
        the Context Bus for sharing with dependent tasks.

        Args:
            task: The completed task
            worktree_path: Path to the task's worktree
            modified_files: List of files that were modified
            result: The agent's output contract (for shared_state)

        Raises:
            RuntimeError: If GitStacker is not initialized
        """
        if not self.git_stacker:
            print("  ⚠️  GitStacker not initialized - skipping commit")
            return

        try:
            print(f"  📦 Committing changes in worktree for: {task.title}")

            # Only commit if there are files to commit
            if not modified_files:
                print("  ⚠️  No modified files - skipping commit")
                return

            # Capture file contents to Context Bus BEFORE committing
            # This allows dependent tasks to see the actual generated code
            from pathlib import Path
            if self.context_bus and modified_files:
                await self.context_bus.capture_task_output(
                    task_id=task.id,
                    worktree_path=Path(worktree_path),
                    modified_files=modified_files,
                    success=result.success,
                    shared_state=result.shared_state,
                )

            # Commit message
            commit_message = f"""[Aether] {task.role.value}: {task.title}

Task ID: {task.id}
Role: {task.role.value}

Modified {len(modified_files)} file(s)
"""

            # Use worktree-aware commit method
            commit_sha = self.git_stacker.commit_and_push_in_worktree(
                task_id=task.id,
                worktree_path=Path(worktree_path),
                modified_files=modified_files,
                message=commit_message,
                author_name="Aether Agent",
                author_email="agent@aether.ai",
            )

            # Determine parent branch for PR creation
            parent_task_id = task.dependencies[0] if task.dependencies else None
            parent_branch = self.context.workspace.base_branch
            if parent_task_id and parent_task_id in self.git_stacker.branch_stack:
                parent_branch = self.git_stacker.branch_stack[parent_task_id].branch_name

            # Save branch info to database for UI
            if self.thread_id:
                await self.persistence.save_git_branch(
                    thread_id=self.thread_id,
                    task_id=task.id,
                    branch_name=task.branch_name,
                    parent_branch=parent_branch,
                    commit_sha=commit_sha,
                )

            print(f"  ✅ Changes committed and pushed from worktree to: {task.branch_name}")

        except WorkspaceBoundaryViolation as e:
            print(f"  🚨 SECURITY: Workspace boundary violation blocked!")
            print(f"     {e}")
            raise
        except Exception as e:
            print(f"  ⚠️  Failed to commit/push in worktree: {e}")
            import traceback
            print(f"     {traceback.format_exc()}")

    async def _check_completion_node(self, state: OrchestratorState) -> Dict[str, Any]:
        """Check if all tasks are complete.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        is_complete = self.task_graph.is_complete()
        has_failures = self.task_graph.has_failures()

        if is_complete:
            if has_failures:
                print("\n⚠ Execution complete with failures")
            else:
                print("\n✓ All tasks completed successfully!")

        return state

    def _is_complete(self, state: OrchestratorState) -> bool:
        """Check if execution is complete.

        Args:
            state: Current state

        Returns:
            True if complete
        """
        # Check if all tasks are complete
        if self.task_graph.is_complete():
            return True

        # Check for deadlock: no ready tasks and no tasks in progress
        ready_tasks = self.task_graph.get_ready_tasks()
        current_batch = state.get("current_batch", [])

        # If no ready tasks and no current batch, we're stuck (likely due to failures)
        if not ready_tasks and not current_batch:
            print("⚠️  Deadlock detected: No ready tasks and no tasks in progress")
            return True

        return False

    async def _create_prs_node(self, state: OrchestratorState) -> Dict[str, Any]:
        """Create stacked PRs for completed tasks.

        Uses git_stacker which has branch tracking from worktree operations.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        print("\n📝 Creating stacked PRs...")

        completed_tasks = state.get("completed_tasks", [])
        task_outputs = state.get("task_outputs", {})

        if self.context.dry_run:
            print("🔍 DRY RUN MODE - Would create PRs for:")
            for task_id in completed_tasks:
                task = self.task_graph.get_task(task_id)
                if task:
                    print(f"  - PR: {task.title} ({task.branch_name})")
            return state

        # Use git_stacker if available (has branch tracking from worktree operations)
        if self.git_stacker:
            for task_id in completed_tasks:
                task = self.task_graph.get_task(task_id)
                if not task:
                    continue

                # Get output contract for this task
                output = task_outputs.get(task_id)
                if not output:
                    print(f"⚠ No output found for task {task_id}, skipping PR")
                    continue

                try:
                    pr_item = self.git_stacker.create_stacked_pr(
                        task=task,
                        output=output,
                        draft=True,
                    )

                    # Save PR info to database for UI
                    if self.thread_id and pr_item:
                        await self.persistence.update_git_branch(
                            thread_id=self.thread_id,
                            task_id=task.id,
                            pr_number=pr_item.pr_number,
                            pr_url=pr_item.pr_url,
                            status="pr_created",
                        )

                except Exception as e:
                    print(f"⚠ Failed to create PR for {task_id}: {e}")

            # Update PR relationships using git_stacker
            self.git_stacker.update_pr_stack_info(self.task_graph)

            # Print stack visualization
            print(self.git_stacker.visualize_stack())

        # Fallback to git_manager if git_stacker not available
        elif self.git_manager:
            for task_id in completed_tasks:
                task = self.task_graph.get_task(task_id)
                if not task:
                    continue

                try:
                    pr_title = f"[{self.task_graph.ticket_id}] {task.title}"
                    pr_body = f"{task.description}\n\n**Role:** {task.role.value}\n**Task ID:** {task.id}"

                    pr_item = self.git_manager.create_stacked_pr(
                        task=task,
                        title=pr_title,
                        body=pr_body,
                        draft=True,
                    )

                    # Save PR info to database for UI
                    if self.thread_id and pr_item:
                        await self.persistence.update_git_branch(
                            thread_id=self.thread_id,
                            task_id=task.id,
                            pr_number=pr_item.pr_number,
                            pr_url=pr_item.pr_url,
                            status="pr_created",
                        )

                except Exception as e:
                    print(f"⚠ Failed to create PR for {task_id}: {e}")

            # Update PR relationships
            self.git_manager.update_pr_stack_relationships(self.task_graph)

            # Print stack visualization
            print(self.git_manager.visualize_stack(self.task_graph))
        else:
            print("⚠ No git manager available, skipping PR creation")

        return state

    async def _await_approval_node(self, state: OrchestratorState) -> Dict[str, Any]:
        """Wait for human approval.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        if not self.context.human_approval_required:
            return {**state, "awaiting_approval": False}

        print("\n⏸  Awaiting human approval...")
        print("Review the PRs and approve when ready.")

        return {**state, "awaiting_approval": True}

    async def _finalize_node(self, state: OrchestratorState) -> Dict[str, Any]:
        """Finalize execution and cleanup.

        Args:
            state: Current state

        Returns:
            Updated state
        """
        print("\n🎉 Execution finalized!")

        # Update thread status in database
        if self.thread_id:
            failed_tasks = state.get("failed_tasks", [])
            final_status = "failed" if failed_tasks else "completed"
            await self.persistence.update_thread_status(self.thread_id, final_status)
            print(f"✓ Thread status updated to: {final_status}")

        # Cleanup all worktrees
        if self.worktree_manager:
            print("\n🧹 Cleaning up worktrees...")
            try:
                removed = await self.worktree_manager.cleanup_all()
                print(f"✓ Cleaned up {removed} worktrees")
            except Exception as e:
                print(f"⚠️  Worktree cleanup error: {e}")

        # Cleanup workspace
        if self.workspace:
            await self.workspace.stop()

        # Print summary
        completed = len(state.get("completed_tasks", []))
        failed = len(state.get("failed_tasks", []))
        total = len(self.task_graph.nodes)

        print(f"\n📊 Summary:")
        print(f"  Total tasks: {total}")
        print(f"  Completed: {completed}")
        print(f"  Failed: {failed}")

        return state

    async def run(self) -> OrchestratorState:
        """Run the orchestrator.

        Returns:
            Final state
        """
        initial_state: OrchestratorState = {
            "task_graph": self.task_graph,
            "execution_context": self.context,
            "current_batch": [],
            "completed_tasks": [],
            "failed_tasks": [],
            "messages": [],
            "task_outputs": {},
            "task_worktrees": {},
            "error": None,
            "awaiting_approval": False,
        }

        # Run the graph
        config = {"configurable": {"thread_id": "1"}}
        result = await self.graph.ainvoke(initial_state, config)

        return result
