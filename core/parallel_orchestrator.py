"""Parallel orchestrator using LangGraph StateGraph with fan-out/fan-in pattern.

This module implements sophisticated parallel task execution:
- Dynamic worker spawning for independent tasks (fan-out)
- Global aggregator to collect results (fan-in)
- Concurrency limiting with semaphore (max 3 parallel agents)
- State persistence with checkpointing
"""

import asyncio
from typing import Any, Dict, List, Optional, Set, TypedDict, Annotated
from datetime import datetime
from operator import add

from langgraph.graph import StateGraph, END, Send
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from aether.core.models import TaskGraph, TaskNode, TaskStatus, WorkspaceConfig
from aether.workers.agent_factory import (
    AgentFactory,
    AgentInputContract,
    AgentOutputContract,
    ContextBundle,
    OrchestrationLoop,
)
from aether.workers.persistent_sandbox import PersistentSandbox
from aether.workers.reviewer_agent import ReviewerAgent
from aether.core.reviewer import SelfHealingReviewer
from aether.database.sqlite_store import AetherStatePersistence


# ============================================================================
# STATE DEFINITION
# ============================================================================

class ParallelOrchestratorState(TypedDict):
    """State for the parallel orchestrator graph."""

    # Core execution state
    thread_id: str
    task_graph: TaskGraph
    workspace_config: WorkspaceConfig

    # Task tracking
    pending_tasks: List[str]  # Task IDs not yet started
    running_tasks: List[str]  # Task IDs currently executing
    completed_tasks: Dict[str, AgentOutputContract]  # Completed task outputs
    failed_tasks: List[str]  # Failed task IDs
    retrying_tasks: List[str]  # Tasks currently in self-healing retry

    # Shared memory across agents
    shared_memory: Dict[str, Any]

    # Control flags
    max_parallel: int
    current_parallel: int
    awaiting_approval: bool
    should_stop: bool
    max_retry_count: int  # Maximum retries for self-healing

    # Results collection (for fan-in)
    batch_results: Annotated[List[Dict[str, Any]], add]  # Accumulate results


# ============================================================================
# PARALLEL ORCHESTRATOR
# ============================================================================

