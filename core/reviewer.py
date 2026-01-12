"""Self-Healing Reviewer Agent for Aether.

This module implements the core self-healing logic:
- Analyzes failed task outputs
- Extracts error context and tracebacks
- Generates remediation plans
- Creates FixTask nodes to be re-executed

Different from workers/reviewer_agent.py which does quality checks,
this Reviewer focuses on error recovery and self-healing.
"""

import re
import traceback
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass

from aether.core.models import TaskNode, AgentRole, TaskStatus
from aether.workers.agent_factory import AgentOutputContract


@dataclass
class ErrorContext:
    """Extracted error context from a failed task."""

    error_type: str  # Exception type (SyntaxError, ImportError, etc.)
    error_message: str  # Error message
    traceback: str  # Full traceback
    file_path: Optional[str]  # File where error occurred
    line_number: Optional[int]  # Line number of error
    code_snippet: Optional[str]  # Code around the error
    test_output: Optional[str]  # Test failure output if applicable


@dataclass
class RemediationPlan:
    """Plan for fixing a failed task."""

    strategy: str  # High-level strategy (e.g., "Fix syntax error", "Add missing import")
    steps: List[str]  # Specific steps to take
    files_to_modify: List[str]  # Files that need changes
    estimated_difficulty: str  # "trivial", "moderate", "complex"
    confidence: float  # 0.0 to 1.0


@dataclass
class FixTask:
    """A task generated to fix a failed task."""

    task_id: str  # New task ID (e.g., "fix_task_001_retry_1")
    original_task_id: str  # ID of the failed task
    retry_count: int  # Which retry attempt this is
    error_context: ErrorContext
    remediation_plan: RemediationPlan
    task_node: TaskNode  # The actual task node to execute


