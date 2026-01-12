"""Decomposer agent - breaks down tickets into task graphs using LLMs."""

import json
import os
import asyncio
from typing import Optional

from aether.core.claude_code_client import ClaudeCodeClient
from aether.core.models import AgentRole, TaskGraph, TaskNode, TaskEdge


class Decomposer:
    """High-reasoning agent that decomposes tickets into task DAGs."""

    SYSTEM_PROMPT = """You are an expert software architect and project manager. Your role is to analyze software development tickets and decompose them into a directed acyclic graph (DAG) of concrete, actionable tasks.

For each ticket, you must:
1. Identify all the distinct tasks needed to complete the work
2. Assign each task to the most appropriate specialist role (backend, frontend, test, devops, etc.)
3. Determine the dependency relationships between tasks
4. Estimate the complexity of each task (1-10 scale)
5. Create clear, specific task descriptions that an AI agent can execute

Important guidelines:
- Break down large features into small, focused tasks (each task should be completable in one PR)
- Identify parallelizable work - tasks with no dependencies can run simultaneously
- Consider the full SDLC: implementation, testing, documentation, deployment
- For stacked PRs: if Task B depends on Task A, B's branch will be created from A's branch
- Use descriptive task IDs like "task_001_setup_auth", "task_002_create_api"
- Ensure the graph is acyclic (no circular dependencies)

Output format: JSON matching the TaskGraph schema with nodes and edges.
"""

    def __init__(self, api_key: Optional[str] = None, model: str = "claude-code-subprocess"):
        """Initialize the decomposer with Claude Code subprocess."""
        # Uses your existing Claude Code authentication
        self.llm = ClaudeCodeClient()
        self.model = model

    def decompose(self, ticket_id: str, title: str, description: str) -> TaskGraph:
        """Decompose a ticket into a task graph.

        Args:
            ticket_id: The ticket identifier (e.g., "LIN-123")
            title: Ticket title
            description: Full ticket description

        Returns:
            A validated TaskGraph object
        """
        # Create the prompt for Claude
        user_prompt = f"""Analyze this ticket and create a task decomposition:

TICKET ID: {ticket_id}
TITLE: {title}

DESCRIPTION:
{description}

Please create a comprehensive task graph that breaks this ticket down into concrete tasks.
Return ONLY valid JSON matching this schema:

{{
  "ticket_id": "{ticket_id}",
  "title": "{title}",
  "description": "{description}",
  "nodes": [
    {{
      "id": "unique_task_id",
      "title": "Task title",
      "description": "Detailed description of what to implement",
      "role": "backend|frontend|fullstack|test|devops|database|documentation",
      "estimated_complexity": 1-10,
      "dependencies": ["task_id_this_depends_on"]
    }}
  ],
  "edges": [
    {{
      "from_task": "task_id_1",
      "to_task": "task_id_2",
      "edge_type": "dependency"
    }}
  ]
}}

Ensure:
- At least 2-5 tasks for a typical feature
- Clear dependency relationships
- No circular dependencies
- Each task is focused and actionable
"""

        # Call Claude Code subprocess
        full_prompt = f"{self.SYSTEM_PROMPT}\n\n{user_prompt}"

        # Run async execute in sync context
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            response_text = loop.run_until_complete(
                self.llm.execute(full_prompt, timeout=300)
            )
        finally:
            loop.close()

        # Create response object with content attribute
        response = type('Response', (), {'content': response_text})()

        # Parse and validate the response
        try:
            # Extract JSON from response (handle markdown code blocks if present)
            content = response.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            graph_data = json.loads(content.strip())

            # Validate and create TaskGraph
            task_graph = TaskGraph(**graph_data)

            # Auto-populate branch names and parent branches based on dependencies
            self._populate_git_metadata(task_graph)

            return task_graph

        except json.JSONDecodeError as e:
            raise ValueError(f"Failed to parse task graph JSON: {e}\n\nResponse: {response.content}")
        except Exception as e:
            raise ValueError(f"Failed to create task graph: {e}\n\nResponse: {response.content}")

    def _populate_git_metadata(self, task_graph: TaskGraph, base_branch: str = "main") -> None:
        """Populate branch names and parent branches for stacked PRs.

        Args:
            task_graph: The task graph to populate
            base_branch: The base branch name (default: main)
        """
        from datetime import datetime

        # Generate a unique run identifier (timestamp) for this execution
        run_timestamp = datetime.now().strftime("%H%M%S")
        ticket_prefix = task_graph.ticket_id.lower().replace("-", "_")

        # Build dependency map
        dep_map = {node.id: node.dependencies for node in task_graph.nodes}

        # Process tasks in dependency order
        for node in task_graph.nodes:
            # Generate branch name with timestamp to ensure uniqueness
            task_suffix = node.id.replace("task_", "").replace("_", "-")
            node.branch_name = f"{ticket_prefix}-{run_timestamp}/{task_suffix}"

            # Determine parent branch
            if not node.dependencies:
                # No dependencies - branch from base
                node.parent_branch = base_branch
            else:
                # Branch from the last dependency
                # For simplicity, use the first dependency as parent
                # In a more sophisticated version, we'd use topological sorting
                parent_task_id = node.dependencies[0]
                parent_task = task_graph.get_task(parent_task_id)
                if parent_task and parent_task.branch_name:
                    node.parent_branch = parent_task.branch_name
                else:
                    node.parent_branch = base_branch

    def decompose_from_file(self, file_path: str) -> TaskGraph:
        """Decompose a ticket from a file (for testing/demo purposes).

        Args:
            file_path: Path to a text file containing the ticket description

        Returns:
            A validated TaskGraph object
        """
        with open(file_path, "r") as f:
            content = f.read()

        # Simple parsing: first line is title, rest is description
        lines = content.strip().split("\n", 1)
        title = lines[0].replace("# ", "").strip()
        description = lines[1].strip() if len(lines) > 1 else title

        # Generate a ticket ID for demo
        ticket_id = "DEMO-001"

        return self.decompose(ticket_id, title, description)
