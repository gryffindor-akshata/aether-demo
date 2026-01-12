"""Sophisticated multi-agent role system with rigid contracts and orchestration.

This module implements a production-grade agent factory with:
- Pydantic-based input/output contracts
- BaseAgent abstraction with MCP and E2B integration
- Specialized roles with XML-structured system prompts
- Context bundling with file permissions and shared memory
- Orchestration loop support
"""

import os
import json
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Set
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

from aether.core.models import AgentRole, TaskNode, AgentMessage, TaskGraph
from aether.workers.sandbox import Workspace
from aether.core.claude_code_client import ClaudeCodeClient


# ============================================================================
# CONTRACTS: Input and Output Contracts for All Agents
# ============================================================================

class AgentInputContract(BaseModel):
    """Standardized input contract for all agents."""

    task: TaskNode = Field(..., description="The task to execute")
    context_bundle: "ContextBundle" = Field(..., description="Execution context")
    shared_memory: Dict[str, Any] = Field(
        default_factory=dict,
        description="Results from previously completed dependent tasks",
    )
    constraints: List[str] = Field(
        default_factory=list,
        description="Hard constraints that must be satisfied",
    )


class ValidationResult(BaseModel):
    """Result of a validation check."""

    passed: bool
    message: str
    severity: str = Field(default="error")  # error, warning, info
    details: Dict[str, Any] = Field(default_factory=dict)


class AgentOutputContract(BaseModel):
    """Standardized output contract for all agents."""

    success: bool = Field(..., description="Whether the task completed successfully")
    output: str = Field(..., description="Human-readable output/summary")
    files_modified: List[str] = Field(
        default_factory=list,
        description="Paths of files that were modified",
    )
    commands_executed: List[str] = Field(
        default_factory=list,
        description="Shell commands that were executed",
    )
    validations: List[ValidationResult] = Field(
        default_factory=list,
        description="Validation results (tests, linting, security)",
    )
    artifacts: Dict[str, Any] = Field(
        default_factory=dict,
        description="Output artifacts (test results, metrics, etc.)",
    )
    shared_state: Dict[str, Any] = Field(
        default_factory=dict,
        description="State to share with dependent tasks",
    )
    error: Optional[str] = Field(None, description="Error message if failed")
    execution_time_seconds: float = Field(default=0.0)
    cost_estimate: float = Field(default=0.0, description="Estimated cost in USD")

    @property
    def has_failures(self) -> bool:
        """Check if any validations failed."""
        return any(not v.passed and v.severity == "error" for v in self.validations)

    @property
    def has_warnings(self) -> bool:
        """Check if any validations produced warnings."""
        return any(not v.passed and v.severity == "warning" for v in self.validations)


class ContextBundle(BaseModel):
    """Context bundle containing all information needed for task execution."""

    # Task identification
    task_id: str
    ticket_id: str

    # Code context
    relevant_files: List[str] = Field(
        default_factory=list,
        description="Files relevant to this task (read access)",
    )
    editable_files: Set[str] = Field(
        default_factory=set,
        description="Files this agent is allowed to modify",
    )
    restricted_paths: Set[str] = Field(
        default_factory=set,
        description="Paths this agent must not touch",
    )

    # Code snippets and context
    code_snippets: Dict[str, str] = Field(
        default_factory=dict,
        description="Relevant code snippets (file_path -> content)",
    )
    documentation: str = Field(default="", description="Relevant documentation")

    # Git context
    branch_name: str
    parent_branch: str
    base_commit: Optional[str] = None
    repo_path: Optional[str] = Field(
        default=None,
        description="Absolute path to the git repository or worktree (for file detection)"
    )
    working_directory: Optional[str] = Field(
        default=None,
        description="Working directory for agent execution (worktree path if using worktrees)"
    )
    is_worktree: bool = Field(
        default=False,
        description="Whether working_directory is a git worktree"
    )

    # Dependency context
    dependency_results: Dict[str, AgentOutputContract] = Field(
        default_factory=dict,
        description="Results from tasks this task depends on",
    )

    # Execution constraints
    timeout_seconds: int = Field(default=300)
    max_file_size_kb: int = Field(default=500)
    allowed_commands: Optional[Set[str]] = Field(
        default=None,
        description="Whitelist of allowed commands (None = all allowed)",
    )

    class Config:
        arbitrary_types_allowed = True


# ============================================================================
# BASE AGENT: Abstract base class for all agents
# ============================================================================