class ParallelOrchestrator:
    """Orchestrates parallel task execution using LangGraph StateGraph.

    Implements fan-out/fan-in pattern:
    - Fan-out: Spawn multiple workers for independent tasks using Send()
    - Fan-in: Aggregate results in a global collector node
    - Semaphore: Limit to 3 concurrent agents to avoid rate limits
    """

    def __init__(
        self,
        task_graph: TaskGraph,
        workspace_config: WorkspaceConfig,
        thread_id: str,
        max_parallel: int = 3,
        max_retry_count: int = 2,
        db_path: str = ".aether/state.db",
    ):
        """Initialize the parallel orchestrator.

        Args:
            task_graph: Task graph to execute
            workspace_config: Workspace configuration
            thread_id: Unique thread identifier
            max_parallel: Maximum parallel agents (default: 3)
            max_retry_count: Maximum retries for self-healing (default: 2)
            db_path: Path to SQLite database
        """
        self.task_graph = task_graph
        self.workspace_config = workspace_config
        self.thread_id = thread_id
        self.max_parallel = max_parallel
        self.max_retry_count = max_retry_count

        # Initialize persistence
        self.persistence = AetherStatePersistence(db_path)
        self.checkpointer = self.persistence.checkpointer

        # Shared sandbox for all agents
        self.sandbox: Optional[PersistentSandbox] = None

        # Self-healing reviewer
        self.self_healing_reviewer = SelfHealingReviewer(max_retry_count=max_retry_count)

        # Concurrency control
        self.semaphore = asyncio.Semaphore(max_parallel)

        # Build the state graph
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph StateGraph for parallel execution.

        Graph structure:
            initialize
                ↓
            schedule_tasks (determines ready tasks)
                ↓
            [Fan-out: Send() to spawn workers]
                ↓
            execute_worker (parallel execution)
                ↓
            [Fan-in: aggregate_results]
                ↓
            check_completion
                ↓
            create_prs OR schedule_tasks (loop)
                ↓
            await_approval
                ↓
            finalize
        """
        workflow = StateGraph(ParallelOrchestratorState)

        # Add nodes
        workflow.add_node("initialize", self._initialize_node)
        workflow.add_node("schedule_tasks", self._schedule_tasks_node)
        workflow.add_node("execute_worker", self._execute_worker_node)
        workflow.add_node("aggregate_results", self._aggregate_results_node)
        workflow.add_node("refine_tasks", self._refine_tasks_node)  # NEW: Self-healing
        workflow.add_node("review_quality", self._review_quality_node)
        workflow.add_node("check_completion", self._check_completion_node)
        workflow.add_node("create_prs", self._create_prs_node)
        workflow.add_node("await_approval", self._await_approval_node)
        workflow.add_node("finalize", self._finalize_node)

        # Define flow
        workflow.set_entry_point("initialize")

        workflow.add_edge("initialize", "schedule_tasks")

        # Fan-out: schedule_tasks dynamically spawns workers
        workflow.add_conditional_edges(
            "schedule_tasks",
            self._route_from_scheduler,
            {
                "execute": "execute_worker",
                "aggregate": "aggregate_results",
                "done": "check_completion",
            },
        )

        # Workers flow to aggregator
        workflow.add_edge("execute_worker", "aggregate_results")

        # Aggregator routes based on failures
        workflow.add_conditional_edges(
            "aggregate_results",
            self._route_from_aggregator,
            {
                "refine": "refine_tasks",  # Has failures, try self-healing
                "review": "review_quality",  # No failures, proceed to review
            },
        )

        # Self-healing refine node loops back to schedule
        workflow.add_edge("refine_tasks", "schedule_tasks")

        # Quality review decides: continue or check completion
        workflow.add_conditional_edges(
            "review_quality",
            self._route_from_review,
            {
                "schedule": "schedule_tasks",
                "check": "check_completion",
            },
        )

        # Check completion routes to PR creation or done
        workflow.add_conditional_edges(
            "check_completion",
            self._route_from_completion,
            {
                "create_prs": "create_prs",
                "schedule": "schedule_tasks",
                "done": "finalize",
            },
        )

        workflow.add_edge("create_prs", "await_approval")

        workflow.add_conditional_edges(
            "await_approval",
            lambda state: "finalize" if not state.get("awaiting_approval") else "finalize",
        )

        workflow.add_edge("finalize", END)

        return workflow.compile(checkpointer=self.checkpointer)

    # ========================================================================
    # NODES
    # ========================================================================

    async def _initialize_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Initialize the execution environment."""
        print(f"\n🚀 Initializing Parallel Orchestrator (Thread: {state['thread_id']})")

        # Start persistent sandbox
        self.sandbox = PersistentSandbox(
            thread_id=state["thread_id"],
            workspace_config=state["workspace_config"],
        )
        await self.sandbox.start()

        # Update thread status
        await self.persistence.update_thread_status(state["thread_id"], "running")

        # Initialize pending tasks
        pending_tasks = [node.id for node in state["task_graph"].nodes]

        print(f"✓ Initialized with {len(pending_tasks)} tasks")
        print(f"✓ Max parallel: {state['max_parallel']}")

        return {
            **state,
            "pending_tasks": pending_tasks,
            "running_tasks": [],
            "completed_tasks": {},
            "failed_tasks": [],
            "retrying_tasks": [],
            "shared_memory": {},
            "batch_results": [],
            "current_parallel": 0,
            "awaiting_approval": False,
            "should_stop": False,
            "max_retry_count": self.max_retry_count,
        }

    async def _schedule_tasks_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Schedule next batch of tasks to execute."""
        print("\n📋 Scheduling tasks...")

        task_graph = state["task_graph"]
        completed_task_ids = set(state["completed_tasks"].keys())

        # Find ready tasks (dependencies satisfied, not running/completed)
        ready_tasks = []
        for node in task_graph.nodes:
            if node.status != TaskStatus.PENDING:
                continue

            # Check if dependencies are satisfied
            if all(dep_id in completed_task_ids for dep_id in node.dependencies):
                ready_tasks.append(node)

        # Limit by available slots
        available_slots = state["max_parallel"] - state["current_parallel"]
        scheduled_tasks = ready_tasks[:available_slots]

        if scheduled_tasks:
            print(f"✓ Scheduled {len(scheduled_tasks)} tasks:")
            for task in scheduled_tasks:
                print(f"  - [{task.role.value}] {task.title}")
                task.status = TaskStatus.IN_PROGRESS
                task.started_at = datetime.now()

        return {
            **state,
            "running_tasks": [t.id for t in scheduled_tasks],
            "current_parallel": state["current_parallel"] + len(scheduled_tasks),
        }

    async def _execute_worker_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Execute a single worker task."""
        # This node is spawned multiple times via Send() for parallel execution
        task_id = state.get("_current_task_id")

        if not task_id:
            print("⚠ No task ID in worker node")
            return state

        task = state["task_graph"].get_task(task_id)
        if not task:
            print(f"⚠ Task {task_id} not found")
            return state

        print(f"\n⚡ Executing: {task.title} (ID: {task_id})")

        # Use semaphore to limit concurrency
        async with self.semaphore:
            result = await self._execute_single_task(state, task)

        # Store result in batch_results for aggregator
        return {
            **state,
            "batch_results": state.get("batch_results", []) + [result],
        }

    async def _aggregate_results_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Aggregate results from parallel workers (fan-in)."""
        print("\n🔄 Aggregating results from workers...")

        batch_results = state.get("batch_results", [])

        if not batch_results:
            print("✓ No results to aggregate")
            return state

        completed_tasks = dict(state.get("completed_tasks", {}))
        failed_tasks = list(state.get("failed_tasks", []))
        current_parallel = state.get("current_parallel", 0)

        # Process each result
        for result in batch_results:
            task_id = result["task_id"]
            output = result["output"]
            success = result["success"]

            if success:
                completed_tasks[task_id] = output
                print(f"✓ Task {task_id} completed")

                # Save to persistence
                await self.persistence.save_task_output(
                    state["thread_id"],
                    task_id,
                    output,
                )

                # Update shared memory
                if output.shared_state:
                    for key, value in output.shared_state.items():
                        await self.persistence.save_shared_memory(
                            state["thread_id"],
                            key,
                            value,
                        )
            else:
                failed_tasks.append(task_id)
                print(f"✗ Task {task_id} failed: {output.error}")

            current_parallel -= 1

        # Clear batch results
        return {
            **state,
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "current_parallel": max(0, current_parallel),
            "batch_results": [],  # Clear for next batch
            "running_tasks": [],
        }

    async def _review_quality_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Review quality of completed tasks using ReviewerAgent."""
        print("\n🔍 Running quality review...")

        batch_results = state.get("batch_results", [])
        if not batch_results:
            print("✓ No new tasks to review")
            return state

        # Get recently completed tasks from batch
        recent_task_ids = [r["task_id"] for r in batch_results if r["success"]]

        if not recent_task_ids:
            print("✓ No successful tasks to review")
            return state

        completed_tasks = dict(state.get("completed_tasks", {}))
        task_graph = state["task_graph"]

        # Review each completed task
        for task_id in recent_task_ids:
            task = task_graph.get_task(task_id)
            if not task:
                continue

            output = completed_tasks.get(task_id)
            if not output:
                continue

            print(f"  Reviewing task: {task.title}")

            try:
                # Create reviewer agent
                reviewer = ReviewerAgent(workspace=self.sandbox)

                # Build review context
                context = ContextBundle(
                    task_id=task_id,
                    editable_files=set(output.files_modified) if output.files_modified else set(),
                    restricted_paths=set(),
                    code_snippets={},
                    dependency_results={},
                )

                # Execute review
                review_input = AgentInputContract(
                    task=task,
                    context_bundle=context,
                    shared_memory=state.get("shared_memory", {}),
                )

                review_output = await reviewer.execute(review_input)

                # Save review output to persistence
                await self.persistence.save_task_output(
                    state["thread_id"],
                    f"{task_id}_review",
                    review_output,
                )

                # Check if refinement needed
                if review_output.artifacts and "refinement_task" in review_output.artifacts:
                    refinement = review_output.artifacts["refinement_task"]
                    print(f"  ⚠ Quality issues found - refinement task created: {refinement.get('task_id')}")

                    # TODO: Inject refinement task into graph (advanced feature)
                    # For now, just log it
                    await self.persistence.save_shared_memory(
                        state["thread_id"],
                        f"refinement_{task_id}",
                        refinement,
                    )
                else:
                    print(f"  ✓ Quality checks passed")

            except Exception as e:
                print(f"  ⚠ Review failed: {e}")

        return state

    async def _refine_tasks_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Self-healing node: analyze failures and generate fix tasks.

        This node is triggered when aggregate_results detects failures.
        It uses the SelfHealingReviewer to:
        1. Analyze each failed task
        2. Extract error context
        3. Generate remediation plans
        4. Create FixTask nodes
        5. Add them back to the task graph for retry
        """
        print("\n🔧 Self-Healing: Analyzing failures and generating fixes...")

        batch_results = state.get("batch_results", [])
        failed_results = [r for r in batch_results if not r["success"]]

        if not failed_results:
            print("✓ No failures to refine")
            return state

        task_graph = state["task_graph"]
        refined_count = 0
        gave_up_count = 0

        for result in failed_results:
            task_id = result["task_id"]
            output = result["output"]

            task = task_graph.get_task(task_id)
            if not task:
                continue

            # Check if we can retry
            if not self.self_healing_reviewer.can_retry(task_id):
                print(f"  ✗ Task {task_id}: Max retries exceeded, giving up")
                gave_up_count += 1
                continue

            # Analyze the failure
            error_context = self.self_healing_reviewer.analyze_failure(task, output)
            if not error_context:
                print(f"  ⚠ Task {task_id}: Cannot analyze error")
                continue

            # Generate remediation plan
            remediation_plan = self.self_healing_reviewer.generate_remediation_plan(
                task, error_context
            )

            # Create fix task
            fix_task = self.self_healing_reviewer.create_fix_task(
                task, error_context, remediation_plan
            )

            print(f"\n  🔧 Task {task_id} failed - creating fix task {fix_task.task_id}")
            print(f"     Error: {error_context.error_type}: {error_context.error_message}")
            print(f"     Strategy: {remediation_plan.strategy}")
            print(f"     Retry: {fix_task.retry_count}/{self.max_retry_count}")
            print(f"     Confidence: {remediation_plan.confidence:.0%}")

            # Add fix task to graph
            task_graph.nodes.append(fix_task.task_node)

            # Mark original task as retrying
            task.status = TaskStatus.IN_PROGRESS  # Will be retried
            task.error = f"Retrying: {error_context.error_message}"

            # Save fix task info to persistence
            await self.persistence.save_shared_memory(
                state["thread_id"],
                f"fix_task_{task_id}_{fix_task.retry_count}",
                {
                    "original_task_id": fix_task.original_task_id,
                    "retry_count": fix_task.retry_count,
                    "error_type": error_context.error_type,
                    "error_message": error_context.error_message,
                    "strategy": remediation_plan.strategy,
                    "confidence": remediation_plan.confidence,
                },
            )

            refined_count += 1

        print(f"\n✓ Self-healing complete:")
        print(f"  - Created {refined_count} fix tasks")
        print(f"  - Gave up on {gave_up_count} tasks (max retries)")

        # Update state
        retrying_tasks = list(state.get("retrying_tasks", []))
        retrying_tasks.extend([r["task_id"] for r in failed_results if self.self_healing_reviewer.can_retry(r["task_id"])])

        return {
            **state,
            "retrying_tasks": retrying_tasks,
            "batch_results": [],  # Clear batch results
        }

    async def _check_completion_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Check if all tasks are complete."""
        task_graph = state["task_graph"]

        total = len(task_graph.nodes)
        completed = len(state["completed_tasks"])
        failed = len(state["failed_tasks"])

        print(f"\n📊 Progress: {completed}/{total} completed, {failed} failed")

        is_complete = task_graph.is_complete()
        has_failures = task_graph.has_failures()

        if is_complete:
            if has_failures:
                print("⚠ Execution complete with failures")
            else:
                print("✓ All tasks completed successfully!")

        return state

    async def _create_prs_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Create stacked PRs for completed tasks."""
        print("\n📝 Creating stacked PRs...")

        if not self.sandbox or not self.sandbox.git_stacker:
            print("⚠ Git stacker not available")
            return state

        # Create PRs for completed tasks
        for task_id, output in state["completed_tasks"].items():
            task = state["task_graph"].get_task(task_id)
            if not task:
                continue

            try:
                pr_item = self.sandbox.git_stacker.create_stacked_pr(
                    task=task,
                    output=output,
                    draft=True,
                )

                if pr_item:
                    # Save PR info to persistence
                    await self.persistence.save_git_branch(
                        state["thread_id"],
                        task.id,
                        pr_item.branch_name,
                        pr_item.parent_branch,
                    )

                    if pr_item.pr_number:
                        await self.persistence.update_git_branch(
                            state["thread_id"],
                            task.id,
                            pr_number=pr_item.pr_number,
                            pr_url=pr_item.pr_url,
                            status="draft",
                        )

            except Exception as e:
                print(f"⚠ Failed to create PR for {task_id}: {e}")

        # Update PR stack relationships
        self.sandbox.git_stacker.update_pr_stack_info(state["task_graph"])

        # Print visualization
        print(self.sandbox.git_stacker.visualize_stack())

        return state

    async def _await_approval_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Wait for human approval."""
        print("\n⏸  Awaiting human approval...")
        print("Review the PRs and approve when ready.")

        return {**state, "awaiting_approval": True}

    async def _finalize_node(self, state: ParallelOrchestratorState) -> Dict[str, Any]:
        """Finalize execution and cleanup."""
        print("\n🎉 Execution finalized!")

        # Update thread status
        has_failures = len(state["failed_tasks"]) > 0
        final_status = "failed" if has_failures else "completed"
        await self.persistence.update_thread_status(state["thread_id"], final_status)

        # Cleanup sandbox
        if self.sandbox:
            await self.sandbox.stop()

        # Print summary
        total = len(state["task_graph"].nodes)
        completed = len(state["completed_tasks"])
        failed = len(state["failed_tasks"])

        print(f"\n📊 Final Summary:")
        print(f"  Total tasks: {total}")
        print(f"  Completed: {completed}")
        print(f"  Failed: {failed}")

        # Get full summary from persistence
        summary = await self.persistence.get_thread_summary(state["thread_id"])
        print(f"  Total time: {summary['total_time_seconds']:.2f}s")
        print(f"  Total cost: ${summary['total_cost']:.4f}")

        return state

    # ========================================================================
    # ROUTING FUNCTIONS
    # ========================================================================

    def _route_from_scheduler(self, state: ParallelOrchestratorState) -> Any:
        """Route from scheduler: spawn workers or aggregate."""
        running_tasks = state.get("running_tasks", [])

        if not running_tasks:
            # No tasks scheduled, move to aggregator
            return "aggregate"

        # Fan-out: Send each task to a worker
        sends = []
        for task_id in running_tasks:
            # Create a new state with current task ID
            worker_state = {**state, "_current_task_id": task_id}
            sends.append(Send("execute_worker", worker_state))

        return sends

    def _route_from_aggregator(self, state: ParallelOrchestratorState) -> str:
        """Route from aggregator: check for failures to refine or proceed to review.

        Returns:
            "refine" if there are failures that can be retried
            "review" if all succeeded or failures are unrecoverable
        """
        batch_results = state.get("batch_results", [])

        # Check for failures that can be retried
        for result in batch_results:
            if not result["success"]:
                task_id = result["task_id"]
                # Check if this task can still be retried
                if self.self_healing_reviewer.can_retry(task_id):
                    return "refine"  # Has retryable failures

        # No retryable failures, proceed to review
        return "review"

    def _route_from_review(self, state: ParallelOrchestratorState) -> str:
        """Route from quality review: continue scheduling or check completion."""
        # Check if there are more tasks to schedule
        pending = [
            node
            for node in state["task_graph"].nodes
            if node.status == TaskStatus.PENDING
        ]

        if pending and not state.get("should_stop"):
            return "schedule"
        else:
            return "check"

    def _route_from_completion(self, state: ParallelOrchestratorState) -> str:
        """Route from completion check."""
        is_complete = state["task_graph"].is_complete()

        if is_complete:
            return "create_prs"
        else:
            # Check if we should continue or stop
            if state.get("should_stop"):
                return "done"
            return "schedule"

    # ========================================================================
    # HELPER METHODS
    # ========================================================================

    async def _execute_single_task(
        self,
        state: ParallelOrchestratorState,
        task: TaskNode,
    ) -> Dict[str, Any]:
        """Execute a single task with an agent.

        Args:
            state: Current orchestrator state
            task: Task to execute

        Returns:
            Dict with task_id, success, and output
        """
        try:
            # Build context bundle
            context = OrchestrationLoop.build_context_bundle(
                task=task,
                task_graph=state["task_graph"],
                workspace_config=state["workspace_config"],
                completed_tasks=state["completed_tasks"],
            )

            # Get code snippets from sandbox
            if self.sandbox:
                relevant_files = list(context.editable_files)[:5]  # Limit to 5 files
                context.code_snippets = await self.sandbox.get_code_snippets(relevant_files)

            # Prepare task branch in sandbox
            if self.sandbox:
                parent_task_id = task.dependencies[0] if task.dependencies else None
                await self.sandbox.prepare_task_branch(
                    task_id=task.id,
                    parent_task_id=parent_task_id,
                    branch_name=task.branch_name,
                )

            # Create agent
            agent = AgentFactory.create_agent_for_task(
                task=task,
                workspace=self.sandbox,
                context_bundle=context,
            )

            # Execute
            input_contract = AgentInputContract(
                task=task,
                context_bundle=context,
                shared_memory=state.get("shared_memory", {}),
            )

            output = await agent.execute(input_contract)

            # If successful, commit and push
            if output.success and self.sandbox:
                try:
                    commit_sha = await self.sandbox.commit_and_push(
                        task_id=task.id,
                        modified_files=output.files_modified,
                    )

                    # Save Git info
                    branch_info = self.sandbox.git_stacker.get_branch_info(task.id)
                    if branch_info:
                        await self.persistence.save_git_branch(
                            state["thread_id"],
                            task.id,
                            branch_info.branch_name,
                            branch_info.parent_branch,
                            commit_sha,
                        )

                except Exception as e:
                    print(f"⚠ Failed to commit/push: {e}")

            # Update task status
            task.status = TaskStatus.COMPLETED if output.success else TaskStatus.FAILED
            task.completed_at = datetime.now()
            task.result = output.dict() if hasattr(output, 'dict') else output
            task.error = output.error

            return {
                "task_id": task.id,
                "success": output.success,
                "output": output,
            }

        except Exception as e:
            print(f"✗ Task {task.id} failed with exception: {e}")
            task.status = TaskStatus.FAILED
            task.error = str(e)

            return {
                "task_id": task.id,
                "success": False,
                "output": AgentOutputContract(
                    success=False,
                    output=f"Execution failed: {e}",
                    error=str(e),
                ),
            }

    async def run(self) -> ParallelOrchestratorState:
        """Run the parallel orchestrator.

        Returns:
            Final state
        """
        initial_state: ParallelOrchestratorState = {
            "thread_id": self.thread_id,
            "task_graph": self.task_graph,
            "workspace_config": self.workspace_config,
            "pending_tasks": [],
            "running_tasks": [],
            "completed_tasks": {},
            "failed_tasks": [],
            "retrying_tasks": [],
            "shared_memory": {},
            "max_parallel": self.max_parallel,
            "max_retry_count": self.max_retry_count,
            "current_parallel": 0,
            "awaiting_approval": False,
            "should_stop": False,
            "batch_results": [],
        }

        config = {"configurable": {"thread_id": self.thread_id}}

        result = await self.graph.ainvoke(initial_state, config)

        return result
