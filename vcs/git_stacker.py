"""Git Stacker - Graphite-style stacked branch management using GitPython.

This module implements the Graphite philosophy for stacked PRs:
- Task A (parent) creates branch 'task-a' from main
- Task B (child of A) creates branch 'task-b' from 'task-a'
- Automates commit and push after successful agent execution

Supports git worktrees for parallel task execution.
"""

import os
from typing import List, Optional, Dict, Any, Tuple, TYPE_CHECKING
from pathlib import Path

from git import Repo, Remote, GitCommandError
from git.exc import InvalidGitRepositoryError
from github import Github, GithubException

from aether.core.models import TaskNode, TaskGraph, PRStackItem, WorkspaceConfig
from aether.workers.agent_factory import AgentOutputContract
from aether.vcs.workspace_validator import WorkspaceValidator, WorkspaceBoundaryViolation

if TYPE_CHECKING:
    from aether.vcs.worktree_manager import WorktreeManager, WorktreeInfo


class GitStacker:
    """Manages Git operations for stacked PRs using GitPython.

    Implements Graphite-style stacked branches where dependent tasks
    branch from their parent task's branch.

    Supports git worktrees for parallel task execution when a
    WorktreeManager is provided.
    """

    def __init__(
        self,
        repo_path: str,
        workspace_config: WorkspaceConfig,
        github_token: Optional[str] = None,
        worktree_manager: Optional["WorktreeManager"] = None,
    ):
        """Initialize the Git stacker.

        Args:
            repo_path: Absolute path to the Git repository
            workspace_config: Workspace configuration
            github_token: GitHub personal access token
            worktree_manager: Optional WorktreeManager for parallel execution

        Raises:
            WorkspaceBoundaryViolation: If repo_path is not absolute or invalid
        """
        # Ensure absolute path
        self.repo_path = Path(repo_path).resolve()

        # Validate workspace boundaries BEFORE any git operations
        self.validator = WorkspaceValidator(str(self.repo_path))

        self.config = workspace_config
        self.github_token = github_token or os.getenv("GITHUB_TOKEN")

        # Worktree manager for parallel execution
        self.worktree_manager = worktree_manager

        # Initialize GitPython repo with validated path
        try:
            self.repo = Repo(str(self.repo_path))
        except InvalidGitRepositoryError:
            raise WorkspaceBoundaryViolation(f"Not a valid Git repository: {repo_path}")

        # Ensure origin remote URL matches the configured repo
        if self.config.repo_url:
            try:
                origin = self.repo.remote("origin")
                expected_url = self.config.repo_url
                # Normalize URLs (add .git suffix if missing)
                if not expected_url.endswith(".git"):
                    expected_url = expected_url + ".git"

                current_url = origin.url
                if current_url != expected_url and not current_url.endswith(expected_url.split("/")[-1]):
                    print(f"📍 Updating origin remote: {current_url} -> {expected_url}")
                    origin.set_url(expected_url)
            except Exception as e:
                print(f"⚠ Warning: Could not update origin remote: {e}")

        # Initialize GitHub API client (for PR creation)
        if self.github_token:
            self.github = Github(self.github_token)
            self.github_repo = self.github.get_repo(self.config.repo_name)
        else:
            self.github = None
            self.github_repo = None

        # Track created branches
        self.branch_stack: Dict[str, PRStackItem] = {}

    def prepare_task_branch(
        self,
        task_id: str,
        parent_task_id: Optional[str] = None,
        branch_name: Optional[str] = None,
    ) -> str:
        """Prepare a Git branch for a task following stacking logic.

        Args:
            task_id: Task identifier
            parent_task_id: Parent task ID (if any)
            branch_name: Custom branch name (auto-generated if None)

        Returns:
            Name of the created branch

        Logic:
            - If parent_task_id is None: branch from main
            - If parent_task_id exists: branch from parent task's branch
        """
        # Generate branch name if not provided
        if not branch_name:
            branch_name = self._generate_branch_name(task_id)

        # Determine parent branch
        if parent_task_id is None:
            # No parent - branch from main/base
            parent_branch = self.config.base_branch
        else:
            # Has parent - branch from parent's branch
            if parent_task_id in self.branch_stack:
                # Parent branch from current run
                parent_branch = self.branch_stack[parent_task_id].branch_name
            else:
                # Parent not in branch_stack - search for existing branch
                # Convert task_id to slug for pattern matching
                task_slug = parent_task_id.replace("_", "-")

                # Search for branches containing the task identifier
                # This handles multiple naming patterns:
                # - aether/{task-slug}/{timestamp}
                # - {thread_id}/{number}-{description}
                # - {thread_id}/*{task_id}*
                matching_branches = [
                    h.name for h in self.repo.heads
                    if task_slug in h.name or parent_task_id in h.name
                ]

                if matching_branches:
                    # Use the first matching branch
                    parent_branch = matching_branches[0]
                    print(f"  ℹ️  Found parent branch locally: {parent_branch}")
                else:
                    # Try to find on remote
                    try:
                        origin = self.repo.remote("origin")
                        origin.fetch()

                        # Check remote branches
                        remote_matching = [
                            ref.name.replace("origin/", "")
                            for ref in origin.refs
                            if task_slug in ref.name or parent_task_id in ref.name
                        ]

                        if remote_matching:
                            parent_branch = remote_matching[0]
                            print(f"  ℹ️  Found parent branch on remote: {parent_branch}")
                        else:
                            # Parent branch doesn't exist - fallback to base branch
                            print(f"  ⚠️  Parent task {parent_task_id} branch not found - using {self.config.base_branch}")
                            parent_branch = self.config.base_branch
                    except Exception as e:
                        print(f"  ⚠️  Could not search remote branches: {e}")
                        print(f"  ⚠️  Using {self.config.base_branch} as parent")
                        parent_branch = self.config.base_branch

        print(f"📍 Creating branch '{branch_name}' from '{parent_branch}'")

        # Fetch latest from remote
        try:
            origin = self.repo.remote("origin")
            origin.fetch()
        except Exception as e:
            print(f"⚠ Warning: Could not fetch from origin: {e}")

        # Ensure we're on the parent branch
        try:
            # Check if branch exists locally
            if parent_branch in self.repo.heads:
                self.repo.heads[parent_branch].checkout()
            else:
                # Try to checkout from remote
                try:
                    self.repo.git.checkout(f"origin/{parent_branch}", b=parent_branch)
                except GitCommandError:
                    print(f"⚠ Warning: Parent branch {parent_branch} not found, using current branch")

            # Pull latest changes
            try:
                self.repo.git.pull("origin", parent_branch)
            except GitCommandError:
                print(f"⚠ Warning: Could not pull {parent_branch}")

        except Exception as e:
            print(f"⚠ Warning: Error checking out parent branch: {e}")

        # Create new branch
        try:
            # Delete branch if it exists
            if branch_name in self.repo.heads:
                print(f"⚠ Branch {branch_name} exists, deleting and recreating")
                # Check if we're currently on this branch - if so, checkout parent first
                if self.repo.active_branch.name == branch_name:
                    print(f"  → Currently on {branch_name}, switching to {parent_branch} first")
                    if parent_branch in self.repo.heads:
                        self.repo.heads[parent_branch].checkout()
                    else:
                        # Try to checkout from remote
                        try:
                            self.repo.git.checkout(f"origin/{parent_branch}", b=parent_branch)
                        except GitCommandError:
                            # Fall back to base branch
                            if self.config.base_branch in self.repo.heads:
                                self.repo.heads[self.config.base_branch].checkout()
                            else:
                                print(f"  ⚠️  Cannot find branch to switch to, trying detached HEAD")
                                self.repo.head.reference = self.repo.heads[list(self.repo.heads)[0]]
                self.repo.delete_head(branch_name, force=True)

            new_branch = self.repo.create_head(branch_name)
            new_branch.checkout()

            print(f"✓ Created and checked out branch: {branch_name}")

        except Exception as e:
            raise RuntimeError(f"Failed to create branch {branch_name}: {e}")

        # Track this branch
        self.branch_stack[task_id] = PRStackItem(
            task_id=task_id,
            branch_name=branch_name,
            parent_branch=parent_branch,
        )

        return branch_name

    def commit_and_push(
        self,
        task_id: str,
        modified_files: List[str],
        message: Optional[str] = None,
        author_name: str = "Aether Agent",
        author_email: str = "agent@aether.ai",
    ) -> str:
        """Commit changes and push to remote.

        Args:
            task_id: Task identifier
            modified_files: List of files to commit (REQUIRED - cannot be empty)
            message: Commit message (auto-generated if None)
            author_name: Git author name
            author_email: Git author email

        Returns:
            Commit SHA

        Raises:
            WorkspaceBoundaryViolation: If files are outside workspace or forbidden
            ValueError: If modified_files is empty
        """
        if task_id not in self.branch_stack:
            raise ValueError(f"Task {task_id} branch not prepared")

        # CRITICAL: Validate CWD before any git operations
        self.validator.validate_cwd(str(self.repo_path))

        branch_info = self.branch_stack[task_id]
        branch_name = branch_info.branch_name

        # Ensure we're on the correct branch
        if self.repo.active_branch.name != branch_name:
            self.repo.heads[branch_name].checkout()

        # CRITICAL: Require explicit file list - NO git add -A!
        if not modified_files:
            print("⚠️ No files to commit - modified_files is empty")
            print("⚠️ Skipping commit to avoid empty commits")
            # Still push the branch so it exists on remote for PR creation
            self._push_branch(branch_name)
            return self.repo.head.commit.hexsha

        # Filter and validate files
        safe_files = self.validator.filter_files(modified_files)

        if not safe_files:
            print("⚠️ All files were filtered out - nothing safe to commit")
            # Still push the branch so it exists on remote for PR creation
            self._push_branch(branch_name)
            return self.repo.head.commit.hexsha

        # Generate commit message if not provided
        if not message:
            message = f"""[Aether] Complete task: {task_id}

Modified files:
{chr(10).join(f'- {f}' for f in safe_files)}

Generated by Aether AI Agent
"""

        # Stage ONLY the validated files - NO git add -A
        for file_path in safe_files:
            try:
                # Make path relative to repo root
                rel_path = Path(file_path).relative_to(self.repo_path) if Path(file_path).is_absolute() else file_path
                self.repo.index.add([str(rel_path)])
                print(f"  ✓ Staged: {rel_path}")
            except Exception as e:
                print(f"  ⚠️  Could not stage {file_path}: {e}")

        # Check if there are changes to commit
        if not self.repo.index.diff("HEAD") and not self.repo.untracked_files:
            print("⚠ No changes to commit")
            # Still push the branch so it exists on remote for PR creation
            self._push_branch(branch_name)
            return self.repo.head.commit.hexsha

        # Configure author
        with self.repo.config_writer() as config:
            config.set_value("user", "name", author_name)
            config.set_value("user", "email", author_email)

        # Commit
        try:
            commit = self.repo.index.commit(message)
            commit_sha = commit.hexsha
            print(f"✓ Committed changes: {commit_sha[:8]}")

        except Exception as e:
            raise RuntimeError(f"Failed to commit: {e}")

        # Push to remote using shared method with retry logic
        push_succeeded = self._push_branch(branch_name)

        # Set upstream tracking if push succeeded
        if push_succeeded:
            try:
                origin = self.repo.remote("origin")
                branch = self.repo.heads[branch_name]
                branch.set_tracking_branch(origin.refs[branch_name])
            except Exception as tracking_error:
                print(f"  ⚠️  Upstream tracking setup failed: {tracking_error}")

        return commit_sha

    def _push_branch(self, branch_name: str, max_retries: int = 3) -> bool:
        """Push a branch to remote with retry logic.

        Args:
            branch_name: Name of the branch to push
            max_retries: Maximum number of retry attempts

        Returns:
            True if push succeeded, False otherwise
        """
        import time

        for attempt in range(max_retries):
            try:
                origin = self.repo.remote("origin")
                push_info_list = origin.push(refspec=f"{branch_name}:{branch_name}", force=False)

                # Check for push errors in the result
                all_ok = True
                for push_info in push_info_list:
                    if push_info.flags & push_info.ERROR:
                        print(f"  ⚠️  Push error: {push_info.summary}")
                        all_ok = False
                    elif push_info.flags & push_info.REJECTED:
                        print(f"  ⚠️  Push rejected: {push_info.summary}")
                        all_ok = False
                    elif push_info.flags & push_info.REMOTE_FAILURE:
                        print(f"  ⚠️  Remote failure: {push_info.summary}")
                        all_ok = False

                if all_ok:
                    print(f"✓ Pushed branch to origin/{branch_name}")
                    return True
                else:
                    if attempt < max_retries - 1:
                        wait_time = 2 ** attempt  # Exponential backoff
                        print(f"  ⚠️  Push had errors, retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                        time.sleep(wait_time)
                    else:
                        print(f"  ⚠️  Push failed after {max_retries} attempts")
                        return False

            except GitCommandError as e:
                # Check for retryable errors (HTTP 500, connection issues)
                error_str = str(e)
                if any(x in error_str for x in ["HTTP 500", "connection", "remote end hung up", "RPC failed"]):
                    if attempt < max_retries - 1:
                        wait_time = 2 ** attempt
                        print(f"  ⚠️  Transient error, retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                        time.sleep(wait_time)
                        continue
                print(f"⚠ Warning: Failed to push branch {branch_name}: {e}")
                return False

            except Exception as e:
                print(f"⚠ Warning: Failed to push branch {branch_name}: {e}")
                return False

        return False

    def create_stacked_pr(
        self,
        task: TaskNode,
        output: AgentOutputContract,
        draft: bool = True,
    ) -> Optional[PRStackItem]:
        """Create a GitHub PR for a task.

        Args:
            task: The completed task
            output: Agent output with results
            draft: Whether to create as draft PR

        Returns:
            PRStackItem with PR details, or None if GitHub not configured
        """
        if not self.github_repo:
            print("⚠ GitHub not configured, skipping PR creation")
            return None

        if task.id not in self.branch_stack:
            print(f"⚠ Branch not found for task {task.id}")
            return None

        branch_info = self.branch_stack[task.id]

        # Generate PR title in standardized format
        title = f"[Aether] {task.role.value}: {task.title}"

        body = f"""## Task: {task.title}

**Task ID:** `{task.id}`
**Role:** {task.role.value}

### Description
{task.description}

### Changes
{chr(10).join(f'- {f}' for f in output.files_modified)}

### Validation Results
"""

        for validation in output.validations:
            status = "✅" if validation.passed else "❌"
            body += f"{status} {validation.message}\n"

        body += f"""
### Execution Details
- Time: {output.execution_time_seconds:.2f}s
- Cost: ${output.cost_estimate:.4f}

---
🤖 Generated by [Aether](https://github.com/aether-ai)
"""

        # First ensure the branch is pushed to remote
        self._push_branch(branch_info.branch_name)

        # Check if there's actually a diff between head and base
        try:
            comparison = self.github_repo.compare(branch_info.parent_branch, branch_info.branch_name)
            if comparison.total_commits == 0:
                print(f"⚠ Skipping PR for {task.id}: No commits between {branch_info.branch_name} and {branch_info.parent_branch}")
                return None
        except Exception as e:
            print(f"⚠ Could not compare branches: {e}")
            # Continue anyway, let GitHub API decide

        # Create PR
        try:
            pr = self.github_repo.create_pull(
                title=title,
                body=body,
                head=branch_info.branch_name,
                base=branch_info.parent_branch,
                draft=draft,
            )

            # Update branch info
            branch_info.pr_number = pr.number
            branch_info.pr_url = pr.html_url
            branch_info.status = "draft" if draft else "ready"

            print(f"✓ Created PR #{pr.number}: {pr.html_url}")

            return branch_info

        except GithubException as e:
            error_msg = e.data.get('message', str(e)) if hasattr(e, 'data') else str(e)
            errors = e.data.get('errors', []) if hasattr(e, 'data') else []
            print(f"✗ Failed to create PR: {error_msg}")
            print(f"  Head: {branch_info.branch_name}")
            print(f"  Base: {branch_info.parent_branch}")
            for err in errors:
                print(f"  - {err.get('message', err)}")
            return None

    def update_pr_stack_info(self, task_graph: TaskGraph) -> None:
        """Update all PRs with stack relationship information.

        Args:
            task_graph: The complete task graph
        """
        if not self.github_repo:
            return

        # Build dependency map
        dep_map = {node.id: node.dependencies for node in task_graph.nodes}
        dependent_map: Dict[str, List[str]] = {}

        for node in task_graph.nodes:
            for dep_id in node.dependencies:
                if dep_id not in dependent_map:
                    dependent_map[dep_id] = []
                dependent_map[dep_id].append(node.id)

        # Update each PR
        for task_id, branch_info in self.branch_stack.items():
            if not branch_info.pr_number:
                continue

            task = task_graph.get_task(task_id)
            if not task:
                continue

            try:
                pr = self.github_repo.get_pull(branch_info.pr_number)
                current_body = pr.body or ""

                # Add stack information
                stack_info = "\n\n---\n## 📚 PR Stack\n\n"

                # Show dependencies
                if task.dependencies:
                    stack_info += "**⬇️ Depends on:**\n"
                    for dep_id in task.dependencies:
                        if dep_id in self.branch_stack:
                            dep_pr = self.branch_stack[dep_id]
                            if dep_pr.pr_number:
                                stack_info += f"- PR #{dep_pr.pr_number}\n"

                # Show dependents
                if task_id in dependent_map:
                    stack_info += "\n**⬆️ Required by:**\n"
                    for dep_task_id in dependent_map[task_id]:
                        if dep_task_id in self.branch_stack:
                            dep_pr = self.branch_stack[dep_task_id]
                            if dep_pr.pr_number:
                                stack_info += f"- PR #{dep_pr.pr_number}\n"

                # Update PR
                updated_body = current_body + stack_info
                pr.edit(body=updated_body)

                print(f"✓ Updated PR #{branch_info.pr_number} with stack info")

            except GithubException as e:
                print(f"⚠ Failed to update PR #{branch_info.pr_number}: {e}")

    def visualize_stack(self) -> str:
        """Create ASCII visualization of the branch stack.

        Returns:
            ASCII art string
        """
        lines = [
            "",
            "Branch Stack Visualization:",
            "=" * 60,
            "",
        ]

        # Sort by dependencies
        sorted_items = sorted(
            self.branch_stack.items(),
            key=lambda x: (
                x[1].parent_branch,
                x[1].branch_name,
            ),
        )

        for task_id, branch_info in sorted_items:
            pr_info = f"PR #{branch_info.pr_number}" if branch_info.pr_number else "No PR"

            lines.append(f"├─ {branch_info.branch_name}")
            lines.append(f"│  ↳ from: {branch_info.parent_branch}")
            lines.append(f"│  └─ {pr_info}")
            lines.append("│")

        lines.append("")
        return "\n".join(lines)

    def _generate_branch_name(self, task_id: str) -> str:
        """Generate a unique branch name from task ID with timestamp.

        Args:
            task_id: Task identifier

        Returns:
            Branch name in format: aether/{task_id}/{timestamp}
        """
        from datetime import datetime

        # Generate timestamp
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")

        # Convert task_001_create_api -> task-001-create-api
        task_slug = task_id.replace("_", "-")

        # Format: aether/{task_id}/{timestamp}
        return f"aether/{task_slug}/{timestamp}"

    def get_branch_info(self, task_id: str) -> Optional[PRStackItem]:
        """Get branch information for a task.

        Args:
            task_id: Task identifier

        Returns:
            PRStackItem or None
        """
        return self.branch_stack.get(task_id)

    def cleanup_branches(self, task_ids: List[str]) -> None:
        """Delete local branches for tasks.

        Args:
            task_ids: List of task IDs to clean up
        """
        for task_id in task_ids:
            if task_id in self.branch_stack:
                branch_name = self.branch_stack[task_id].branch_name
                try:
                    self.repo.delete_head(branch_name, force=True)
                    print(f"✓ Deleted branch: {branch_name}")
                except Exception as e:
                    print(f"⚠ Could not delete {branch_name}: {e}")

    # =========================================================================
    # Worktree-aware methods for parallel execution
    # =========================================================================

    async def prepare_task_branch_with_worktree(
        self,
        task_id: str,
        parent_task_id: Optional[str] = None,
        branch_name: Optional[str] = None,
    ) -> Tuple[str, Path]:
        """Prepare a branch AND create an isolated worktree for parallel execution.

        This is the primary method for parallel task execution. It creates both:
        1. A new git branch (following stacking logic)
        2. An isolated worktree directory for the agent to work in

        Args:
            task_id: Task identifier
            parent_task_id: Parent task ID (for branch stacking)
            branch_name: Custom branch name (auto-generated if None)

        Returns:
            Tuple of (branch_name, worktree_path)

        Raises:
            RuntimeError: If worktree_manager is not configured
            WorktreeCreationError: If worktree creation fails
        """
        if not self.worktree_manager:
            raise RuntimeError(
                "WorktreeManager not configured. "
                "Initialize GitStacker with worktree_manager parameter for parallel execution."
            )

        # Generate branch name if not provided
        if not branch_name:
            branch_name = self._generate_branch_name(task_id)

        # Determine parent branch
        if parent_task_id is None:
            parent_branch = self.config.base_branch
        else:
            # Check if parent task has a worktree/branch
            if parent_task_id in self.branch_stack:
                parent_branch = self.branch_stack[parent_task_id].branch_name
            elif self.worktree_manager.is_worktree_active(parent_task_id):
                # Get branch from active worktree
                parent_info = self.worktree_manager.worktrees.get(parent_task_id)
                parent_branch = parent_info.branch_name if parent_info else self.config.base_branch
            else:
                # Try to find parent branch
                parent_branch = self._find_parent_branch(parent_task_id)

        print(f"📍 Preparing worktree for task '{task_id}'")
        print(f"   Branch: {branch_name} (from {parent_branch})")

        # Create worktree
        worktree_info = await self.worktree_manager.create_worktree(
            task_id=task_id,
            branch_name=branch_name,
            parent_branch=parent_branch,
            parent_task_id=parent_task_id,
        )

        # Track in branch_stack for PR creation
        self.branch_stack[task_id] = PRStackItem(
            task_id=task_id,
            branch_name=branch_name,
            parent_branch=parent_branch,
        )

        # Register worktree path with validator
        self.validator.register_worktree(worktree_info.worktree_path)

        return branch_name, worktree_info.worktree_path

    def _find_parent_branch(self, parent_task_id: str) -> str:
        """Find the branch for a parent task.

        Args:
            parent_task_id: Parent task identifier

        Returns:
            Branch name, or base_branch if not found
        """
        # Convert task_id to possible branch patterns
        task_slug = parent_task_id.replace("_", "-")

        # Search local branches
        for head in self.repo.heads:
            if task_slug in head.name or parent_task_id in head.name:
                return head.name

        # Search remote branches
        try:
            origin = self.repo.remote("origin")
            origin.fetch()
            for ref in origin.refs:
                ref_name = ref.name.replace("origin/", "")
                if task_slug in ref_name or parent_task_id in ref_name:
                    return ref_name
        except Exception:
            pass

        print(f"  ⚠️  Parent branch for {parent_task_id} not found, using {self.config.base_branch}")
        return self.config.base_branch

    def commit_and_push_in_worktree(
        self,
        task_id: str,
        worktree_path: Path,
        modified_files: List[str],
        message: Optional[str] = None,
        author_name: str = "Aether Agent",
        author_email: str = "agent@aether.ai",
    ) -> str:
        """Commit and push changes from a specific worktree.

        This method operates on the worktree's isolated repository state,
        not the main repository. Safe for parallel execution.

        Args:
            task_id: Task identifier
            worktree_path: Path to the worktree directory
            modified_files: List of files to commit
            message: Commit message (auto-generated if None)
            author_name: Git author name
            author_email: Git author email

        Returns:
            Commit SHA

        Raises:
            ValueError: If task_id not in branch_stack
            WorkspaceBoundaryViolation: If files escape worktree
        """
        if task_id not in self.branch_stack:
            raise ValueError(f"Task {task_id} not found in branch_stack")

        branch_info = self.branch_stack[task_id]
        branch_name = branch_info.branch_name

        # Validate worktree path
        if not worktree_path.exists():
            raise ValueError(f"Worktree path does not exist: {worktree_path}")

        # Create Repo object for the worktree
        worktree_repo = Repo(str(worktree_path))

        # Verify we're on the correct branch
        if worktree_repo.active_branch.name != branch_name:
            print(f"  ⚠️  Worktree on wrong branch, checking out {branch_name}")
            worktree_repo.heads[branch_name].checkout()

        # Filter files
        if not modified_files:
            print("  ⚠️  No files to commit - modified_files is empty")
            self._push_worktree_branch(worktree_repo, branch_name)
            return worktree_repo.head.commit.hexsha

        safe_files = self.validator.filter_files(modified_files)
        if not safe_files:
            print("  ⚠️  All files filtered out - nothing safe to commit")
            self._push_worktree_branch(worktree_repo, branch_name)
            return worktree_repo.head.commit.hexsha

        # Generate commit message if not provided
        if not message:
            message = f"""[Aether] Complete task: {task_id}

Modified files:
{chr(10).join(f'- {f}' for f in safe_files)}

Generated by Aether AI Agent
"""

        # Stage files (relative to worktree)
        for file_path in safe_files:
            try:
                # Make path relative to worktree
                if Path(file_path).is_absolute():
                    rel_path = Path(file_path).relative_to(worktree_path)
                else:
                    rel_path = Path(file_path)
                worktree_repo.index.add([str(rel_path)])
                print(f"  ✓ Staged: {rel_path}")
            except Exception as e:
                print(f"  ⚠️  Could not stage {file_path}: {e}")

        # Check if there are changes
        if not worktree_repo.index.diff("HEAD"):
            print("  ⚠️  No changes to commit")
            self._push_worktree_branch(worktree_repo, branch_name)
            return worktree_repo.head.commit.hexsha

        # Configure author
        with worktree_repo.config_writer() as config:
            config.set_value("user", "name", author_name)
            config.set_value("user", "email", author_email)

        # Commit
        try:
            commit = worktree_repo.index.commit(message)
            commit_sha = commit.hexsha
            print(f"  ✓ Committed: {commit_sha[:8]}")
        except Exception as e:
            raise RuntimeError(f"Failed to commit in worktree: {e}")

        # Push
        self._push_worktree_branch(worktree_repo, branch_name)

        return commit_sha

    def _push_worktree_branch(self, worktree_repo: Repo, branch_name: str, max_retries: int = 3) -> bool:
        """Push branch from worktree to remote with retry logic.

        Args:
            worktree_repo: GitPython Repo for the worktree
            branch_name: Branch to push
            max_retries: Maximum number of retry attempts

        Returns:
            True if push succeeded
        """
        import time

        for attempt in range(max_retries):
            try:
                origin = worktree_repo.remote("origin")
                push_info_list = origin.push(refspec=f"{branch_name}:{branch_name}", force=False)

                # Check for push errors in the result
                all_ok = True
                for push_info in push_info_list:
                    if push_info.flags & push_info.ERROR:
                        print(f"  ⚠️  Push error: {push_info.summary}")
                        all_ok = False
                    elif push_info.flags & push_info.REJECTED:
                        print(f"  ⚠️  Push rejected: {push_info.summary}")
                        all_ok = False
                    elif push_info.flags & push_info.REMOTE_FAILURE:
                        print(f"  ⚠️  Remote failure: {push_info.summary}")
                        all_ok = False

                if all_ok:
                    print(f"  ✓ Pushed to origin/{branch_name}")
                    return True
                else:
                    if attempt < max_retries - 1:
                        wait_time = 2 ** attempt  # Exponential backoff
                        print(f"  ⚠️  Push had errors, retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                        time.sleep(wait_time)
                    else:
                        print(f"  ⚠️  Push failed after {max_retries} attempts")
                        return False

            except GitCommandError as e:
                # Check for retryable errors (HTTP 500, connection issues)
                error_str = str(e)
                if any(x in error_str for x in ["HTTP 500", "connection", "remote end hung up", "RPC failed"]):
                    if attempt < max_retries - 1:
                        wait_time = 2 ** attempt
                        print(f"  ⚠️  Transient error, retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                        time.sleep(wait_time)
                        continue
                print(f"  ⚠️  Failed to push: {e}")
                return False

            except Exception as e:
                print(f"  ⚠️  Failed to push: {e}")
                return False

        return False

    async def cleanup_worktree(self, task_id: str, force: bool = False) -> None:
        """Clean up worktree after task completion.

        Args:
            task_id: Task identifier
            force: Force removal even with uncommitted changes
        """
        if not self.worktree_manager:
            return

        # Unregister from validator
        worktree_path = self.worktree_manager.get_worktree_path(task_id)
        if worktree_path:
            self.validator.unregister_worktree(worktree_path)

        # Remove worktree
        await self.worktree_manager.remove_worktree(task_id, force=force)