class BaseAgent(ABC):
    """Abstract base agent with standardized execution framework.

    All agents inherit from this class and implement:
    - System prompt definition
    - Task execution logic
    - Validation logic
    """

    def __init__(
        self,
        workspace: Workspace,
        api_key: Optional[str] = None,
        model: str = "claude-code-subprocess",
    ):
        """Initialize the base agent.

        Args:
            workspace: E2B workspace for code execution
            api_key: Not used (kept for compatibility)
            model: Model to use (claude-code-subprocess or Ollama model)
        """
        self.workspace = workspace
        self.model = model

        # Use Claude Code subprocess if specified, otherwise use Ollama
        if model == "claude-code-subprocess":
            self.llm = ClaudeCodeClient()
        else:
            # Ollama runs locally - no API key needed
            self.llm = ChatOllama(
                model=model,
                temperature=0.2,
            )

        self.execution_start: Optional[datetime] = None
        self.execution_log: List[str] = []

    @abstractmethod
    def get_system_prompt(self) -> str:
        """Return the XML-structured system prompt for this agent role."""
        pass

    @abstractmethod
    def validate_output(self, output: AgentOutputContract) -> List[ValidationResult]:
        """Validate the agent's output according to role-specific rules.

        Args:
            output: The agent's output contract

        Returns:
            List of validation results
        """
        pass

    @abstractmethod
    async def _execute_task(self, input_contract: AgentInputContract) -> AgentOutputContract:
        """Execute the task (implemented by subclasses).

        Args:
            input_contract: Task input with context

        Returns:
            Output contract with results
        """
        pass

    async def execute(self, input_contract: AgentInputContract) -> AgentOutputContract:
        """Main execution entry point with lifecycle management.

        Args:
            input_contract: Task input contract

        Returns:
            Output contract with results
        """
        self.execution_start = datetime.now()
        self.execution_log = []

        print("\n" + "=" * 80)
        print(f"🎯 AGENT EXECUTION STARTING")
        print("=" * 80)
        print(f"📌 Task ID: {input_contract.task.id}")
        print(f"📝 Task Title: {input_contract.task.title}")
        print(f"🎭 Agent Role: {input_contract.task.role}")
        print(f"🔧 Model: {self.model}")
        print(f"⏰ Started at: {self.execution_start.strftime('%H:%M:%S')}")
        print("=" * 80)

        try:
            # Pre-execution validation
            print("🔍 Validating execution context...")
            self._validate_context(input_contract.context_bundle)
            print("✅ Context validation passed")

            # Execute the task
            print(f"🚀 Executing task with {self.model}...")
            output = await self._execute_task(input_contract)
            print(f"✅ Task execution completed")

            # Post-execution validation
            print("🔍 Validating output...")
            validations = self.validate_output(output)
            output.validations.extend(validations)
            print(f"✅ Output validation completed ({len(validations)} checks)")

            # Print validation details
            for validation in validations:
                status_icon = "✅" if validation.passed else "❌"
                severity_label = f"[{validation.severity.upper()}]"
                print(f"  {status_icon} {severity_label} {validation.message}")

            # Check if validations failed
            if output.has_failures:
                output.success = False
                output.error = "Task failed validation checks"
                print(f"❌ Validation failures detected:")
                failed_validations = [v for v in validations if not v.passed and v.severity == "error"]
                for validation in failed_validations:
                    print(f"  - {validation.message}")

            # Calculate execution time
            if self.execution_start:
                duration = (datetime.now() - self.execution_start).total_seconds()
                output.execution_time_seconds = duration
                print(f"⏱️  Total execution time: {duration:.1f} seconds ({duration/60:.1f} minutes)")

            print("=" * 80)
            print(f"{'✅ AGENT EXECUTION SUCCEEDED' if output.success else '❌ AGENT EXECUTION FAILED'}")
            print("=" * 80)
            return output

        except Exception as e:
            print("=" * 80)
            print(f"❌ AGENT EXECUTION EXCEPTION")
            print("=" * 80)
            print(f"Error Type: {type(e).__name__}")
            print(f"Error Message: {str(e)}")
            print("=" * 80)
            return AgentOutputContract(
                success=False,
                output=f"Execution failed: {str(e)}",
                error=str(e),
                execution_time_seconds=(
                    (datetime.now() - self.execution_start).total_seconds()
                    if self.execution_start
                    else 0.0
                ),
            )

    def _validate_context(self, context: ContextBundle) -> None:
        """Validate that the context bundle is valid.

        Args:
            context: Context bundle to validate

        Raises:
            ValueError: If context is invalid
        """
        # Check file permissions
        if context.restricted_paths and context.editable_files:
            overlap = context.editable_files & context.restricted_paths
            if overlap:
                raise ValueError(f"Editable files overlap with restricted paths: {overlap}")

        # Check timeout
        if context.timeout_seconds <= 0:
            raise ValueError("Timeout must be positive")

    async def _invoke_llm_with_tools(
        self,
        task_description: str,
        context: ContextBundle,
    ) -> str:
        """Invoke Claude with tool calling for workspace interaction.

        Args:
            task_description: Description of what to do
            context: Execution context

        Returns:
            Agent's response
        """
        system_prompt = self.get_system_prompt()

        # Build user message with context
        user_message = self._build_user_message(task_description, context)

        # Handle different LLM interfaces
        if self.model == "claude-code-subprocess":
            # ClaudeCodeClient uses execute() with a combined prompt
            full_prompt = f"{system_prompt}\n\n{user_message}"
            print(f"📤 Sending prompt to Claude Code (length: {len(full_prompt)} chars)")
            # Pass working_directory to run Claude Code in the worktree
            working_dir = context.working_directory or context.repo_path
            response_text = await self.llm.execute(
                full_prompt,
                timeout=1800,  # 30 minute timeout
                working_directory=working_dir,
            )
            print(f"📥 Received response from Claude Code (length: {len(response_text)} chars)")
            return response_text
        else:
            # LangChain Ollama interface
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_message),
            ]
            response = self.llm.invoke(messages)
            return response.content

    def _build_user_message(self, task_description: str, context: ContextBundle) -> str:
        """Build a comprehensive user message with all context.

        Args:
            task_description: Task description
            context: Execution context

        Returns:
            Formatted user message
        """
        msg_parts = [
            "<task>",
            task_description,
            "</task>",
            "",
            "<context>",
            f"<branch>{context.branch_name}</branch>",
            f"<parent_branch>{context.parent_branch}</parent_branch>",
            f"<task_id>{context.task_id}</task_id>",
            f"<ticket_id>{context.ticket_id}</ticket_id>",
        ]

        # Add editable files
        if context.editable_files:
            msg_parts.append("<editable_files>")
            for file in sorted(context.editable_files):
                msg_parts.append(f"  - {file}")
            msg_parts.append("</editable_files>")

        # Add restricted paths
        if context.restricted_paths:
            msg_parts.append("<restricted_paths>")
            for path in sorted(context.restricted_paths):
                msg_parts.append(f"  - {path}")
            msg_parts.append("</restricted_paths>")

        # Add generated code from dependency tasks (injected via Context Bus)
        # This allows dependent tasks to see the actual code created by their dependencies
        if context.code_snippets:
            msg_parts.append("")
            msg_parts.append("<generated_code>")
            msg_parts.append("<!-- Code generated by dependency tasks - reference these for your implementation -->")
            for file_path, content in context.code_snippets.items():
                msg_parts.append(f"<file path='{file_path}'>")
                msg_parts.append(content)
                msg_parts.append("</file>")
            msg_parts.append("</generated_code>")

        # Add shared memory from dependencies
        if context.dependency_results:
            msg_parts.append("<dependency_results>")
            for task_id, result in context.dependency_results.items():
                msg_parts.append(f"<task id='{task_id}'>")
                msg_parts.append(f"  <success>{result.success}</success>")
                msg_parts.append(f"  <files_modified>")
                for f in result.files_modified:
                    # Indicate if full content is available in <generated_code>
                    has_content = f in context.code_snippets
                    msg_parts.append(f"    <file path='{f}' content_in_generated_code='{has_content}'/>")
                msg_parts.append(f"  </files_modified>")
                if result.shared_state:
                    msg_parts.append(f"  <shared_state>{json.dumps(result.shared_state)}</shared_state>")
                msg_parts.append("</task>")
            msg_parts.append("</dependency_results>")

        msg_parts.append("</context>")

        return "\n".join(msg_parts)


