"""Git manager for handling stacked PRs and branch orchestration."""

import os
from typing import List, Optional, Dict, Any
from github import Github, GithubException

from aether.core.models import TaskNode, TaskGraph, PRStackItem, WorkspaceConfig


class GitManager:
    """Manages Git operations and stacked PR creation.

    Implements the "stacked PR" workflow where dependent tasks create
    branches from their dependency's branch rather than main.
    """

    def __init__(self, workspace_config: WorkspaceConfig, github_token: Optional[str] = None):
        """Initialize the Git manager.

        Args:
            workspace_config: Workspace configuration with repo info
            github_token: GitHub personal access token
        """
        self.config = workspace_config
        self.github_token = github_token or os.getenv("GITHUB_TOKEN")

        if not self.github_token:
            raise ValueError("GITHUB_TOKEN must be set")

        self.github = Github(self.github_token)
        self.repo = self.github.get_repo(self.config.repo_name)
        self.pr_stack: List[PRStackItem] = []

    def create_branch_plan(self, task_graph: TaskGraph) -> List[PRStackItem]:
        """Create a branch/PR plan for the task graph.

        Args:
            task_graph: The task graph to create branches for

        Returns:
            List of PR stack items showing the planned branch structure
        """
        stack_items = []

        for node in task_graph.nodes:
            item = PRStackItem(
                task_id=node.id,
                branch_name=node.branch_name or self._generate_branch_name(node),
                parent_branch=node.parent_branch or self.config.base_branch,
            )
            stack_items.append(item)

        return stack_items

    def _generate_branch_name(self, task: TaskNode) -> str:
        """Generate a branch name for a task.

        Args:
            task: The task node

        Returns:
            Generated branch name
        """
        # Simple branch naming: task_id with slashes converted to dashes
        return task.id.replace("_", "-")

    def create_stacked_pr(
        self,
        task: TaskNode,
        title: str,
        body: str,
        draft: bool = True,
    ) -> PRStackItem:
        """Create a stacked PR for a task.

        Args:
            task: The task node
            title: PR title
            body: PR description
            draft: Whether to create as draft PR

        Returns:
            PR stack item with PR details
        """
        try:
            # Determine the base branch (parent branch for stacked PRs)
            base_branch = task.parent_branch or self.config.base_branch

            # Check if there's actually a diff between head and base
            try:
                comparison = self.repo.compare(base_branch, task.branch_name)
                if comparison.total_commits == 0:
                    print(f"⚠ Skipping PR for {task.id}: No commits between {task.branch_name} and {base_branch}")
                    return None
            except Exception as e:
                print(f"⚠ Could not compare branches: {e}")
                # Continue anyway, let GitHub API decide

            # Create the pull request
            pr = self.repo.create_pull(
                title=title,
                body=body,
                head=task.branch_name,
                base=base_branch,
                draft=draft,
            )

            pr_item = PRStackItem(
                task_id=task.id,
                branch_name=task.branch_name,
                parent_branch=base_branch,
                pr_number=pr.number,
                pr_url=pr.html_url,
                status="draft" if draft else "ready",
            )

            self.pr_stack.append(pr_item)
            print(f"✓ Created stacked PR #{pr.number}: {title}")
            print(f"  Branch: {task.branch_name} <- {base_branch}")
            print(f"  URL: {pr.html_url}")

            return pr_item

        except GithubException as e:
            error_msg = e.data.get('message', str(e)) if hasattr(e, 'data') else str(e)
            errors = e.data.get('errors', []) if hasattr(e, 'data') else []
            print(f"✗ Failed to create PR:")
            print(f"  Head: {task.branch_name}")
            print(f"  Base: {base_branch}")
            for err in errors:
                field = err.get('field', 'unknown')
                msg = err.get('message', str(err))
                print(f"  - {field}: {msg}")
            raise RuntimeError(f"Failed to create PR: {error_msg}")

    def update_pr_stack_relationships(self, task_graph: TaskGraph) -> None:
        """Update PR descriptions to show stack relationships.

        Adds information to PR descriptions showing what PRs are stacked
        on top of/below the current PR.

        Args:
            task_graph: The task graph
        """
        # Build dependency map
        dep_map = {node.id: node.dependencies for node in task_graph.nodes}
        dependent_map: Dict[str, List[str]] = {}

        # Build reverse dependency map
        for node in task_graph.nodes:
            for dep_id in node.dependencies:
                if dep_id not in dependent_map:
                    dependent_map[dep_id] = []
                dependent_map[dep_id].append(node.id)

        # Update each PR
        for pr_item in self.pr_stack:
            task = task_graph.get_task(pr_item.task_id)
            if not task or not pr_item.pr_number:
                continue

            try:
                pr = self.repo.get_pull(pr_item.pr_number)
                current_body = pr.body or ""

                # Add stack information
                stack_info = "\n\n---\n## 📚 Stacked PRs\n\n"

                # Show dependencies (PRs this depends on)
                if task.dependencies:
                    stack_info += "**Depends on:**\n"
                    for dep_id in task.dependencies:
                        dep_pr = next((p for p in self.pr_stack if p.task_id == dep_id), None)
                        if dep_pr and dep_pr.pr_number:
                            stack_info += f"- #{dep_pr.pr_number}\n"

                # Show dependents (PRs that depend on this)
                if pr_item.task_id in dependent_map:
                    stack_info += "\n**Required by:**\n"
                    for dep_task_id in dependent_map[pr_item.task_id]:
                        dep_pr = next((p for p in self.pr_stack if p.task_id == dep_task_id), None)
                        if dep_pr and dep_pr.pr_number:
                            stack_info += f"- #{dep_pr.pr_number}\n"

                # Update the PR
                updated_body = current_body + stack_info
                pr.edit(body=updated_body)

                print(f"✓ Updated PR #{pr_item.pr_number} with stack relationships")

            except GithubException as e:
                print(f"⚠ Failed to update PR #{pr_item.pr_number}: {e}")

    def visualize_stack(self, task_graph: TaskGraph) -> str:
        """Create a visual representation of the PR stack.

        Args:
            task_graph: The task graph

        Returns:
            ASCII art visualization of the stack
        """
        lines = ["", "PR Stack Visualization:", "=" * 50, ""]

        # Sort tasks by dependencies (topological sort for display)
        sorted_tasks = self._topological_sort(task_graph)

        for i, task in enumerate(sorted_tasks):
            pr_item = next((p for p in self.pr_stack if p.task_id == task.id), None)

            indent = "  " * len(task.dependencies)
            pr_info = f"PR #{pr_item.pr_number}" if pr_item and pr_item.pr_number else "No PR"

            lines.append(f"{indent}├─ [{task.role.value}] {task.title}")
            lines.append(f"{indent}│  Branch: {task.branch_name} <- {task.parent_branch}")
            lines.append(f"{indent}│  {pr_info}")
            lines.append(f"{indent}│")

        lines.append("")
        return "\n".join(lines)

    def _topological_sort(self, task_graph: TaskGraph) -> List[TaskNode]:
        """Sort tasks in dependency order.

        Args:
            task_graph: The task graph

        Returns:
            Sorted list of tasks
        """
        # Simple topological sort
        result = []
        visited = set()

        def visit(task: TaskNode):
            if task.id in visited:
                return
            visited.add(task.id)

            # Visit dependencies first
            for dep_id in task.dependencies:
                dep_task = task_graph.get_task(dep_id)
                if dep_task:
                    visit(dep_task)

            result.append(task)

        for task in task_graph.nodes:
            visit(task)

        return result

    def get_merge_order(self, task_graph: TaskGraph) -> List[str]:
        """Get the order in which PRs should be merged (dependencies first).

        Args:
            task_graph: The task graph

        Returns:
            List of task IDs in merge order
        """
        sorted_tasks = self._topological_sort(task_graph)
        return [task.id for task in sorted_tasks]

    def merge_pr_stack(self, task_graph: TaskGraph, auto_merge: bool = False) -> Dict[str, Any]:
        """Merge the PR stack in dependency order.

        Args:
            task_graph: The task graph
            auto_merge: If True, automatically merge (dangerous!)

        Returns:
            Dict with merge results
        """
        merge_order = self.get_merge_order(task_graph)
        results = {"merged": [], "failed": [], "skipped": []}

        for task_id in merge_order:
            pr_item = next((p for p in self.pr_stack if p.task_id == task_id), None)
            if not pr_item or not pr_item.pr_number:
                results["skipped"].append(task_id)
                continue

            try:
                pr = self.repo.get_pull(pr_item.pr_number)

                if not auto_merge:
                    print(f"Would merge PR #{pr.number}: {pr.title}")
                    results["skipped"].append(task_id)
                    continue

                # Check if mergeable
                if not pr.mergeable:
                    print(f"⚠ PR #{pr.number} is not mergeable")
                    results["failed"].append(task_id)
                    continue

                # Merge the PR
                pr.merge(merge_method="squash")
                results["merged"].append(task_id)
                print(f"✓ Merged PR #{pr.number}")

            except GithubException as e:
                print(f"✗ Failed to merge PR #{pr_item.pr_number}: {e}")
                results["failed"].append(task_id)

        return results
