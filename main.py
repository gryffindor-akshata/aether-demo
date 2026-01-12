"""Aether CLI - Control Plane for Parallel AI Coding Agents."""

import asyncio
import os
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from dotenv import load_dotenv

from aether.core.decomposer import Decomposer
from aether.core.orchestrator import Orchestrator
from aether.core.models import ExecutionContext, WorkspaceConfig, TaskGraph

# Load environment variables
load_dotenv()

app = typer.Typer(help="Aether - Control Plane for Parallel AI Coding Agents")
console = Console()


@app.command()
def hello(
    ticket_file: str = typer.Argument(
        "examples/hello_world.txt",
        help="Path to a file containing a ticket description",
    ),
):
    """
    Run the 'Hello World' workflow.

    This demonstrates the core Aether pipeline:
    1. Read a ticket from a file
    2. Decompose it into a task graph
    3. Display the proposed tasks
    """
    console.print(
        Panel.fit(
            "🌌 [bold cyan]Aether Hello World[/bold cyan]\n"
            "Demonstrating task decomposition with Claude",
            border_style="cyan",
        )
    )

    # Check if ticket file exists, if not create example
    ticket_path = Path(ticket_file)
    if not ticket_path.exists():
        console.print(f"\n⚠  Ticket file not found: {ticket_file}")
        console.print("Creating example ticket file...")

        # Create examples directory
        ticket_path.parent.mkdir(parents=True, exist_ok=True)

        # Write example ticket
        example_ticket = """# Add User Authentication System

Implement a complete user authentication system with the following requirements:

## Features
- User registration with email and password
- Login/logout functionality
- Password reset via email
- JWT-based session management
- Protected API endpoints

## Technical Requirements
- Use PostgreSQL for user storage
- Hash passwords with bcrypt
- Implement rate limiting on auth endpoints
- Add comprehensive unit and integration tests
- Document all API endpoints

## Acceptance Criteria
- Users can register with email/password
- Users can log in and receive a JWT token
- Protected routes reject unauthenticated requests
- Password reset flow works end-to-end
- All tests pass with >90% coverage
"""
        ticket_path.write_text(example_ticket)
        console.print(f"✓ Created example ticket at: {ticket_file}\n")

    # Read the ticket
    console.print(f"📄 Reading ticket from: {ticket_file}")
    with open(ticket_path) as f:
        ticket_content = f.read()

    console.print("\n[bold]Ticket Content:[/bold]")
    console.print(Panel(ticket_content, border_style="blue"))

    # Decompose the ticket
    console.print("\n🤖 Decomposing ticket with Claude Code (your subscription)...")

    try:
        decomposer = Decomposer()
        task_graph = decomposer.decompose_from_file(str(ticket_path))

        console.print("✓ Task decomposition complete!\n")

        # Display the task graph
        display_task_graph(task_graph)

    except ValueError as e:
        console.print(f"\n[bold red]Error:[/bold red] {e}")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"\n[bold red]Unexpected error:[/bold red] {e}")
        raise typer.Exit(1)