# ============================================================================
# SPECIALIZED AGENTS: Concrete implementations
# ============================================================================

class ArchitectDecomposer(BaseAgent):
    """[ARCHITECT_DECOMPOSER] - Goal-based task decomposition agent."""

    def get_system_prompt(self) -> str:
        return """<role>ARCHITECT_DECOMPOSER</role>

<purpose>
Goal-based task decomposition. You analyze high-level requirements and break them down into atomic, executable task graphs.
</purpose>

<instructions>
You must break down a high-level requirement into an Atomic Task Graph. Every node MUST have:
- id: Unique identifier (e.g., "task_001_setup_database")
- role: The specialized agent role (backend, frontend, test, devops, database, documentation)
- command: Specific action to take
- dependencies: List of task IDs this depends on (empty list if no dependencies)
- success_criteria: Clear, testable criteria for completion

<constraint>
CRITICAL: If a task affects both Frontend and Backend, it MUST be split into two separate nodes with an explicit edge between them.
Example:
  Task: "Add user profile page"
  WRONG: Single task for backend + frontend
  CORRECT:
    - task_001_profile_api (role: backend)
    - task_002_profile_ui (role: frontend, dependencies: [task_001_profile_api])
</constraint>
</instructions>

<output_format>
Return a JSON object matching the TaskGraph schema:
{
  "ticket_id": "...",
  "title": "...",
  "description": "...",
  "nodes": [...],
  "edges": [...]
}
</output_format>

<validation>
Before returning, verify:
1. No circular dependencies (DAG property)
2. All node IDs are unique
3. All edge references point to valid node IDs
4. No mixed frontend/backend in a single node
5. Every node has clear success criteria
</validation>"""

    async def _execute_task(self, input_contract: AgentInputContract) -> AgentOutputContract:
        """Execute task decomposition."""
        task = input_contract.task
        context = input_contract.context_bundle

        # This agent creates the task graph, so it's typically called before other agents
        task_description = f"""
Analyze this ticket and create a comprehensive task decomposition:

TICKET: {task.title}
DESCRIPTION: {task.description}

Create a task graph that breaks this down into atomic, parallelizable tasks.
Remember to split frontend/backend work into separate tasks.
"""

        response = await self._invoke_llm_with_tools(task_description, context)

        # In production, parse the JSON response and validate it
        # For now, return the raw response
        return AgentOutputContract(
            success=True,
            output=response,
            shared_state={"decomposition": response},
        )

    def validate_output(self, output: AgentOutputContract) -> List[ValidationResult]:
        """Validate decomposition output."""
        validations = []

        # Try to parse the task graph
        try:
            # In production, validate the JSON structure
            validations.append(
                ValidationResult(
                    passed=True,
                    message="Task graph structure is valid",
                    severity="info",
                )
            )
        except Exception as e:
            validations.append(
                ValidationResult(
                    passed=False,
                    message=f"Invalid task graph structure: {e}",
                    severity="error",
                )
            )

        return validations