class SelfHealingReviewer:
    """Reviewer agent that analyzes failures and generates fix tasks.

    This is the core of Aether's self-healing capability. When a task fails,
    this reviewer analyzes the error, understands what went wrong, and
    creates a new task specifically designed to fix the issue.
    """

    def __init__(self, max_retry_count: int = 2):
        """Initialize the self-healing reviewer.

        Args:
            max_retry_count: Maximum number of retry attempts per task
        """
        self.max_retry_count = max_retry_count
        self.retry_history: Dict[str, int] = {}  # task_id -> retry_count

    def can_retry(self, task_id: str) -> bool:
        """Check if a task can be retried.

        Args:
            task_id: Task ID to check

        Returns:
            True if retry count is below max
        """
        current_count = self.retry_history.get(task_id, 0)
        return current_count < self.max_retry_count

    def analyze_failure(
        self,
        task: TaskNode,
        output: AgentOutputContract,
    ) -> Optional[ErrorContext]:
        """Analyze a failed task output and extract error context.

        Args:
            task: The failed task
            output: The output contract with error information

        Returns:
            ErrorContext if error can be analyzed, None if not recoverable
        """
        if output.success:
            return None  # Not a failure

        if not output.error:
            # No error information available
            return ErrorContext(
                error_type="UnknownError",
                error_message="Task failed without error message",
                traceback="",
                file_path=None,
                line_number=None,
                code_snippet=None,
                test_output=None,
            )

        # Parse the error message
        error_type, error_message, file_path, line_number = self._parse_error(output.error)

        # Extract traceback if present
        traceback_str = self._extract_traceback(output.error)

        # Get test output if this was a test failure
        test_output = self._extract_test_output(output.output)

        # Try to get code snippet around the error
        code_snippet = None
        if file_path and line_number:
            code_snippet = self._extract_code_snippet(
                file_path,
                line_number,
                output.files_modified,
            )

        return ErrorContext(
            error_type=error_type,
            error_message=error_message,
            traceback=traceback_str,
            file_path=file_path,
            line_number=line_number,
            code_snippet=code_snippet,
            test_output=test_output,
        )

    def _parse_error(self, error_text: str) -> tuple:
        """Parse error text to extract type, message, file, and line.

        Args:
            error_text: Error text from output

        Returns:
            Tuple of (error_type, error_message, file_path, line_number)
        """
        # Try to match Python traceback format
        # Example: "SyntaxError: invalid syntax (file.py, line 42)"
        python_pattern = r'(\w+Error):\s*(.+?)(?:\s*\((.+?),\s*line\s*(\d+)\))?'
        match = re.search(python_pattern, error_text)

        if match:
            error_type = match.group(1)
            error_message = match.group(2).strip()
            file_path = match.group(3) if match.group(3) else None
            line_number = int(match.group(4)) if match.group(4) else None
            return error_type, error_message, file_path, line_number

        # Try to match generic error format
        # Example: "File 'test.py', line 15: NameError: name 'foo' is not defined"
        generic_pattern = r"File\s+'([^']+)',\s+line\s+(\d+):\s*(\w+):\s*(.+)"
        match = re.search(generic_pattern, error_text)

        if match:
            file_path = match.group(1)
            line_number = int(match.group(2))
            error_type = match.group(3)
            error_message = match.group(4).strip()
            return error_type, error_message, file_path, line_number

        # Fallback: just extract error type if possible
        error_type_match = re.search(r'(\w+Error):', error_text)
        error_type = error_type_match.group(1) if error_type_match else "GenericError"

        return error_type, error_text, None, None

    def _extract_traceback(self, error_text: str) -> str:
        """Extract full traceback from error text.

        Args:
            error_text: Error text potentially containing traceback

        Returns:
            Traceback string
        """
        # Look for "Traceback (most recent call last):"
        if "Traceback (most recent call last):" in error_text:
            start = error_text.index("Traceback (most recent call last):")
            return error_text[start:]

        # Otherwise return the full error text
        return error_text

    def _extract_test_output(self, output_text: str) -> Optional[str]:
        """Extract test failure output.

        Args:
            output_text: Task output text

        Returns:
            Test failure section if present
        """
        # Look for pytest output
        if "FAILED" in output_text or "ERROR" in output_text:
            # Extract the section with failures
            lines = output_text.split('\n')
            failure_lines = []
            in_failure = False

            for line in lines:
                if "FAILED" in line or "ERROR" in line or "=" in line:
                    in_failure = True
                if in_failure:
                    failure_lines.append(line)
                if "short test summary" in line.lower():
                    break

            return '\n'.join(failure_lines) if failure_lines else None

        return None

    def _extract_code_snippet(
        self,
        file_path: str,
        line_number: int,
        files_modified: List[str],
    ) -> Optional[str]:
        """Extract code snippet around the error line.

        Args:
            file_path: Path to file with error
            line_number: Line number of error
            files_modified: List of files that were modified

        Returns:
            Code snippet (5 lines around error)
        """
        # This is a placeholder - in real implementation,
        # we'd read from the workspace/sandbox
        # For now, just return a marker
        return f"[Code snippet from {file_path}:{line_number}]"

    def generate_remediation_plan(
        self,
        task: TaskNode,
        error_context: ErrorContext,
    ) -> RemediationPlan:
        """Generate a plan to fix the error.

        Args:
            task: The failed task
            error_context: Analyzed error context

        Returns:
            RemediationPlan with steps to fix the issue
        """
        strategy = self._determine_strategy(error_context)
        steps = self._generate_fix_steps(error_context, strategy)
        files = self._identify_files_to_modify(error_context, task)
        difficulty = self._estimate_difficulty(error_context)
        confidence = self._estimate_confidence(error_context)

        return RemediationPlan(
            strategy=strategy,
            steps=steps,
            files_to_modify=files,
            estimated_difficulty=difficulty,
            confidence=confidence,
        )

    def _determine_strategy(self, error_context: ErrorContext) -> str:
        """Determine the high-level fix strategy.

        Args:
            error_context: Error context

        Returns:
            Strategy description
        """
        error_type = error_context.error_type

        # Common error patterns and their strategies
        if "SyntaxError" in error_type:
            return "Fix syntax error in code"
        elif "ImportError" in error_type or "ModuleNotFoundError" in error_type:
            return "Add missing import or install dependency"
        elif "NameError" in error_type:
            return "Define missing variable or fix typo"
        elif "AttributeError" in error_type:
            return "Fix attribute access or add missing method"
        elif "TypeError" in error_type:
            return "Fix type mismatch or incorrect function signature"
        elif "IndentationError" in error_type:
            return "Fix indentation in Python code"
        elif "AssertionError" in error_type:
            return "Fix test assertion or update test expectations"
        else:
            return f"Fix {error_type}"

    def _generate_fix_steps(
        self,
        error_context: ErrorContext,
        strategy: str,
    ) -> List[str]:
        """Generate specific steps to implement the strategy.

        Args:
            error_context: Error context
            strategy: Fix strategy

        Returns:
            List of actionable steps
        """
        steps = []

        # Add context gathering step
        if error_context.file_path:
            steps.append(f"Read the file {error_context.file_path}")
            if error_context.line_number:
                steps.append(f"Navigate to line {error_context.line_number}")

        # Add strategy-specific steps
        if "syntax error" in strategy.lower():
            steps.append("Identify the syntax error")
            steps.append("Correct the syntax according to language rules")
            steps.append("Run linter to verify fix")

        elif "import" in strategy.lower():
            steps.append("Identify the missing module or class")
            steps.append("Add the correct import statement")
            steps.append("Verify the module is available")

        elif "variable" in strategy.lower() or "NameError" in error_context.error_type:
            steps.append("Check for typos in variable names")
            steps.append("Add variable definition if missing")
            steps.append("Verify variable scope")

        elif "test" in strategy.lower() or "AssertionError" in error_context.error_type:
            steps.append("Understand the test expectation")
            steps.append("Fix the implementation to match expected behavior")
            steps.append("Re-run tests to verify")

        else:
            # Generic steps
            steps.append("Analyze the error message and traceback")
            steps.append("Identify the root cause")
            steps.append("Implement the fix")
            steps.append("Verify the fix resolves the error")

        # Always add verification step
        steps.append("Run all tests to ensure no regressions")

        return steps

    def _identify_files_to_modify(
        self,
        error_context: ErrorContext,
        task: TaskNode,
    ) -> List[str]:
        """Identify which files need to be modified.

        Args:
            error_context: Error context
            task: The task

        Returns:
            List of file paths
        """
        files = []

        # Add the file where the error occurred
        if error_context.file_path:
            files.append(error_context.file_path)

        # For test errors, might need to modify both test and implementation
        if error_context.test_output:
            # Extract test file from output if possible
            test_match = re.search(r'(test_\w+\.py)', error_context.test_output or '')
            if test_match:
                test_file = test_match.group(1)
                if test_file not in files:
                    files.append(test_file)

        return files if files else ["[files to be determined]"]

    def _estimate_difficulty(self, error_context: ErrorContext) -> str:
        """Estimate the difficulty of fixing the error.

        Args:
            error_context: Error context

        Returns:
            "trivial", "moderate", or "complex"
        """
        error_type = error_context.error_type

        # Trivial errors (syntax, indentation, simple typos)
        trivial_errors = {
            "SyntaxError", "IndentationError", "TabError",
            "NameError",  # Often just typos
        }

        if error_type in trivial_errors:
            return "trivial"

        # Complex errors (type mismatches, logic errors)
        complex_errors = {
            "AssertionError",  # Requires logic changes
            "ValueError", "TypeError",  # May require refactoring
        }

        if error_type in complex_errors:
            return "complex"

        # Default to moderate
        return "moderate"

    def _estimate_confidence(self, error_context: ErrorContext) -> float:
        """Estimate confidence in being able to fix the error.

        Args:
            error_context: Error context

        Returns:
            Confidence score 0.0 to 1.0
        """
        confidence = 0.5  # Base confidence

        # Higher confidence if we have good context
        if error_context.file_path:
            confidence += 0.2
        if error_context.line_number:
            confidence += 0.1
        if error_context.code_snippet:
            confidence += 0.1

        # Adjust based on error type
        high_confidence_errors = {"SyntaxError", "IndentationError", "ImportError"}
        if error_context.error_type in high_confidence_errors:
            confidence += 0.1

        return min(confidence, 1.0)

    def create_fix_task(
        self,
        original_task: TaskNode,
        error_context: ErrorContext,
        remediation_plan: RemediationPlan,
    ) -> FixTask:
        """Create a FixTask to remediate a failed task.

        Args:
            original_task: The task that failed
            error_context: Analyzed error context
            remediation_plan: Plan for fixing

        Returns:
            FixTask ready to be executed
        """
        # Increment retry count
        current_retry = self.retry_history.get(original_task.id, 0)
        self.retry_history[original_task.id] = current_retry + 1

        # Generate fix task ID
        fix_task_id = f"fix_{original_task.id}_retry_{current_retry + 1}"

        # Create task node with enhanced description
        fix_description = self._build_fix_description(
            original_task,
            error_context,
            remediation_plan,
        )

        fix_task_node = TaskNode(
            id=fix_task_id,
            title=f"Fix: {original_task.title}",
            description=fix_description,
            role=original_task.role,  # Same role as original
            dependencies=original_task.dependencies,  # Same dependencies
            branch_name=original_task.branch_name,  # Same branch (will update existing)
            parent_branch=original_task.parent_branch,
            status=TaskStatus.PENDING,
        )

        return FixTask(
            task_id=fix_task_id,
            original_task_id=original_task.id,
            retry_count=current_retry + 1,
            error_context=error_context,
            remediation_plan=remediation_plan,
            task_node=fix_task_node,
        )

    def _build_fix_description(
        self,
        original_task: TaskNode,
        error_context: ErrorContext,
        remediation_plan: RemediationPlan,
    ) -> str:
        """Build a detailed description for the fix task.

        Args:
            original_task: Original task
            error_context: Error context
            remediation_plan: Remediation plan

        Returns:
            Detailed fix description
        """
        description = f"""## Self-Healing Fix Task (Retry {self.retry_history.get(original_task.id, 0) + 1}/{self.max_retry_count})

### Original Task
{original_task.description}

### Error Encountered
**Type**: {error_context.error_type}
**Message**: {error_context.error_message}

**Location**: {error_context.file_path}:{error_context.line_number if error_context.line_number else 'unknown'}

### Error Context
```
{error_context.traceback[:500] if error_context.traceback else 'No traceback available'}
```

### Remediation Strategy
{remediation_plan.strategy}

### Steps to Fix
"""
        for i, step in enumerate(remediation_plan.steps, 1):
            description += f"{i}. {step}\n"

        description += f"""
### Files to Modify
{', '.join(remediation_plan.files_to_modify)}

### Difficulty: {remediation_plan.estimated_difficulty} (Confidence: {remediation_plan.confidence:.0%})

**IMPORTANT**: This is a fix task. Focus on resolving the specific error mentioned above.
Do not add new features or make unrelated changes.
"""

        return description

    def should_give_up(self, task_id: str) -> bool:
        """Determine if we should give up on fixing a task.

        Args:
            task_id: Task ID to check

        Returns:
            True if max retries exceeded
        """
        return not self.can_retry(task_id)

    def get_retry_count(self, task_id: str) -> int:
        """Get current retry count for a task.

        Args:
            task_id: Task ID

        Returns:
            Current retry count
        """
        return self.retry_history.get(task_id, 0)

    def reset_retry_count(self, task_id: str) -> None:
        """Reset retry count for a task.

        Args:
            task_id: Task ID to reset
        """
        if task_id in self.retry_history:
            del self.retry_history[task_id]
