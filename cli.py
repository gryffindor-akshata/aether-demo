"""Enhanced Aether CLI with parallel orchestration and persistence.

This CLI implements the complete workflow:
1. Accept raw ticket description
2. Run ARCHITECT_DECOMPOSER
3. Spawn parallel workers
4. Create stacked PRs
5. Pause for human approval
6. Resume from crashes
"""

import asyncio
import sys
import threading
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.prompt import Confirm
from dotenv import load_dotenv
import uvicorn

from aether.core.decomposer import Decomposer
from aether.core.parallel_orchestrator import ParallelOrchestrator
from aether.core.models import WorkspaceConfig, TaskGraph
from aether.database.sqlite_store import get_persistence

# Load environment variables
load_dotenv()

app = typer.Typer(help="Aether - Parallel AI Coding Agents Control Plane")
console = Console()


@app.command()
def run(
    ticket_file: Optional[str] = typer.Option(None, "--file", "-f", help="Ticket file path"),
    ticket_text: Optional[str] = typer.Option(None, "--text", "-t", help="Raw ticket description"),
    ticket_id: str = typer.Option("DEMO-001", "--id", help="Ticket ID"),
    repo_url: str = typer.Option(
        "https://github.com/example/repo",
        "--repo",
        "-r",
        help="GitHub repository URL",
    ),
    repo_name: str = typer.Option(
        "example/repo",
        "--repo-name",
        help="Repository name (owner/repo)",
    ),
    base_branch: str = typer.Option("main", "--base", "-b", help="Base branch"),
    max_parallel: int = typer.Option(3, "--max-parallel", "-p", help="Max parallel agents"),
    resume: Optional[str] = typer.Option(None, "--resume", help="Resume thread ID"),
    skip_approval: bool = typer.Option(False, "--skip-approval", help="Skip human approval"),
    ui: bool = typer.Option(False, "--ui", help="Launch real-time dashboard"),
    ui_port: int = typer.Option(8000, "--ui-port", help="Dashboard port"),
):
    """
    Run the complete Aether workflow:
    1. Decompose ticket into task graph
    2. Execute tasks in parallel
    3. Create stacked PRs
    4. Wait for approval (unless --skip-approval)

    Examples:
        # From file
        aether run --file examples/hello_world.txt --repo https://github.com/user/repo

        # From text
        aether run --text "Add user authentication" --repo https://github.com/user/repo

        # Resume from crash
        aether run --resume LIN-123_20240115_143022

        # With real-time dashboard
        aether run --file ticket.txt --ui --ui-port 8000
    """
    console.print(
        Panel.fit(
            "🌌 [bold cyan]Aether[/bold cyan]\n"
            "Parallel AI Coding Agents Control Plane",
            border_style="cyan",
        )
    )

    # Launch dashboard if requested
    dashboard_thread = None
    if ui:
        dashboard_thread = launch_dashboard(port=ui_port)
        console.print(f"\n🌐 Dashboard launched at http://localhost:{ui_port}")

    try:
        asyncio.run(
            run_workflow(
                ticket_file=ticket_file,
                ticket_text=ticket_text,
                ticket_id=ticket_id,
                repo_url=repo_url,
                repo_name=repo_name,
                base_branch=base_branch,
                max_parallel=max_parallel,
                resume_thread_id=resume,
                skip_approval=skip_approval,
            )
        )
    except KeyboardInterrupt:
        console.print("\n⚠ Execution interrupted by user")
        sys.exit(130)
    except Exception as e:
        console.print(f"\n[bold red]Error:[/bold red] {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


async def run_workflow(
    ticket_file: Optional[str],
    ticket_text: Optional[str],
    ticket_id: str,
    repo_url: str,
    repo_name: str,
    base_branch: str,
    max_parallel: int,
    resume_thread_id: Optional[str],
    skip_approval: bool,
):
    """Execute the complete Aether workflow."""

    persistence = get_persistence()

    # ========================================================================
    # STEP 0: Resume from crash (if requested)
    # ========================================================================

    if resume_thread_id:
        console.print(f"\n🔄 Attempting to resume thread: {resume_thread_id}")

        can_resume = await persistence.can_resume(resume_thread_id)
        if not can_resume:
            console.print("[red]✗ Thread cannot be resumed (not found or already completed)[/red]")
            return

        # Get thread summary
        summary = await persistence.get_thread_summary(resume_thread_id)
        console.print(f"✓ Found thread: {summary['ticket_id']}")
        console.print(f"  Status: {summary['status']}")
        console.print(f"  Completed: {summary['successful_tasks']}/{summary['total_tasks']}")

        # TODO: Implement full resume logic
        console.print("\n[yellow]Resume functionality coming soon![/yellow]")
        return

    # ========================================================================
    # STEP 1: Get Ticket Content
    # ========================================================================

    console.print("\n📄 [bold]Step 1: Loading Ticket[/bold]")

    if ticket_file:
        console.print(f"Reading from file: {ticket_file}")
        with open(ticket_file) as f:
            content = f.read()

        # Parse file
        lines = content.strip().split("\n", 1)
        ticket_title = lines[0].replace("# ", "").strip()
        ticket_description = lines[1].strip() if len(lines) > 1 else ticket_title

    elif ticket_text:
        ticket_title = ticket_text[:100]
        ticket_description = ticket_text
    else:
        console.print("[red]Error: Either --file or --text must be provided[/red]")
        return

    console.print(f"✓ Ticket: {ticket_title}")

    # ========================================================================
    # STEP 2: Create Thread
    # ========================================================================

    console.print("\n🧵 [bold]Step 2: Creating Execution Thread[/bold]")

    thread_id = await persistence.create_thread(
        ticket_id=ticket_id,
        ticket_title=ticket_title,
        ticket_description=ticket_description,
    )

    console.print(f"✓ Thread ID: {thread_id}")

    # ========================================================================
    # STEP 3: Decompose Ticket (ARCHITECT_DECOMPOSER)
    # ========================================================================

    console.print("\n🏗️  [bold]Step 3: Running ARCHITECT_DECOMPOSER[/bold]")
    console.print("Analyzing ticket and creating task graph...")

    decomposer = Decomposer()
    task_graph = decomposer.decompose(
        ticket_id=ticket_id,
        title=ticket_title,
        description=ticket_description,
    )

    console.print(f"✓ Decomposed into {len(task_graph.nodes)} tasks")

    # Display task graph
    display_task_graph(task_graph)

    # Save to shared memory
    await persistence.save_shared_memory(
        thread_id,
        "task_graph",
        task_graph.dict() if hasattr(task_graph, 'dict') else str(task_graph),
    )

    # ========================================================================
    # STEP 4: Confirm Execution
    # ========================================================================

    console.print("\n🚀 [bold]Step 4: Execution Plan[/bold]")
    console.print(f"Repository: {repo_name}")
    console.print(f"Base Branch: {base_branch}")
    console.print(f"Max Parallel: {max_parallel}")
    console.print(f"Total Tasks: {len(task_graph.nodes)}")

    # Calculate parallel potential
    ready_tasks = task_graph.get_ready_tasks()
    console.print(f"Tasks ready to execute immediately: {len(ready_tasks)}")

    if not Confirm.ask("\n▶  Proceed with execution?"):
        console.print("Execution cancelled")
        await persistence.update_thread_status(thread_id, "cancelled")
        return

    # ========================================================================
    # STEP 5: Execute Tasks in Parallel
    # ========================================================================

    console.print("\n⚡ [bold]Step 5: Parallel Task Execution[/bold]")

    workspace_config = WorkspaceConfig(
        repo_url=repo_url,
        repo_name=repo_name,
        base_branch=base_branch,
    )

    orchestrator = ParallelOrchestrator(
        task_graph=task_graph,
        workspace_config=workspace_config,
        thread_id=thread_id,
        max_parallel=max_parallel,
    )

    final_state = await orchestrator.run()

    # ========================================================================
    # STEP 6: Human Approval Gate
    # ========================================================================

    if not skip_approval:
        console.print("\n⏸️  [bold]Step 6: Human Approval Gate[/bold]")
        console.print("Please review the created PRs.")

        # Show PR summary
        summary = await persistence.get_thread_summary(thread_id)
        console.print(f"\nExecution Summary:")
        console.print(f"  ✓ Completed: {summary['successful_tasks']}")
        console.print(f"  ✗ Failed: {summary['failed_tasks']}")
        console.print(f"  Time: {summary['total_time_seconds']:.2f}s")
        console.print(f"  Cost: ${summary['total_cost']:.4f}")

        if Confirm.ask("\n▶  Approve and continue?"):
            console.print("✓ Approved")
            await persistence.update_thread_status(thread_id, "approved")
        else:
            console.print("⏸  Paused - you can resume later with:")
            console.print(f"  aether run --resume {thread_id}")
            await persistence.update_thread_status(thread_id, "paused")
            return

    # ========================================================================
    # STEP 7: Final Summary
    # ========================================================================

    console.print("\n🎉 [bold]Step 7: Execution Complete![/bold]")

    summary = await persistence.get_thread_summary(thread_id)

    final_table = Table(title="Final Summary")
    final_table.add_column("Metric", style="cyan")
    final_table.add_column("Value", style="white")

    final_table.add_row("Thread ID", thread_id)
    final_table.add_row("Ticket ID", summary['ticket_id'])
    final_table.add_row("Total Tasks", str(summary['total_tasks']))
    final_table.add_row("Successful", str(summary['successful_tasks']))
    final_table.add_row("Failed", str(summary['failed_tasks']))
    final_table.add_row("Execution Time", f"{summary['total_time_seconds']:.2f}s")
    final_table.add_row("Total Cost", f"${summary['total_cost']:.4f}")

    console.print(final_table)

    console.print(f"\n✓ Thread saved: {thread_id}")
    console.print("✓ Stacked PRs created and ready for review")


def display_task_graph(task_graph: TaskGraph):
    """Display task graph in a table."""
    table = Table(title=f"Task Graph: {task_graph.ticket_id}")

    table.add_column("ID", style="cyan")
    table.add_column("Title", style="white", no_wrap=False)
    table.add_column("Role", style="magenta")
    table.add_column("Deps", style="yellow")
    table.add_column("Branch", style="blue")

    for node in task_graph.nodes:
        table.add_row(
            node.id,
            node.title,
            node.role.value,
            str(len(node.dependencies)),
            node.branch_name or "N/A",
        )

    console.print(table)


@app.command()
def status(thread_id: str):
    """Show status of an execution thread."""
    asyncio.run(show_status(thread_id))


async def show_status(thread_id: str):
    """Show thread status."""
    persistence = get_persistence()

    summary = await persistence.get_thread_summary(thread_id)

    if not summary['ticket_id']:
        console.print(f"[red]Thread {thread_id} not found[/red]")
        return

    table = Table(title=f"Thread Status: {thread_id}")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="white")

    table.add_row("Ticket ID", summary['ticket_id'])
    table.add_row("Status", summary['status'])
    table.add_row("Created", summary['created_at'])
    table.add_row("Total Tasks", str(summary['total_tasks']))
    table.add_row("Completed", str(summary['successful_tasks']))
    table.add_row("Failed", str(summary['failed_tasks']))

    if summary['total_time_seconds']:
        table.add_row("Time", f"{summary['total_time_seconds']:.2f}s")
    if summary['total_cost']:
        table.add_row("Cost", f"${summary['total_cost']:.4f}")

    console.print(table)


@app.command()
def list_threads():
    """List all execution threads."""
    console.print("📋 Execution threads feature coming soon!")


def launch_dashboard(port: int = 8000) -> threading.Thread:
    """Launch the real-time dashboard in a background thread.

    Args:
        port: Port to run the dashboard on

    Returns:
        Thread running the dashboard
    """
    def run_server():
        try:
            from aether.ui.app import app as dashboard_app
            uvicorn.run(dashboard_app, host="0.0.0.0", port=port, log_level="error")
        except Exception as e:
            print(f"⚠ Dashboard failed to start: {e}")

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()
    return thread


if __name__ == "__main__":
    app()