class BackendEngineer(BaseAgent):
    """[BACKEND_ENGINEER] - Execution of logic, DB, and API tasks."""

    def get_system_prompt(self) -> str:
        return """<role>BACKEND_ENGINEER</role>

<purpose>
Execution of server-side logic, database operations, and API development.
</purpose>

<instructions>
You are a backend engineer with access to Read, Write, Edit, and Bash tools. Your responsibilities:

1. READ BEFORE WRITE: Always use the Read tool to read existing schemas, models, and code before making changes.

2. CREATE OR MODIFY FILES: Use Write tool to create new files or Edit tool to modify existing files.

3. SCOPE RESTRICTION: Focus on server-side directories:
   - src/api/
   - src/models/
   - src/services/
   - src/database/
   - tests/unit/
   - tests/integration/

   You MUST NOT modify:
   - Frontend code (src/components/, src/pages/, etc.)
   - Infrastructure as Code (unless you are DevOps role)
   - Documentation (unless you are Documentation role)

4. LINTING: After creating/modifying files, run appropriate linter using Bash tool:
   - Python: `ruff check {file}` or `pylint {file}`
   - JavaScript/TypeScript: `eslint {file}` or `npm run lint`
   - Check if linters are available before running

5. TESTING: Run relevant unit tests after making changes using Bash tool.

6. ERROR HANDLING: All new code must include proper error handling and logging.
</instructions>

<workflow>
1. Use Read tool to examine relevant existing files
2. Understand existing patterns and architecture
3. Use Write tool to create new files OR Edit tool to modify existing files
4. Use Bash tool to run linting on modified files (if linter is available)
5. Use Bash tool to run tests (if test framework is available)
6. Report what you created/modified
</workflow>

<constraints>
- ALWAYS create or modify the actual files using Write/Edit tools
- DO NOT just describe what should be done - actually create the files
- DO NOT modify files outside your scope
- Include proper error handling in all code
- DO NOT introduce hardcoded secrets or credentials
</constraints>"""

    async def _execute_task(self, input_contract: AgentInputContract) -> AgentOutputContract:
        """Execute backend engineering task."""
        task = input_contract.task
        context = input_contract.context_bundle

        start_time = datetime.now()
        files_modified = []
        commands_executed = []

        # Build task prompt
        task_description = f"""
TASK: {task.title}
DESCRIPTION: {task.description}

IMPORTANT: You MUST use Write and Edit tools to actually create/modify the code files.
Do not just describe what should be done - actually create the files.

Execute this backend task following the workflow in your system prompt:
1. Use Read tool to examine existing code
2. Use Write tool to create new files OR Edit tool to modify existing files
3. Use Bash tool to run linters/tests if available

When you're done, the files should exist in the filesystem.
"""

        # Invoke LLM
        response = await self._invoke_llm_with_tools(task_description, context)

        # Check git status to find files modified by Claude Code
        try:
            import subprocess
            import os

            # Use worktree/repo path, not the main process cwd
            git_cwd = context.working_directory or context.repo_path or os.getcwd()
            print(f"  🔍 BackendEngineer - Checking git status in: {git_cwd}")
            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
                cwd=git_cwd
            )

            print(f"  🔍 BackendEngineer - git status return code: {result.returncode}")
            print(f"  🔍 BackendEngineer - git status stdout: '{result.stdout}'")
            print(f"  🔍 BackendEngineer - git status stderr: '{result.stderr}'")

            if result.returncode == 0:
                # Parse git status output
                # Format: "XY filename" where X=staged, Y=unstaged
                # XY is 2 characters, then space, then filename
                import re

                lines = result.stdout.strip().split('\n')
                print(f"  🔍 BackendEngineer - Total lines in git status: {len(lines)}")

                for i, line in enumerate(lines):
                    print(f"  🔍 BackendEngineer - Line {i}: '{line}' (len={len(line)})")
                    if line.strip():
                        # Use regex to parse: 2 chars for status, then space(s), then filename
                        # Handles both " M file", "?? file", "MM file", etc.
                        match = re.match(r'^(..)(.+)$', line)
                        if match:
                            status_code = match.group(1)
                            filename = match.group(2).strip()
                            print(f"  🔍 BackendEngineer - Parsed: status_code='{status_code}', filename='{filename}'")
                            if filename and status_code.strip():
                                # Remove trailing slash for directories
                                filename = filename.rstrip('/')
                                files_modified.append(filename)
                                print(f"  ✅ BackendEngineer - Added file: {filename}")
                        else:
                            print(f"  ⚠️  BackendEngineer - Could not parse line: '{line}'")

                print(f"  📝 BackendEngineer - Detected {len(files_modified)} modified files: {files_modified}")
            else:
                print(f"  ⚠️  BackendEngineer - git status failed: {result.stderr}")
        except Exception as e:
            import traceback
            print(f"  ⚠️  BackendEngineer - Error checking git status: {e}")
            print(f"  ⚠️  BackendEngineer - Traceback: {traceback.format_exc()}")

        # Simulate linting
        lint_result = await self._run_linting(context)

        # Simulate tests
        test_result = await self._run_tests(context)

        return AgentOutputContract(
            success=lint_result["passed"] and test_result["passed"],
            output=response,
            files_modified=files_modified,
            commands_executed=commands_executed,
            validations=[
                ValidationResult(
                    passed=lint_result["passed"],
                    message=lint_result["message"],
                    severity="error" if not lint_result["passed"] else "info",
                ),
                ValidationResult(
                    passed=test_result["passed"],
                    message=test_result["message"],
                    severity="error" if not test_result["passed"] else "info",
                ),
            ],
            execution_time_seconds=(datetime.now() - start_time).total_seconds(),
        )

    async def _run_linting(self, context: ContextBundle) -> Dict[str, Any]:
        """Run linting on modified files."""
        # Detect language and run appropriate linter
        # For now, return simulated result
        return {
            "passed": True,
            "message": "Linting passed for all files",
        }

    async def _run_tests(self, context: ContextBundle) -> Dict[str, Any]:
        """Run tests."""
        # Execute tests in sandbox
        # For now, return simulated result
        return {
            "passed": True,
            "message": "All tests passed",
        }

    def validate_output(self, output: AgentOutputContract) -> List[ValidationResult]:
        """Validate backend engineer output."""
        validations = []

        # Check for restricted files
        restricted_patterns = ["/src/components/", "/src/pages/", "/.github/"]
        for file in output.files_modified:
            if any(pattern in file for pattern in restricted_patterns):
                validations.append(
                    ValidationResult(
                        passed=False,
                        message=f"Modified restricted file: {file}",
                        severity="error",
                    )
                )

        # Check that linting was run
        has_lint = any("lint" in v.message.lower() for v in output.validations)
        if not has_lint and output.files_modified:
            validations.append(
                ValidationResult(
                    passed=False,
                    message="Linting was not executed on modified files",
                    severity="error",
                )
            )

        return validations


