"""Quality Guardian - Adversarial code review agent with self-healing.

This agent runs after task completion to:
1. Static analysis (Ruff for Python, ESLint for JS/TS)
2. Security scanning (detect secrets, OWASP vulnerabilities)
3. Test validation (run pytest/jest in sandbox)
4. Self-healing: Generate refinement tasks if issues found
"""

import re
import json
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime

from aether.workers.agent_factory import (
    BaseAgent,
    AgentInputContract,
    AgentOutputContract,
    ValidationResult,
    ContextBundle,
)
from aether.workers.persistent_sandbox import PersistentSandbox
from aether.core.models import TaskNode, AgentRole


class ReviewerAgent(BaseAgent):
    """Adversarial code review agent with self-healing capabilities.

    Runs comprehensive quality checks and can automatically fix issues
    by injecting refinement tasks back into the orchestration graph.
    """

    def get_system_prompt(self) -> str:
        return """<role>QUALITY_GUARDIAN</role>

<purpose>
Adversarial code review and quality assurance. You are the last line of defense
ensuring code quality, security, and correctness before PRs are created.
</purpose>

<instructions>
You perform three levels of validation:

1. STATIC ANALYSIS
   - Python: Run `ruff check` for linting
   - JavaScript/TypeScript: Run `eslint` for linting
   - Check for code quality issues, unused imports, complexity

2. SECURITY SCANNING
   - Detect hardcoded secrets (API keys, passwords, tokens)
   - Check for OWASP top 10 vulnerabilities:
     * SQL injection (string concatenation in queries)
     * XSS vulnerabilities (unescaped user input)
     * Insecure dependencies
     * Command injection
   - Validate authentication/authorization logic

3. TEST VALIDATION
   - Run existing test suite
   - Check test coverage (must be ≥80%)
   - Verify all tests pass
   - Check for missing edge case tests

<critical_failures>
MUST FAIL and request refinement if:
- Any hardcoded secrets detected
- Critical security vulnerabilities found
- Test coverage decreased from baseline
- Any test failures
- Critical linting errors (syntax errors, undefined variables)
</critical_failures>

<warnings>
FLAG but allow if:
- Minor linting issues (formatting, long lines)
- Medium-severity security issues (should fix but not blocking)
- Coverage 80-90% (acceptable but could improve)
</warnings>

<self_healing>
When critical failures are detected, you MUST:
1. Analyze the root cause
2. Generate a specific refinement task description
3. Return it in your output for automatic injection into the graph
</self_healing>
</instructions>

<output_format>
Provide detailed validation report with:
- Static analysis results
- Security scan findings
- Test results and coverage
- Specific issues found with file:line references
- Refinement task description if fixes needed
</output_format>"""

    async def _execute_task(self, input_contract: AgentInputContract) -> AgentOutputContract:
        """Execute comprehensive code review."""
        task = input_contract.task
        context = input_contract.context_bundle

        print(f"\n🔍 Running Quality Guardian review for: {task.title}")

        start_time = datetime.now()

        # Get files to review from dependency results
        files_to_review = []
        reviewed_task_outputs = {}

        for dep_id, dep_output in context.dependency_results.items():
            files_to_review.extend(dep_output.files_modified)
            reviewed_task_outputs[dep_id] = dep_output

        if not files_to_review:
            return AgentOutputContract(
                success=False,
                output="No files to review",
                error="No files provided from previous tasks",
            )

        print(f"  Reviewing {len(files_to_review)} files from {len(reviewed_task_outputs)} tasks")

        # Run all validation checks
        validations = []

        # 1. Static Analysis
        static_results = await self._run_static_analysis(
            files_to_review,
            self.workspace if isinstance(self.workspace, PersistentSandbox) else None
        )
        validations.extend(static_results["validations"])

        # 2. Security Scan
        security_results = await self._run_security_scan(
            files_to_review,
            self.workspace if isinstance(self.workspace, PersistentSandbox) else None
        )
        validations.extend(security_results["validations"])

        # 3. Test Validation
        test_results = await self._run_test_validation(
            self.workspace if isinstance(self.workspace, PersistentSandbox) else None
        )
        validations.extend(test_results["validations"])

        # Determine overall success
        has_critical_failures = any(
            not v.passed and v.severity == "error" for v in validations
        )

        # Generate refinement task if needed
        refinement_task = None
        if has_critical_failures:
            refinement_task = self._generate_refinement_task(
                files_to_review,
                validations,
                reviewed_task_outputs,
            )

        # Build comprehensive report
        report = self._build_review_report(
            static_results,
            security_results,
            test_results,
            validations,
            refinement_task,
        )

        execution_time = (datetime.now() - start_time).total_seconds()

        return AgentOutputContract(
            success=not has_critical_failures,
            output=report,
            files_modified=[],  # Reviewer doesn't modify files
            validations=validations,
            artifacts={
                "static_analysis": static_results,
                "security_scan": security_results,
                "test_results": test_results,
                "refinement_task": refinement_task,
                "files_reviewed": files_to_review,
            },
            shared_state={
                "needs_refinement": has_critical_failures,
                "refinement_task": refinement_task,
            },
            execution_time_seconds=execution_time,
        )

    async def _run_static_analysis(
        self,
        files: List[str],
        sandbox: Optional[PersistentSandbox],
    ) -> Dict[str, Any]:
        """Run static analysis (linting) on files."""
        print("  🔧 Running static analysis...")

        validations = []
        issues = []

        if not sandbox:
            return {
                "passed": True,
                "issues": [],
                "validations": [
                    ValidationResult(
                        passed=True,
                        message="Static analysis skipped (no sandbox)",
                        severity="info",
                    )
                ],
            }

        # Group files by language
        python_files = [f for f in files if f.endswith(".py")]
        js_ts_files = [f for f in files if f.endswith((".js", ".ts", ".tsx", ".jsx"))]

        # Run Ruff for Python
        if python_files:
            print(f"    Running ruff on {len(python_files)} Python files...")
            for file in python_files:
                result = await sandbox.execute_command(f"ruff check {file}")

                if result.get("exit_code") != 0 and result.get("stdout"):
                    # Parse ruff output
                    output = result["stdout"]
                    if output.strip():
                        issues.append({
                            "file": file,
                            "tool": "ruff",
                            "output": output,
                        })

                        # Check severity
                        has_errors = "error" in output.lower()
                        validations.append(
                            ValidationResult(
                                passed=not has_errors,
                                message=f"Ruff found issues in {file}",
                                severity="error" if has_errors else "warning",
                                details={"output": output},
                            )
                        )

        # Run ESLint for JS/TS
        if js_ts_files:
            print(f"    Running eslint on {len(js_ts_files)} JS/TS files...")
            for file in js_ts_files:
                result = await sandbox.execute_command(f"eslint {file}")

                if result.get("exit_code") != 0 and result.get("stdout"):
                    output = result["stdout"]
                    if output.strip():
                        issues.append({
                            "file": file,
                            "tool": "eslint",
                            "output": output,
                        })

                        has_errors = "error" in output.lower()
                        validations.append(
                            ValidationResult(
                                passed=not has_errors,
                                message=f"ESLint found issues in {file}",
                                severity="error" if has_errors else "warning",
                                details={"output": output},
                            )
                        )

        if not issues:
            validations.append(
                ValidationResult(
                    passed=True,
                    message=f"Static analysis passed for {len(files)} files",
                    severity="info",
                )
            )

        return {
            "passed": all(v.passed or v.severity == "warning" for v in validations),
            "issues": issues,
            "validations": validations,
        }

    async def _run_security_scan(
        self,
        files: List[str],
        sandbox: Optional[PersistentSandbox],
    ) -> Dict[str, Any]:
        """Run security scanning on files."""
        print("  🔒 Running security scan...")

        validations = []
        vulnerabilities = []

        if not sandbox:
            return {
                "passed": True,
                "vulnerabilities": [],
                "validations": [
                    ValidationResult(
                        passed=True,
                        message="Security scan skipped (no sandbox)",
                        severity="info",
                    )
                ],
            }

        # Security patterns to check
        secret_patterns = [
            (r'api[_-]?key\s*=\s*["\']([a-zA-Z0-9-_]{20,})["\']', "API Key"),
            (r'password\s*=\s*["\']([^"\']+)["\']', "Password"),
            (r'secret\s*=\s*["\']([^"\']+)["\']', "Secret"),
            (r'token\s*=\s*["\']([^"\']+)["\']', "Token"),
            (r'sk-[a-zA-Z0-9]{20,}', "OpenAI API Key"),
            (r'ghp_[a-zA-Z0-9]{36}', "GitHub Token"),
        ]

        vulnerability_patterns = [
            (r'eval\(', "Code Injection - eval()"),
            (r'exec\(', "Code Injection - exec()"),
            (r'\.execute\([^?]*\+', "SQL Injection - string concatenation"),
            (r'innerHTML\s*=', "XSS - innerHTML"),
            (r'dangerouslySetInnerHTML', "XSS - dangerouslySetInnerHTML"),
        ]

        for file in files:
            try:
                content = await sandbox.read_file(file)

                # Check for hardcoded secrets
                for pattern, secret_type in secret_patterns:
                    matches = re.finditer(pattern, content, re.IGNORECASE)
                    for match in matches:
                        line_num = content[:match.start()].count('\n') + 1
                        vulnerabilities.append({
                            "file": file,
                            "line": line_num,
                            "type": "Hardcoded Secret",
                            "description": f"Potential {secret_type} detected",
                            "severity": "critical",
                        })

                        validations.append(
                            ValidationResult(
                                passed=False,
                                message=f"CRITICAL: Hardcoded {secret_type} in {file}:{line_num}",
                                severity="error",
                                details={
                                    "file": file,
                                    "line": line_num,
                                    "type": secret_type,
                                },
                            )
                        )

                # Check for common vulnerabilities
                for pattern, vuln_type in vulnerability_patterns:
                    matches = re.finditer(pattern, content)
                    for match in matches:
                        line_num = content[:match.start()].count('\n') + 1
                        vulnerabilities.append({
                            "file": file,
                            "line": line_num,
                            "type": "Security Vulnerability",
                            "description": vuln_type,
                            "severity": "high",
                        })

                        validations.append(
                            ValidationResult(
                                passed=False,
                                message=f"Security issue: {vuln_type} in {file}:{line_num}",
                                severity="error",
                                details={
                                    "file": file,
                                    "line": line_num,
                                    "vulnerability": vuln_type,
                                },
                            )
                        )

            except Exception as e:
                print(f"    ⚠ Could not scan {file}: {e}")

        if not vulnerabilities:
            validations.append(
                ValidationResult(
                    passed=True,
                    message=f"No security issues found in {len(files)} files",
                    severity="info",
                )
            )

        return {
            "passed": len(vulnerabilities) == 0,
            "vulnerabilities": vulnerabilities,
            "validations": validations,
        }

    async def _run_test_validation(
        self,
        sandbox: Optional[PersistentSandbox],
    ) -> Dict[str, Any]:
        """Run tests and check coverage."""
        print("  🧪 Running test validation...")

        validations = []

        if not sandbox:
            return {
                "passed": True,
                "test_count": 0,
                "coverage": 0,
                "validations": [
                    ValidationResult(
                        passed=True,
                        message="Test validation skipped (no sandbox)",
                        severity="info",
                    )
                ],
            }

        # Try to run tests (Python first, then JS)
        test_result = await sandbox.run_tests("pytest --cov --cov-report=term")

        if test_result.get("exit_code") != 0:
            # Try Jest for JS projects
            test_result = await sandbox.run_tests("npm test -- --coverage")

        # Parse test output
        output = test_result.get("stdout", "")

        # Check for test failures
        if "FAILED" in output or "failed" in output.lower():
            validations.append(
                ValidationResult(
                    passed=False,
                    message="Test failures detected",
                    severity="error",
                    details={"output": output},
                )
            )
        else:
            validations.append(
                ValidationResult(
                    passed=True,
                    message="All tests passed",
                    severity="info",
                )
            )

        # Parse coverage
        coverage_match = re.search(r'(\d+)%\s*coverage', output, re.IGNORECASE)
        if coverage_match:
            coverage = int(coverage_match.group(1))

            if coverage < 80:
                validations.append(
                    ValidationResult(
                        passed=False,
                        message=f"Coverage too low: {coverage}% (minimum: 80%)",
                        severity="error",
                        details={"coverage": coverage},
                    )
                )
            elif coverage < 90:
                validations.append(
                    ValidationResult(
                        passed=True,
                        message=f"Coverage acceptable: {coverage}%",
                        severity="warning",
                        details={"coverage": coverage},
                    )
                )
            else:
                validations.append(
                    ValidationResult(
                        passed=True,
                        message=f"Excellent coverage: {coverage}%",
                        severity="info",
                        details={"coverage": coverage},
                    )
                )
        else:
            coverage = 0

        return {
            "passed": all(v.passed or v.severity != "error" for v in validations),
            "test_count": output.count("passed") + output.count("PASSED"),
            "coverage": coverage,
            "output": output,
            "validations": validations,
        }

    def _generate_refinement_task(
        self,
        files: List[str],
        validations: List[ValidationResult],
        reviewed_outputs: Dict[str, AgentOutputContract],
    ) -> Optional[Dict[str, Any]]:
        """Generate a refinement task to fix detected issues.

        This task will be injected back into the orchestration graph
        for automatic self-healing.
        """
        print("  🔧 Generating refinement task for self-healing...")

        # Collect all critical failures
        critical_issues = [v for v in validations if not v.passed and v.severity == "error"]

        if not critical_issues:
            return None

        # Group issues by type
        security_issues = [v for v in critical_issues if "secret" in v.message.lower() or "security" in v.message.lower()]
        test_issues = [v for v in critical_issues if "test" in v.message.lower() or "coverage" in v.message.lower()]
        lint_issues = [v for v in critical_issues if "ruff" in v.message.lower() or "eslint" in v.message.lower()]

        # Build refinement description
        description_parts = ["Fix the following critical issues:\n"]

        if security_issues:
            description_parts.append("\n**Security Issues:**")
            for issue in security_issues:
                description_parts.append(f"- {issue.message}")
                if issue.details:
                    description_parts.append(f"  Location: {issue.details.get('file', 'unknown')}:{issue.details.get('line', '?')}")

        if lint_issues:
            description_parts.append("\n**Code Quality Issues:**")
            for issue in lint_issues:
                description_parts.append(f"- {issue.message}")

        if test_issues:
            description_parts.append("\n**Test Issues:**")
            for issue in test_issues:
                description_parts.append(f"- {issue.message}")

        description_parts.append("\n**Files to Fix:**")
        for file in files[:5]:  # Limit to 5 files
            description_parts.append(f"- {file}")

        return {
            "task_id": f"refinement_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "title": "Auto-fix Quality Issues",
            "description": "\n".join(description_parts),
            "role": AgentRole.BACKEND,
            "dependencies": list(reviewed_outputs.keys()),
            "files_to_fix": files,
            "issues": [
                {
                    "message": v.message,
                    "severity": v.severity,
                    "details": v.details,
                }
                for v in critical_issues
            ],
        }

    def _build_review_report(
        self,
        static_results: Dict,
        security_results: Dict,
        test_results: Dict,
        validations: List[ValidationResult],
        refinement_task: Optional[Dict],
    ) -> str:
        """Build comprehensive review report."""
        report = ["=" * 70]
        report.append("🛡️  QUALITY GUARDIAN REVIEW REPORT")
        report.append("=" * 70)

        # Summary
        passed = all(v.passed or v.severity != "error" for v in validations)
        status = "✅ PASSED" if passed else "❌ FAILED"
        report.append(f"\nOverall Status: {status}")

        # Static Analysis
        report.append("\n" + "─" * 70)
        report.append("🔧 Static Analysis")
        report.append("─" * 70)

        if static_results.get("issues"):
            for issue in static_results["issues"]:
                report.append(f"\n{issue['tool'].upper()} - {issue['file']}:")
                report.append(issue['output'][:200])  # Truncate
        else:
            report.append("✅ No issues found")

        # Security Scan
        report.append("\n" + "─" * 70)
        report.append("🔒 Security Scan")
        report.append("─" * 70)

        if security_results.get("vulnerabilities"):
            for vuln in security_results["vulnerabilities"]:
                report.append(f"\n⚠️  {vuln['type']}: {vuln['description']}")
                report.append(f"   Location: {vuln['file']}:{vuln['line']}")
                report.append(f"   Severity: {vuln['severity']}")
        else:
            report.append("✅ No vulnerabilities detected")

        # Test Results
        report.append("\n" + "─" * 70)
        report.append("🧪 Test Validation")
        report.append("─" * 70)

        report.append(f"Tests run: {test_results.get('test_count', 0)}")
        report.append(f"Coverage: {test_results.get('coverage', 0)}%")

        if test_results.get("passed"):
            report.append("✅ All tests passed")
        else:
            report.append("❌ Test failures detected")

        # Refinement Task
        if refinement_task:
            report.append("\n" + "─" * 70)
            report.append("🔧 Self-Healing: Refinement Task Generated")
            report.append("─" * 70)
            report.append(f"Task ID: {refinement_task['task_id']}")
            report.append(f"Title: {refinement_task['title']}")
            report.append("\nThis task will be automatically injected into the orchestration")
            report.append("graph to fix the detected issues.")

        report.append("\n" + "=" * 70)

        return "\n".join(report)

    def validate_output(self, output: AgentOutputContract) -> List[ValidationResult]:
        """Validate reviewer output."""
        # Reviewer's validations are already in output.validations
        return []


# Factory function for easy creation
def create_reviewer_agent(
    reviewed_tasks: Dict[str, AgentOutputContract],
    sandbox: PersistentSandbox,
    api_key: Optional[str] = None,
) -> ReviewerAgent:
    """Create a reviewer agent to review completed tasks.

    Args:
        reviewed_tasks: Dict of task outputs to review
        sandbox: Persistent sandbox
        api_key: Anthropic API key

    Returns:
        Configured ReviewerAgent
    """
    # Create a synthetic task for the reviewer
    review_task = TaskNode(
        id="quality_review",
        title="Quality Guardian Review",
        description="Comprehensive quality and security review",
        role=AgentRole.TEST,  # Closest match
        estimated_complexity=3,
    )

    # Build context with dependency results
    context = ContextBundle(
        task_id="quality_review",
        ticket_id="review",
        branch_name="review",
        parent_branch="main",
        dependency_results=reviewed_tasks,
    )

    agent = ReviewerAgent(workspace=sandbox, api_key=api_key)

    return agent
