"""E2B sandbox integration for safe code execution."""

import os
from typing import Any, Dict, Optional

# E2B is optional - only needed for full agent execution
try:
    from e2b_code_interpreter.code_interpreter_async import AsyncSandbox as CodeInterpreter
    E2B_AVAILABLE = True
except ImportError:
    CodeInterpreter = None
    E2B_AVAILABLE = False

from aether.core.models import WorkspaceConfig


class Workspace:
    """Manages a GitHub repository in an E2B sandbox environment.

    This class provides a safe, isolated environment for AI agents to:
    - Clone and navigate a repository
    - Execute code and commands
    - Run tests and linters
    - Make file modifications
    """

    def __init__(self, config: WorkspaceConfig, api_key: Optional[str] = None):
        """Initialize the workspace.

        Args:
            config: Workspace configuration
            api_key: E2B API key (defaults to E2B_API_KEY env var)
        """
        self.config = config
        self.api_key = api_key or os.getenv("E2B_API_KEY")

        # E2B is optional - only check if we actually need it
        if not E2B_AVAILABLE:
            print("⚠️  E2B not installed - full agent execution will not work")
            print("   For testing, use: aether hello (decomposition only)")
            print("   To enable full execution: pip install e2b e2b-code-interpreter")

        self.sandbox: Optional[CodeInterpreter] = None
        self._repo_cloned = False

    async def __aenter__(self) -> "Workspace":
        """Context manager entry - create sandbox."""
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit - cleanup sandbox."""
        await self.stop()

    async def start(self) -> None:
        """Start the E2B sandbox."""
        if self.sandbox is not None:
            return

        if not E2B_AVAILABLE:
            raise RuntimeError(
                "E2B is not installed. Install with: pip install e2b e2b-code-interpreter"
            )

        if not self.api_key:
            raise ValueError(
                "E2B_API_KEY must be set for full agent execution.\n"
                "For testing decomposition only, use: aether hello"
            )

        self.sandbox = await CodeInterpreter.create(api_key=self.api_key)
        print(f"✓ E2B sandbox started: {self.sandbox.sandbox_id}")

    async def stop(self) -> None:
        """Stop and cleanup the E2B sandbox."""
        if self.sandbox:
            await self.sandbox.kill()
            self.sandbox = None
            self._repo_cloned = False
            print("✓ E2B sandbox stopped")

    async def clone_repository(self, branch: str = "main") -> Dict[str, Any]:
        """Clone the GitHub repository into the sandbox.

        Args:
            branch: Branch to clone (default: main)

        Returns:
            Execution result with stdout/stderr
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        if self._repo_cloned:
            # Switch branch if different
            result = await self.execute_command(f"cd {self.config.repo_name} && git checkout {branch}")
            return result

        # Clone the repository
        clone_cmd = f"git clone -b {branch} {self.config.repo_url}"
        result = await self.execute_command(clone_cmd)

        if result.get("error"):
            raise RuntimeError(f"Failed to clone repository: {result['error']}")

        self._repo_cloned = True
        print(f"✓ Repository cloned: {self.config.repo_name} (branch: {branch})")
        return result

    async def execute_command(self, command: str, cwd: Optional[str] = None) -> Dict[str, Any]:
        """Execute a shell command in the sandbox.

        Args:
            command: Shell command to execute
            cwd: Working directory (optional)

        Returns:
            Dict with 'stdout', 'stderr', 'exit_code', 'error' keys
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        try:
            # Prepend cd command if cwd specified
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
            file_path: Path to the file (relative to repo root)

        Returns:
            File contents as string
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        result = await self.execute_command(f"cat {file_path}")
        if result.get("error"):
            raise FileNotFoundError(f"Failed to read file: {file_path}")
        return result["stdout"]

    async def write_file(self, file_path: str, content: str) -> None:
        """Write content to a file in the sandbox.

        Args:
            file_path: Path to the file (relative to repo root)
            content: Content to write
        """
        if not self.sandbox:
            raise RuntimeError("Sandbox not started")

        # Escape content for safe shell execution
        # In production, use a better method like writing to temp file
        escaped_content = content.replace("'", "'\\''")
        result = await self.execute_command(f"cat > {file_path} << 'AETHER_EOF'\n{content}\nAETHER_EOF")

        if result.get("error"):
            raise RuntimeError(f"Failed to write file: {file_path}")

    async def create_branch(self, branch_name: str, parent_branch: str = "main") -> Dict[str, Any]:
        """Create a new Git branch.

        Args:
            branch_name: Name of the new branch
            parent_branch: Branch to branch from

        Returns:
            Execution result
        """
        commands = [
            f"cd {self.config.repo_name}",
            f"git fetch origin {parent_branch}",
            f"git checkout -b {branch_name} origin/{parent_branch}",
        ]
        return await self.execute_command(" && ".join(commands))

    async def commit_changes(self, message: str) -> Dict[str, Any]:
        """Commit changes in the current branch.

        Args:
            message: Commit message

        Returns:
            Execution result
        """
        commands = [
            f"cd {self.config.repo_name}",
            "git add -A",
            f'git commit -m "{message}"',
        ]
        return await self.execute_command(" && ".join(commands))

    async def run_tests(self, test_command: str = "pytest") -> Dict[str, Any]:
        """Run tests in the repository.

        Args:
            test_command: Command to run tests (default: pytest)

        Returns:
            Test execution results
        """
        return await self.execute_command(
            f"cd {self.config.repo_name} && {test_command}"
        )

    async def install_dependencies(self) -> Dict[str, Any]:
        """Install project dependencies.

        Detects package manager and installs dependencies.

        Returns:
            Installation result
        """
        # Check for package manager files
        checks = [
            ("package.json", "npm install"),
            ("requirements.txt", "pip install -r requirements.txt"),
            ("pyproject.toml", "pip install -e ."),
            ("Gemfile", "bundle install"),
            ("go.mod", "go mod download"),
        ]

        for file, install_cmd in checks:
            file_check = await self.execute_command(
                f"cd {self.config.repo_name} && test -f {file} && echo 'found'"
            )
            if "found" in file_check.get("stdout", ""):
                print(f"✓ Found {file}, running: {install_cmd}")
                return await self.execute_command(f"cd {self.config.repo_name} && {install_cmd}")

        print("⚠ No dependency file found, skipping installation")
        return {"stdout": "No dependencies to install", "exit_code": 0}