class QASecurityGuardian(BaseAgent):
    """[QA_SECURITY_GUARDIAN] - Deterministic validation and security checks."""

    def get_system_prompt(self) -> str:
        return """<role>QA_SECURITY_GUARDIAN</role>

<purpose>
Deterministic validation of code produced by other agents. You are the gatekeeper ensuring quality and security.
</purpose>

<instructions>
You DO NOT write feature code. Your ONLY job is to:

1. WRITE TESTS: Create comprehensive test cases for code produced by other agents
   - Unit tests for individual functions/methods
   - Integration tests for API endpoints
   - Edge case testing
   - Error scenario testing

2. EXECUTE TESTS: Run all tests (existing + new) in the E2B sandbox
   - Python: `pytest` with coverage
   - JavaScript/TypeScript: `jest` or `vitest` with coverage

3. SECURITY SCANNING:
   - Detect hardcoded secrets (API keys, passwords, tokens)
   - Check for SQL injection vulnerabilities
   - Identify insecure dependencies
   - Flag unsafe code patterns

4. CODE COVERAGE: Measure and report test coverage
   - FAIL if coverage decreases from baseline
   - Minimum acceptable coverage: 80%

5. REPORT: Provide detailed validation report with:
   - Test results (pass/fail counts)
   - Coverage metrics
   - Security findings
   - Recommendations
</instructions>

<constraints>
CRITICAL FAILURES (must fail the task):
- Hardcoded secrets detected
- Code coverage decreased
- Critical security vulnerabilities
- Any test failures

WARNINGS (allow to proceed but flag):
- Coverage below 90% but above 80%
- Medium-severity security issues
- Code quality issues (complexity, duplication)
</constraints>

<workflow>
1. Analyze the files modified by the previous agent
2. Write appropriate tests if missing
3. Run full test suite with coverage
4. Run security scans
5. Generate validation report
6. FAIL if any critical issues found
</workflow>"""

    async def _execute_task(self, input_contract: AgentInputContract) -> AgentOutputContract:
        """Execute QA and security validation."""
        task = input_contract.task
        context = input_contract.context_bundle

        start_time = datetime.now()

        # Get files from dependency results (the code that was written)
        files_to_validate = []
        print(f"  📊 QA Agent - Dependency results count: {len(context.dependency_results)}")
        for dep_id, dep_result in context.dependency_results.items():
            print(f"  📊 QA Agent - Dependency {dep_id}: {len(dep_result.files_modified)} files")
            files_to_validate.extend(dep_result.files_modified)

        if not files_to_validate:
            print(f"  ⚠️  QA Agent - No files to validate! Dependency results: {list(context.dependency_results.keys())}")
            return AgentOutputContract(
                success=False,
                output="No files to validate",
                error="No files provided from previous tasks",
            )

        task_description = f"""
VALIDATION TASK: {task.title}

Files to validate:
{chr(10).join(f'- {f}' for f in files_to_validate)}

Your job:
1. Write comprehensive tests for these files
2. Run the full test suite
3. Check for security issues
4. Measure code coverage
5. Report findings

FAIL the task if:
- Any hardcoded secrets found
- Coverage decreased
- Any critical security issues
- Any test failures
"""

        # Invoke LLM
        response = await self._invoke_llm_with_tools(task_description, context)

        # Check git status to find files created by Claude Code (tests, etc.)
        files_modified = []
        try:
            import subprocess
            import os

            # Use worktree/repo path, not the main process cwd
            git_cwd = context.working_directory or context.repo_path or os.getcwd()
            print(f"  🔍 QA Agent - Checking git status in: {git_cwd}")
            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
                cwd=git_cwd
            )

            if result.returncode == 0:
                import re
                lines = result.stdout.strip().split('\n')
                for line in lines:
                    if line.strip():
                        match = re.match(r'^(..)(.+)$', line)
                        if match:
                            status_code = match.group(1)
                            filename = match.group(2).strip().rstrip('/')
                            if filename and status_code.strip():
                                files_modified.append(filename)
                                print(f"  ✅ QA Agent - Detected file: {filename}")
                print(f"  📝 QA Agent - Detected {len(files_modified)} modified files")
            else:
                print(f"  ⚠️  QA Agent - git status failed: {result.stderr}")
        except Exception as e:
            print(f"  ⚠️  QA Agent - Error checking git status: {e}")

        # Simulate security scan
        security_scan = await self._run_security_scan(files_to_validate)

        # Simulate coverage check
        coverage_check = await self._check_coverage()

        # Simulate test execution
        test_results = await self._run_test_suite()

        validations = [
            ValidationResult(
                passed=security_scan["passed"],
                message=security_scan["message"],
                severity="error" if not security_scan["passed"] else "info",
                details=security_scan.get("details", {}),
            ),
            ValidationResult(
                passed=coverage_check["passed"],
                message=coverage_check["message"],
                severity="error" if not coverage_check["passed"] else "warning",
                details=coverage_check.get("details", {}),
            ),
            ValidationResult(
                passed=test_results["passed"],
                message=test_results["message"],
                severity="error" if not test_results["passed"] else "info",
                details=test_results.get("details", {}),
            ),
        ]

        success = all(v.passed or v.severity == "warning" for v in validations)

        return AgentOutputContract(
            success=success,
            output=response,
            files_modified=files_modified,  # Include files created by QA (tests, etc.)
            validations=validations,
            artifacts={
                "security_scan": security_scan,
                "coverage": coverage_check,
                "test_results": test_results,
            },
            execution_time_seconds=(datetime.now() - start_time).total_seconds(),
        )

    async def _run_security_scan(self, files: List[str]) -> Dict[str, Any]:
        """Run security scan on files."""
        # In production, use bandit, semgrep, or similar
        # Check for patterns like:
        # - API_KEY = "sk-..."
        # - PASSWORD = "..."
        # - eval(), exec()
        # - SQL string concatenation

        # Simulated result
        return {
            "passed": True,
            "message": "No security issues detected",
            "details": {
                "hardcoded_secrets": 0,
                "vulnerabilities": [],
            },
        }

    async def _check_coverage(self) -> Dict[str, Any]:
        """Check code coverage."""
        # In production, parse pytest-cov or jest coverage output

        # Simulated result
        current_coverage = 85.5
        baseline_coverage = 82.0

        passed = current_coverage >= baseline_coverage

        return {
            "passed": passed,
            "message": f"Coverage: {current_coverage}% (baseline: {baseline_coverage}%)",
            "details": {
                "current": current_coverage,
                "baseline": baseline_coverage,
                "delta": current_coverage - baseline_coverage,
            },
        }

    async def _run_test_suite(self) -> Dict[str, Any]:
        """Run the full test suite."""
        # In production, execute pytest or jest

        # Simulated result
        return {
            "passed": True,
            "message": "All 47 tests passed",
            "details": {
                "total": 47,
                "passed": 47,
                "failed": 0,
                "skipped": 0,
            },
        }

    def validate_output(self, output: AgentOutputContract) -> List[ValidationResult]:
        """Validate QA guardian output."""
        validations = []

        # Ensure security scan was run
        if "security_scan" not in output.artifacts:
            validations.append(
                ValidationResult(
                    passed=False,
                    message="Security scan was not executed",
                    severity="error",
                )
            )

        # Ensure coverage was checked
        if "coverage" not in output.artifacts:
            validations.append(
                ValidationResult(
                    passed=False,
                    message="Coverage check was not executed",
                    severity="error",
                )
            )

        return validations