@app.command()
def run(
    ticket: Optional[str] = typer.Option(None, "--ticket", "-t", help="Linear ticket ID"),
    ticket_file: Optional[str] = typer.Option(None, "--file", "-f", help="Path to ticket file"),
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
    repo_path: Optional[str] = typer.Option(
        None,
        "--repo-path",
        help="Local path to git repository (auto-detects from CWD if not provided)",
    ),
    base_branch: str = typer.Option("main", "--base", "-b", help="Base branch for PRs"),
    max_parallel: int = typer.Option(4, "--max-parallel", "-p", help="Max parallel agents"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Simulate execution without running"),
    no_approval: bool = typer.Option(False, "--no-approval", help="Skip human approval gate"),
    ui: bool = typer.Option(False, "--ui", help="Launch UI dashboard and monitor execution"),
):
    """
    Run the full Aether pipeline for a ticket.

    This will:
    1. Decompose the ticket into tasks
    2. Execute tasks in parallel using specialized agents
    3. Create stacked PRs for each task
    4. Wait for human approval (unless --no-approval)

    Examples:
        # Auto-detect repo from current directory
        aether run --file ticket.txt --repo https://github.com/user/repo --repo-name user/repo

        # Explicit repo path (recommended for different repos)
        aether run --file ticket.txt --repo https://github.com/user/repo --repo-name user/repo \\
            --repo-path ~/projects/my-repo

        # With UI dashboard
        aether run --file ticket.txt --repo https://github.com/user/repo --repo-name user/repo \\
            --ui --no-approval
    """
    import webbrowser
    import threading
    import time
    from datetime import datetime

    # Generate thread ID
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ticket_id = Path(ticket_file).stem if ticket_file else (ticket or "DEMO")
    thread_id = f"{ticket_id}_{timestamp}"

    # Start UI server if --ui flag is used
    if ui:
        # Check if UI is already running
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ui_running = sock.connect_ex(('localhost', 8000)) == 0
        sock.close()

        if not ui_running:
            console.print("🌐 Starting UI dashboard...")
            # Start UI in background thread
            def start_ui():
                from aether.ui.app import run_dashboard
                run_dashboard(host="0.0.0.0", port=8000)

            ui_thread = threading.Thread(target=start_ui, daemon=True)
            ui_thread.start()
            time.sleep(2)  # Give server time to start

        dashboard_url = f"http://localhost:8000?thread_id={thread_id}"
        console.print(f"\n[bold green]✓[/bold green] Dashboard: {dashboard_url}")
        console.print(f"[bold cyan]Thread ID:[/bold cyan] {thread_id}\n")

        # Open browser
        webbrowser.open(dashboard_url)

    console.print(
        Panel.fit(
            "🌌 [bold cyan]Aether[/bold cyan]\n"
            "Control Plane for Parallel AI Coding Agents",
            border_style="cyan",
        )
    )

    # Get the ticket content
    if ticket_file:
        console.print(f"📄 Reading ticket from file: {ticket_file}")
        decomposer = Decomposer()
        task_graph = decomposer.decompose_from_file(ticket_file)
    elif ticket:
        console.print(f"🎫 Fetching Linear ticket: {ticket}")
        # TODO: Implement Linear integration
        console.print("[yellow]Linear integration not yet implemented[/yellow]")
        raise typer.Exit(1)
    else:
        console.print("[red]Error: Either --ticket or --file must be provided[/red]")
        raise typer.Exit(1)

    # Display task graph
    console.print("\n📊 Task Decomposition:")
    display_task_graph(task_graph)

    # Save thread data for UI
    if ui:
        import asyncio
        from aether.database.sqlite_store import get_persistence

        async def save_thread_data():
            persistence = get_persistence()
            # Create thread with the pre-generated thread_id
            await persistence.create_thread(
                ticket_id=task_graph.ticket_id,
                ticket_title=task_graph.title,
                ticket_description=task_graph.description,
                thread_id=thread_id
            )
            # Save task graph to shared memory
            import json
            task_graph_json = json.dumps({
                "ticket_id": task_graph.ticket_id,
                "title": task_graph.title,
                "nodes": [node.dict() for node in task_graph.nodes],
                "edges": [edge.dict() for edge in task_graph.edges]
            })
            await persistence.save_shared_memory(thread_id, "task_graph", task_graph_json)

        # Run async save
        asyncio.run(save_thread_data())
        console.print(f"[green]✓[/green] Thread data saved to UI")

    # Confirm execution
    if not dry_run:
        confirm = typer.confirm("\n▶  Ready to execute tasks?")
        if not confirm:
            console.print("Execution cancelled.")
            raise typer.Exit(0)

    # Create execution context
    workspace_config = WorkspaceConfig(
        repo_url=repo_url,
        repo_name=repo_name,
        base_branch=base_branch,
    )

    # Fix parent_branch for root tasks (decomposer uses "main" by default)
    for node in task_graph.nodes:
        if node.parent_branch == "main" and base_branch != "main":
            node.parent_branch = base_branch
            console.print(f"  [dim]Fixed parent_branch for {node.id}: main -> {base_branch}[/dim]")

    execution_context = ExecutionContext(
        task_graph=task_graph,
        workspace=workspace_config,
        max_parallel=max_parallel,
        dry_run=dry_run,
        human_approval_required=not no_approval,
    )

    # Run orchestrator
    console.print("\n🚀 Starting orchestration...\n")
    try:
        asyncio.run(run_orchestrator(execution_context, thread_id if ui else None, repo_path))
    except KeyboardInterrupt:
        console.print("\n\n⚠  Execution interrupted by user")
        raise typer.Exit(130)
    except Exception as e:
        console.print(f"\n[bold red]Execution failed:[/bold red] {e}")
        raise typer.Exit(1)

    # Keep dashboard running after job completes
    if ui:
        console.print(f"\n[bold green]✓[/bold green] Job complete! Dashboard still running at: http://localhost:8000?thread_id={thread_id}")
        console.print("[dim]Press Ctrl+C to stop the dashboard and exit[/dim]\n")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            console.print("\n[dim]Dashboard stopped.[/dim]")


async def run_orchestrator(context: ExecutionContext, thread_id: Optional[str] = None, repo_path: Optional[str] = None):
    """Run the orchestrator asynchronously."""
    orchestrator = Orchestrator(context, thread_id, repo_path)
    await orchestrator.run()


def display_task_graph(task_graph: TaskGraph):
    """Display a task graph in a nice table format."""
    table = Table(title=f"Task Graph: {task_graph.ticket_id}")

    table.add_column("ID", style="cyan")
    table.add_column("Title", style="white")
    table.add_column("Role", style="magenta")
    table.add_column("Complexity", style="yellow")
    table.add_column("Dependencies", style="green")
    table.add_column("Branch", style="blue")

    for node in task_graph.nodes:
        table.add_row(
            node.id,
            node.title,
            node.role.value,
            str(node.estimated_complexity),
            ", ".join(node.dependencies) if node.dependencies else "None",
            node.branch_name or "N/A",
        )

    console.print(table)

    # Display graph metadata
    console.print(f"\n[bold]Total Tasks:[/bold] {len(task_graph.nodes)}")
    console.print(f"[bold]Total Dependencies:[/bold] {len(task_graph.edges)}")

    # Show parallelization potential
    ready_tasks = task_graph.get_ready_tasks()
    console.print(f"[bold]Tasks Ready to Execute:[/bold] {len(ready_tasks)}")


@app.command()
def version():
    """Show Aether version."""
    console.print("[bold cyan]Aether[/bold cyan] v0.1.0")
    console.print("Control Plane for Parallel AI Coding Agents")


@app.command()
def dashboard(
    port: int = typer.Option(8000, "--port", "-p", help="Port to run dashboard on"),
    host: str = typer.Option("0.0.0.0", "--host", "-h", help="Host to bind to"),
):
    """Start the dashboard to view past runs."""
    import webbrowser
    from aether.ui.app import run_dashboard

    console.print(f"🌐 Starting Aether Dashboard on http://localhost:{port}")
    console.print("[dim]Press Ctrl+C to stop[/dim]\n")

    # Open browser
    webbrowser.open(f"http://localhost:{port}")

    try:
        run_dashboard(host=host, port=port)
    except KeyboardInterrupt:
        console.print("\n[dim]Dashboard stopped.[/dim]")


@app.command()
def config():
    """Show current configuration."""
    table = Table(title="Aether Configuration")
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="white")

    # Check if Ollama is running
    import subprocess
    try:
        result = subprocess.run(["ollama", "list"], capture_output=True, timeout=2)
        ollama_status = "✓ Running" if result.returncode == 0 else "✗ Not running"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        ollama_status = "✗ Not installed"

    settings = [
        ("Ollama", ollama_status),
        ("E2B_API_KEY", "✓ Set" if os.getenv("E2B_API_KEY") else "✗ Not set (Optional)"),
        ("LINEAR_API_KEY", "✓ Set" if os.getenv("LINEAR_API_KEY") else "✗ Not set (Optional)"),
        ("GITHUB_TOKEN", "✓ Set" if os.getenv("GITHUB_TOKEN") else "✗ Not set (Optional)"),
    ]

    for setting, value in settings:
        style = "green" if "✓" in value else "red"
        table.add_row(setting, f"[{style}]{value}[/{style}]")

    console.print(table)


if __name__ == "__main__":
    app()
