"""Persistent E2B sandbox management for thread-based execution.

This module implements a shared sandbox session per thread_id, allowing:
- Multiple agents to work in the same environment
- Git operations to run inside the sandbox
- Real-time code snippet updates
"""

import os
from typing import Any, Dict, List, Optional
from pathlib import Path

from e2b_code_interpreter import CodeInterpreter

from aether.core.models import WorkspaceConfig
from aether.vcs.git_stacker import GitStacker
from aether.core.mcp_host import MCPHost


class PersistentSandbox:
    """Persistent E2B sandbox for a complete thread execution.

    Unlike creating a new sandbox per agent, this maintains one sandbox
    for the entire ticket execution, allowing:
    - Git operations across multiple tasks
    - Shared file system state
    - Reduced startup overhead
    """

    def __init__(
        self,
        thread_id: str,
        workspace_config: WorkspaceConfig,
        api_key: Optional[str] = None,
    ):
        """Initialize the persistent sandbox.

        Args:
            thread_id: Unique thread identifier
            workspace_config: Workspace configuration
            api_key: E2B API key
        """
        self.thread_id = thread_id
        self.config = workspace_config
        self.api_key = api_key or os.getenv("E2B_API_KEY")

        if not self.api_key:
            raise ValueError("E2B_API_KEY must be set")

        self.sandbox: Optional[CodeInterpreter] = None
        self.git_stacker: Optional[GitStacker] = None
        self.mcp_host: Optional[MCPHost] = None
        self._repo_cloned = False
        self._current_branch: Optional[str] = None

    async def __aenter__(self) -> "PersistentSandbox":
        """Context manager entry."""
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        await self.stop()

    async def start(self) -> None:
        """Start the E2B sandbox and clone repository."""
        if self.sandbox is not None:
            print(f"✓ Sandbox already running: {self.sandbox.sandbox_id}")
            return

        print(f"🚀 Starting persistent sandbox for thread: {self.thread_id}")

        # Create E2B sandbox
        self.sandbox = CodeInterpreter(api_key=self.api_key)
        print(f"✓ E2B sandbox started: {self.sandbox.sandbox_id}")

        # Clone repository
        await self.clone_repository()

        # Initialize Git stacker
        repo_path = f"/home/user/{self.config.repo_name.split('/')[-1]}"
        self.git_stacker = GitStacker(
            repo_path=repo_path,
            workspace_config=self.config,
        )

        # Initialize MCP host for codebase intelligence
        try:
            self.mcp_host = MCPHost(repo_path=repo_path)
            print(f"✓ MCP host initialized with codebase intelligence")
        except Exception as e:
            print(f"⚠ MCP host initialization failed: {e}")
            self.mcp_host = None

        print(f"✓ Persistent sandbox ready")

    async def stop(self) -> None:
        """Stop and cleanup the sandbox."""
        if self.sandbox:
            await self.sandbox.close()
            self.sandbox = None
            self.git_stacker = None
            self.mcp_host = None
            self._repo_cloned = False
            print("✓ Sandbox stopped")

    async def clone_repository(self) -> None:
        """Clone the GitHub repository into the sandbox."""
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        if self._repo_cloned:
            print("✓ Repository already cloned")
            return

        # Clone command
        clone_cmd = f"git clone {self.config.repo_url}"
        result = await self.execute_command(clone_cmd)

        if result.get("error"):
            raise RuntimeError(f"Failed to clone repository: {result['error']}")

        self._repo_cloned = True
        self._current_branch = self.config.base_branch

        print(f"✓ Repository cloned: {self.config.repo_name}")

        # Navigate to repo directory
        repo_dir = self.config.repo_name.split("/")[-1]
        await self.execute_command(f"cd {repo_dir}")

    async def prepare_task_branch(
        self,
        task_id: str,
        parent_task_id: Optional[str] = None,
        branch_name: Optional[str] = None,
    ) -> str:
        """Prepare a Git branch for task execution.

        Args:
            task_id: Task identifier
            parent_task_id: Parent task ID (for stacking)
            branch_name: Custom branch name

        Returns:
            Name of the prepared branch
        """
        if not self.git_stacker:
            raise RuntimeError("Git stacker not initialized")

        # Use Git stacker to prepare branch
        branch = self.git_stacker.prepare_task_branch(
            task_id=task_id,
            parent_task_id=parent_task_id,
            branch_name=branch_name,
        )

        self._current_branch = branch
        return branch

    async def commit_and_push(
        self,
        task_id: str,
        modified_files: List[str],
        message: Optional[str] = None,
    ) -> str:
        """Commit changes and push to remote.

        Args:
            task_id: Task identifier
            modified_files: Files that were modified
            message: Commit message

        Returns:
            Commit SHA
        """
        if not self.git_stacker:
            raise RuntimeError("Git stacker not initialized")

        return self.git_stacker.commit_and_push(
            task_id=task_id,
            modified_files=modified_files,
            message=message,
        )

    async def execute_command(self, command: str, cwd: Optional[str] = None) -> Dict[str, Any]:
        """Execute a shell command in the sandbox.

        Args:
            command: Shell command to execute
            cwd: Working directory

        Returns:
            Dict with stdout, stderr, exit_code, error
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        try:
            if cwd:
                command = f"cd {cwd} && {command}"

            execution = await self.sandbox.notebook.exec_cell(command)

            return {
                "stdout": execution.text if hasattr(execution, "text") else "",
                "stderr": execution.error if hasattr(execution, "error") else "",
                "exit_code": 0 if not execution.error else 1,
                "error": execution.error if hasattr(execution, "error") else None,
            }

        except Exception as e:
            return {
                "stdout": "",
                "stderr": str(e),
                "exit_code": 1,
                "error": str(e),
            }

    async def execute_python(self, code: str) -> Dict[str, Any]:
        """Execute Python code in the sandbox.

        Args:
            code: Python code to execute

        Returns:
            Dict with execution results
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        try:
            execution = await self.sandbox.notebook.exec_cell(code)

            return {
                "results": execution.results,
                "stdout": execution.text if hasattr(execution, "text") else "",
                "stderr": execution.error if hasattr(execution, "error") else "",
                "error": execution.error if hasattr(execution, "error") else None,
            }

        except Exception as e:
            return {
                "results": [],
                "stdout": "",
                "stderr": str(e),
                "error": str(e),
            }

    async def read_file(self, file_path: str) -> str:
        """Read a file from the sandbox.

        Args:
            file_path: Path to file (relative to repo root)

        Returns:
            File contents
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        repo_dir = self.config.repo_name.split("/")[-1]
        full_path = f"/home/user/{repo_dir}/{file_path}"

        result = await self.execute_command(f"cat {full_path}")

        if result.get("error"):
            raise FileNotFoundError(f"Failed to read file: {file_path}")

        return result["stdout"]

    async def write_file(self, file_path: str, content: str) -> None:
        """Write content to a file in the sandbox.

        Args:
            file_path: Path to file (relative to repo root)
            content: Content to write
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        repo_dir = self.config.repo_name.split("/")[-1]
        full_path = f"/home/user/{repo_dir}/{file_path}"

        # Ensure directory exists
        dir_path = str(Path(full_path).parent)
        await self.execute_command(f"mkdir -p {dir_path}")

        # Write file using heredoc
        escaped_content = content.replace("'", "'\\''")
        cmd = f"cat > {full_path} << 'AETHER_EOF'\n{content}\nAETHER_EOF"

        result = await self.execute_command(cmd)

        if result.get("error"):
            raise RuntimeError(f"Failed to write file: {file_path}")

    async def list_files(self, pattern: str = "*") -> List[str]:
        """List files in the repository.

        Args:
            pattern: Glob pattern

        Returns:
            List of file paths
        """
        repo_dir = self.config.repo_name.split("/")[-1]
        result = await self.execute_command(
            f"find /home/user/{repo_dir} -name '{pattern}' -type f"
        )

        if result.get("error"):
            return []

        files = result["stdout"].strip().split("\n")
        return [f for f in files if f]

    async def get_code_snippets(self, files: List[str]) -> Dict[str, str]:
        """Get code snippets for specified files.

        Args:
            files: List of file paths

        Returns:
            Dict mapping file path to content
        """
        snippets = {}

        for file_path in files:
            try:
                content = await self.read_file(file_path)
                snippets[file_path] = content
            except Exception as e:
                print(f"⚠ Could not read {file_path}: {e}")

        return snippets

    async def run_tests(self, test_command: str = "pytest") -> Dict[str, Any]:
        """Run tests in the repository.

        Args:
            test_command: Command to run tests

        Returns:
            Test execution results
        """
        repo_dir = self.config.repo_name.split("/")[-1]
        return await self.execute_command(
            f"cd /home/user/{repo_dir} && {test_command}"
        )

    async def install_dependencies(self) -> Dict[str, Any]:
        """Install project dependencies.

        Returns:
            Installation result
        """
        repo_dir = self.config.repo_name.split("/")[-1]
        base_path = f"/home/user/{repo_dir}"

        # Check for various package managers
        checks = [
            ("package.json", "npm install"),
            ("requirements.txt", "pip install -r requirements.txt"),
            ("pyproject.toml", "pip install -e ."),
            ("Gemfile", "bundle install"),
            ("go.mod", "go mod download"),
        ]

        for file, install_cmd in checks:
            check_result = await self.execute_command(
                f"test -f {base_path}/{file} && echo 'found'"
            )

            if "found" in check_result.get("stdout", ""):
                print(f"✓ Found {file}, running: {install_cmd}")
                return await self.execute_command(f"cd {base_path} && {install_cmd}")

        print("⚠ No dependency file found")
        return {"stdout": "No dependencies to install", "exit_code": 0}

    async def get_modified_files(self) -> List[str]:
        """Get list of modified files in the current branch.

        Returns:
            List of modified file paths
        """
        repo_dir = self.config.repo_name.split("/")[-1]
        result = await self.execute_command(
            f"cd /home/user/{repo_dir} && git status --porcelain"
        )

        if result.get("error"):
            return []

        files = []
        for line in result["stdout"].strip().split("\n"):
            if line:
                # Parse git status output
                parts = line.strip().split(maxsplit=1)
                if len(parts) == 2:
                    files.append(parts[1])

        return files

    def get_current_branch(self) -> Optional[str]:
        """Get the current Git branch.

        Returns:
            Current branch name
        """
        return self._current_branch

    async def get_git_diff(self) -> str:
        """Get Git diff for current changes.

        Returns:
            Diff output
        """
        repo_dir = self.config.repo_name.split("/")[-1]
        result = await self.execute_command(f"cd /home/user/{repo_dir} && git diff")

        return result.get("stdout", "")

    def get_mcp_tools(self) -> List[Dict[str, Any]]:
        """Get MCP tools schema for agents.

        Returns:
            List of tool schemas that can be provided to agents
        """
        if not self.mcp_host:
            return []

        return self.mcp_host.export_tools_schema()

    async def search_codebase(
        self,
        query: str,
        max_results: int = 10,
        file_pattern: Optional[str] = None,
        case_sensitive: bool = False,
    ) -> List[Dict[str, Any]]:
        """Search the codebase using MCP semantic search.

        Powered by ripgrep for high-performance searching when available.

        Args:
            query: Search query
            max_results: Maximum results to return
            file_pattern: Optional file pattern filter
            case_sensitive: Case-sensitive search

        Returns:
            List of search results
        """
        if not self.mcp_host:
            return []

        # Call async semantic_search
        results = await self.mcp_host.semantic_search(
            query=query,
            max_results=max_results,
            file_pattern=file_pattern,
            case_sensitive=case_sensitive,
        )

        # Convert to dict format
        return [
            {
                "file_path": r.file_path,
                "line_number": r.line_number,
                "content": r.content,
                "score": r.score,
                "context": r.context,
            }
            for r in results
        ]

    async def find_symbol(self, symbol_name: str) -> List[Dict[str, Any]]:
        """Find functions, classes, or methods by name.

        Args:
            symbol_name: Name of symbol to find

        Returns:
            List of matching symbols
        """
        if not self.mcp_host:
            return []

        symbols = self.mcp_host.find_symbol(symbol_name)

        # Convert to dict format
        return [
            {
                "name": s.name,
                "type": s.type,
                "file_path": s.file_path,
                "line_number": s.line_number,
                "signature": s.signature,
            }
            for s in symbols
        ]