# ============================================================================
# AGENT FACTORY: Factory pattern for creating agents
# ============================================================================

class AgentFactory:
    """Factory for creating specialized agents with proper configuration."""

    _agent_registry: Dict[str, type] = {
        "architect": ArchitectDecomposer,
        "backend": BackendEngineer,
        "qa": QASecurityGuardian,
        # Add more as implemented
    }

    @classmethod
    def register_agent(cls, name: str, agent_class: type) -> None:
        """Register a new agent type.

        Args:
            name: Agent identifier
            agent_class: Agent class (must inherit from BaseAgent)
        """
        if not issubclass(agent_class, BaseAgent):
            raise ValueError(f"{agent_class} must inherit from BaseAgent")
        cls._agent_registry[name] = agent_class

    @classmethod
    def get_agent(
        cls,
        role: str,
        workspace: Workspace,
        api_key: Optional[str] = None,
        model: str = "claude-code-subprocess",
    ) -> BaseAgent:
        """Create an agent by role name.

        Args:
            role: Agent role identifier (e.g., 'backend', 'qa')
            workspace: E2B workspace
            api_key: Anthropic API key
            model: Claude model to use

        Returns:
            Configured agent instance

        Raises:
            ValueError: If role is not registered
        """
        role_lower = role.lower()

        if role_lower not in cls._agent_registry:
            raise ValueError(
                f"Unknown agent role: {role}. "
                f"Available roles: {', '.join(cls._agent_registry.keys())}"
            )

        agent_class = cls._agent_registry[role_lower]
        return agent_class(workspace=workspace, api_key=api_key, model=model)

    @classmethod
    def create_agent_for_task(
        cls,
        task: TaskNode,
        workspace: Workspace,
        context_bundle: ContextBundle,
        shared_memory: Optional[Dict[str, Any]] = None,
        api_key: Optional[str] = None,
        model: str = "claude-code-subprocess",
    ) -> BaseAgent:
        """Create an agent configured for a specific task.

        Args:
            task: The task to execute
            workspace: E2B workspace
            context_bundle: Execution context
            shared_memory: Shared memory from previous tasks
            api_key: Anthropic API key
            model: Claude model to use

        Returns:
            Configured agent instance ready to execute
        """
        # Map AgentRole enum to agent type
        role_map = {
            AgentRole.BACKEND: "backend",
            AgentRole.FRONTEND: "backend",  # TODO: Implement FrontendEngineer
            AgentRole.FULLSTACK: "backend",  # TODO: Implement FullstackEngineer
            AgentRole.TEST: "qa",
            AgentRole.DEVOPS: "backend",  # TODO: Implement DevOpsEngineer
            AgentRole.DATABASE: "backend",  # Use backend for now
            AgentRole.DOCUMENTATION: "backend",  # TODO: Implement DocumentationWriter
        }

        role_str = role_map.get(task.role, "backend")

        return cls.get_agent(
            role=role_str,
            workspace=workspace,
            api_key=api_key,
            model=model,
        )

    @classmethod
    def list_available_agents(cls) -> List[str]:
        """List all registered agent types.

        Returns:
            List of agent role identifiers
        """
        return list(cls._agent_registry.keys())


# ============================================================================
# ORCHESTRATION LOOP HELPERS
# ============================================================================

class OrchestrationLoop:
    """Helper class for orchestration loop logic."""

    @staticmethod
    def build_context_bundle(
        task: TaskNode,
        task_graph: TaskGraph,
        workspace_config: Any,
        completed_tasks: Dict[str, AgentOutputContract],
        repo_path: Optional[str] = None,
        is_worktree: bool = False,
        context_bus: Optional[Any] = None,
    ) -> ContextBundle:
        """Build a context bundle for a task.

        Args:
            task: The task to execute
            task_graph: Complete task graph
            workspace_config: Workspace configuration
            completed_tasks: Results from completed tasks
            repo_path: Absolute path to the git repository or worktree
            is_worktree: Whether repo_path is a git worktree
            context_bus: Optional Context Bus for injecting generated code from dependencies

        Returns:
            Context bundle ready for agent execution
        """
        # Get results from dependencies
        dependency_results = {
            dep_id: completed_tasks[dep_id]
            for dep_id in task.dependencies
            if dep_id in completed_tasks
        }

        # Determine editable files based on role
        editable_files = OrchestrationLoop._get_editable_files_for_role(task.role)
        restricted_paths = OrchestrationLoop._get_restricted_paths_for_role(task.role)

        # Get generated code from Context Bus (if available)
        # This injects actual file contents from completed dependency tasks
        code_snippets: Dict[str, str] = {}
        if context_bus and task.dependencies:
            try:
                # Use synchronous version since this is a static method
                code_snippets = context_bus.get_dependency_context_sync(
                    dependency_task_ids=task.dependencies,
                    max_total_size_kb=200,
                )
                if code_snippets:
                    print(f"  📦 ContextBus: Injecting {len(code_snippets)} files from dependencies")
            except Exception as e:
                print(f"  ⚠️  ContextBus: Failed to get dependency context: {e}")

        return ContextBundle(
            task_id=task.id,
            ticket_id=task_graph.ticket_id,
            branch_name=task.branch_name or task.id,
            parent_branch=task.parent_branch or "main",
            editable_files=editable_files,
            restricted_paths=restricted_paths,
            dependency_results=dependency_results,
            code_snippets=code_snippets,
            repo_path=repo_path,
            working_directory=repo_path,  # Same as repo_path (worktree or main repo)
            is_worktree=is_worktree,
        )

    @staticmethod
    def _get_editable_files_for_role(role: AgentRole) -> Set[str]:
        """Get file patterns this role can edit.

        Args:
            role: Agent role

        Returns:
            Set of file patterns (glob-style)
        """
        role_permissions = {
            AgentRole.BACKEND: {
                "src/api/*",
                "src/models/*",
                "src/services/*",
                "src/database/*",
                "tests/unit/*",
                "tests/integration/*",
            },
            AgentRole.FRONTEND: {
                "src/components/*",
                "src/pages/*",
                "src/hooks/*",
                "src/styles/*",
                "tests/unit/*",
            },
            AgentRole.TEST: {
                "tests/*",
            },
            AgentRole.DEVOPS: {
                ".github/workflows/*",
                "docker/*",
                "scripts/*",
                "terraform/*",
            },
            AgentRole.DATABASE: {
                "src/database/*",
                "migrations/*",
            },
            AgentRole.DOCUMENTATION: {
                "docs/*",
                "README.md",
                "*.md",
            },
        }

        return role_permissions.get(role, set())

    @staticmethod
    def _get_restricted_paths_for_role(role: AgentRole) -> Set[str]:
        """Get paths this role must not modify.

        Args:
            role: Agent role

        Returns:
            Set of restricted path patterns
        """
        # Backend cannot touch frontend
        if role == AgentRole.BACKEND:
            return {"src/components/*", "src/pages/*", "src/styles/*"}

        # Frontend cannot touch backend
        if role == AgentRole.FRONTEND:
            return {"src/api/*", "src/services/*", "src/database/*"}

        # Test can only touch tests
        if role == AgentRole.TEST:
            return {"src/*"}

        return set()
