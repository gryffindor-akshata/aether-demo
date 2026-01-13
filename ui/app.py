"""Real-time Dashboard for Aether using FastAPI.

Provides web-based monitoring and control:
- Live DAG visualization of current execution
- Git stack view showing branch relationships
- Human approval button to control execution
- Real-time progress updates via WebSocket
"""

import asyncio
import json
from typing import Any, Dict, List, Optional
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from aether.database.sqlite_store import get_persistence
from aether.core.models import TaskStatus
from src.api.hello import router as hello_router


# Create FastAPI app
app = FastAPI(
    title="Aether Dashboard",
    description="Real-time monitoring and control for Aether AI agents",
    version="0.1.0",
)

# CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(hello_router)

# WebSocket connections
active_connections: List[WebSocket] = []


# ============================================================================
# WEBSOCKET ENDPOINTS
# ============================================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time updates."""
    await websocket.accept()
    active_connections.append(websocket)

    try:
        while True:
            # Keep connection alive and listen for messages
            data = await websocket.receive_text()

            # Echo back (could handle commands here)
            await websocket.send_text(f"Echo: {data}")

    except WebSocketDisconnect:
        active_connections.remove(websocket)


async def broadcast_update(message: Dict[str, Any]):
    """Broadcast update to all connected WebSocket clients."""
    message_json = json.dumps(message)

    for connection in active_connections:
        try:
            await connection.send_text(message_json)
        except Exception:
            # Remove dead connections
            if connection in active_connections:
                active_connections.remove(connection)


# ============================================================================
# REST API ENDPOINTS
# ============================================================================

@app.get("/")
async def root():
    """Serve the dashboard HTML."""
    html_content = get_dashboard_html()
    return HTMLResponse(content=html_content)


@app.get("/api/threads")
async def list_threads():
    """List all execution threads."""
    import sqlite3
    persistence = get_persistence()

    conn = sqlite3.connect(str(persistence.db_path))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Get all threads with task counts and PR counts
    cursor.execute("""
        SELECT
            t.thread_id,
            t.ticket_id,
            t.ticket_title,
            t.status,
            t.created_at,
            t.completed_at,
            COUNT(DISTINCT o.task_id) as task_count,
            SUM(CASE WHEN o.success = 1 THEN 1 ELSE 0 END) as completed_count,
            SUM(CASE WHEN o.success = 0 THEN 1 ELSE 0 END) as failed_count,
            COUNT(DISTINCT g.pr_number) as pr_count
        FROM execution_threads t
        LEFT JOIN task_outputs o ON t.thread_id = o.thread_id
        LEFT JOIN git_branches g ON t.thread_id = g.thread_id AND g.pr_number IS NOT NULL
        GROUP BY t.thread_id
        ORDER BY t.created_at DESC
    """)

    rows = cursor.fetchall()
    conn.close()

    threads = []
    for row in rows:
        threads.append({
            "thread_id": row["thread_id"],
            "ticket_id": row["ticket_id"],
            "ticket_title": row["ticket_title"],
            "status": row["status"],
            "created_at": row["created_at"],
            "completed_at": row["completed_at"],
            "task_count": row["task_count"] or 0,
            "completed_count": row["completed_count"] or 0,
            "failed_count": row["failed_count"] or 0,
            "pr_count": row["pr_count"] or 0,
        })

    return JSONResponse({"threads": threads})


@app.get("/api/threads/{thread_id}")
async def get_thread(thread_id: str):
    """Get thread details."""
    persistence = get_persistence()

    summary = await persistence.get_thread_summary(thread_id)

    if not summary.get("ticket_id"):
        raise HTTPException(status_code=404, detail="Thread not found")

    return JSONResponse(summary)


@app.get("/api/threads/{thread_id}/tasks")
async def get_thread_tasks(thread_id: str):
    """Get all tasks for a thread."""
    persistence = get_persistence()

    completed_tasks = await persistence.get_completed_tasks(thread_id)

    tasks_list = []
    for task_id, output in completed_tasks.items():
        # Extract validation failure messages
        validation_errors = [
            v.message for v in output.validations
            if not v.passed and v.severity == "error"
        ]

        tasks_list.append({
            "task_id": task_id,
            "success": output.success,
            "execution_time": output.execution_time_seconds,
            "files_modified": output.files_modified,
            "validations": len(output.validations),
            "has_failures": output.has_failures,
            "error": output.error,
            "validation_errors": validation_errors,
        })

    return JSONResponse({
        "thread_id": thread_id,
        "tasks": tasks_list,
    })


@app.get("/api/threads/{thread_id}/dag")
async def get_thread_dag(thread_id: str):
    """Get task DAG for visualization."""
    persistence = get_persistence()

    # Get thread info
    summary = await persistence.get_thread_summary(thread_id)

    if not summary.get("ticket_id"):
        raise HTTPException(status_code=404, detail="Thread not found")

    # Get task graph from shared memory
    shared_memory = await persistence.get_shared_memory(thread_id)
    task_graph_data = shared_memory.get("task_graph")

    if not task_graph_data:
        return JSONResponse({
            "thread_id": thread_id,
            "nodes": [],
            "edges": [],
        })

    # Parse task graph (if it's JSON string)
    if isinstance(task_graph_data, str):
        try:
            task_graph_data = json.loads(task_graph_data)
        except json.JSONDecodeError:
            task_graph_data = {}

    # Get PR info from git_branches table
    import sqlite3
    pr_info = {}
    try:
        conn = sqlite3.connect(str(persistence.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute(
            "SELECT task_id, pr_number, pr_url, branch_name FROM git_branches WHERE thread_id = ?",
            (thread_id,)
        )
        for row in cursor.fetchall():
            pr_info[row["task_id"]] = {
                "pr_number": row["pr_number"],
                "pr_url": row["pr_url"],
                "branch_name": row["branch_name"],
            }
        conn.close()
    except Exception:
        pass

    # Extract nodes and edges for visualization
    nodes = []
    edges = []

    if isinstance(task_graph_data, dict):
        # Convert task nodes to visualization format
        for node_data in task_graph_data.get("nodes", []):
            task_id = node_data.get("id")
            task_pr = pr_info.get(task_id, {})
            nodes.append({
                "id": task_id,
                "label": node_data.get("title"),
                "role": node_data.get("role"),
                "status": node_data.get("status", "pending"),
                "complexity": node_data.get("estimated_complexity", 1),
                "error": node_data.get("error"),
                "pr_number": task_pr.get("pr_number"),
                "pr_url": task_pr.get("pr_url"),
                "branch_name": task_pr.get("branch_name"),
            })

        # Convert edges
        for edge_data in task_graph_data.get("edges", []):
            edges.append({
                "source": edge_data.get("from_task"),
                "target": edge_data.get("to_task"),
            })

        # Also infer edges from dependencies
        for node_data in task_graph_data.get("nodes", []):
            for dep_id in node_data.get("dependencies", []):
                edges.append({
                    "source": dep_id,
                    "target": node_data.get("id"),
                })

    return JSONResponse({
        "thread_id": thread_id,
        "nodes": nodes,
        "edges": edges,
    })


@app.get("/api/threads/{thread_id}/git-stack")
async def get_git_stack(thread_id: str):
    """Get Git branch stack."""
    persistence = get_persistence()

    # Get all Git branches for this thread
    import sqlite3

    conn = sqlite3.connect(str(persistence.db_path))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT * FROM git_branches
        WHERE thread_id = ?
        ORDER BY created_at
        """,
        (thread_id,),
    )

    rows = cursor.fetchall()
    conn.close()

    branches = []
    for row in rows:
        branches.append({
            "task_id": row["task_id"],
            "branch_name": row["branch_name"],
            "parent_branch": row["parent_branch"],
            "commit_sha": row["commit_sha"],
            "pr_number": row["pr_number"],
            "pr_url": row["pr_url"],
            "status": row["status"],
        })

    return JSONResponse({
        "thread_id": thread_id,
        "branches": branches,
    })


@app.post("/api/threads/{thread_id}/approve")
async def approve_thread(thread_id: str):
    """Approve execution (triggers human gate)."""
    persistence = get_persistence()

    # Update thread status
    await persistence.update_thread_status(thread_id, "approved")

    # Broadcast update
    await broadcast_update({
        "type": "approval",
        "thread_id": thread_id,
        "status": "approved",
        "timestamp": datetime.now().isoformat(),
    })

    return JSONResponse({
        "message": "Thread approved",
        "thread_id": thread_id,
    })


@app.post("/api/threads/{thread_id}/pause")
async def pause_thread(thread_id: str):
    """Pause execution."""
    persistence = get_persistence()

    await persistence.update_thread_status(thread_id, "paused")

    await broadcast_update({
        "type": "pause",
        "thread_id": thread_id,
        "status": "paused",
        "timestamp": datetime.now().isoformat(),
    })

    return JSONResponse({
        "message": "Thread paused",
        "thread_id": thread_id,
    })


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return JSONResponse({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "active_connections": len(active_connections),
    })


@app.get("/hello")
async def hello_world():
    """Hello World endpoint.

    Returns a simple greeting message for testing and verification purposes.
    """
    try:
        return JSONResponse(
            content={"message": "Hello, World!"},
            status_code=200,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error: {str(e)}",
        )


@app.post("/api/chat")
async def chat_with_task(request: dict):
    """Chat endpoint for task-specific conversations.

    This endpoint handles chat messages about specific tasks,
    providing context-aware responses based on task state.
    """
    thread_id = request.get("thread_id")
    task_id = request.get("task_id")
    message = request.get("message", "")
    task_context = request.get("task_context", {})

    # For now, return intelligent responses based on message content
    # In a full implementation, this would integrate with Claude API
    response = generate_task_chat_response(message, task_context, thread_id)

    return JSONResponse({
        "response": response,
        "thread_id": thread_id,
        "task_id": task_id,
    })


def generate_task_chat_response(message: str, task: dict, thread_id: str) -> str:
    """Generate a contextual response for task chat.

    Args:
        message: The user's message
        task: Task context including status, role, etc.
        thread_id: The execution thread ID

    Returns:
        A helpful response about the task
    """
    message_lower = message.lower()
    task_label = task.get("label", task.get("id", "Unknown"))
    task_status = task.get("status", "pending")
    task_role = task.get("role", "task")
    task_error = task.get("error")
    task_pr = task.get("pr_number")
    task_branch = task.get("branch_name")
    task_complexity = task.get("complexity", "?")

    # Generate contextual responses
    if "what" in message_lower and ("do" in message_lower or "does" in message_lower):
        return f"""**{task_label}**

This is a **{task_role}** task with complexity level **{task_complexity}/10**.

**Current Status:** {task_status.replace('_', ' ').title()}

The task is part of the automated execution pipeline and will be handled by a specialized AI agent assigned to {task_role} work."""

    if "fail" in message_lower or "error" in message_lower:
        if task_error:
            return f"""**Error Analysis for {task_label}**

The task encountered an error:
```
{task_error}
```

**Possible causes:**
- Missing dependencies or configuration
- Code conflicts with existing changes
- Test failures or validation issues

**Suggested next steps:**
1. Review the error message for specific details
2. Check the task logs for more context
3. Verify that all dependencies completed successfully"""
        else:
            return f"This task ({task_label}) hasn't encountered any errors. It's currently **{task_status}**."

    if "change" in message_lower or "code" in message_lower or "pr" in message_lower:
        if task_pr:
            return f"""**Code Changes for {task_label}**

A pull request has been created:
- **PR:** #{task_pr}
- **Branch:** `{task_branch}`

You can review the code changes directly in the PR. The changes implement the task requirements and have been automatically validated."""
        else:
            return f"No pull request has been created for this task yet. The task is currently **{task_status}**."

    if "depend" in message_lower:
        deps = task.get("dependencies", [])
        if deps:
            return f"""**Dependencies for {task_label}**

This task depends on the following tasks:
{chr(10).join(f'- `{d}`' for d in deps)}

It will begin execution once all dependencies have completed successfully."""
        else:
            return f"**{task_label}** has no dependencies and can run independently. It's currently **{task_status}**."

    if "progress" in message_lower or "status" in message_lower:
        status_messages = {
            "pending": "waiting in queue to be executed",
            "in_progress": "currently being worked on by an AI agent",
            "running": "currently being worked on by an AI agent",
            "completed": "finished successfully",
            "failed": f"encountered an error: {task_error}" if task_error else "encountered an error"
        }
        return f"""**Status Update for {task_label}**

Current status: **{task_status.replace('_', ' ').title()}**

The task is {status_messages.get(task_status, 'in an unknown state')}.

{'PR #' + str(task_pr) + ' has been created for this task.' if task_pr else ''}"""

    if "start" in message_lower or "run" in message_lower or "execute" in message_lower:
        if task_status == "pending":
            return f"To start **{task_label}**, approve the execution from the main dashboard. Tasks are executed automatically based on their dependencies."
        elif task_status in ["in_progress", "running"]:
            return f"**{task_label}** is already running! Check the Activity tab for live updates."
        else:
            return f"**{task_label}** has already been executed with status: **{task_status}**."

    if "help" in message_lower:
        return """**How can I help?**

I can answer questions about this task, such as:
- What does this task do?
- What's the current status?
- What are the dependencies?
- Why did it fail? (if applicable)
- What code changes were made?

Just ask me anything about the task!"""

    # Default response
    return f"""I understand you're asking about **{task_label}**.

**Quick Summary:**
- **Type:** {task_role}
- **Status:** {task_status.replace('_', ' ').title()}
- **Complexity:** {task_complexity}/10
{'- **PR:** #' + str(task_pr) if task_pr else ''}

Is there something specific you'd like to know? Try asking about:
- What the task does
- Dependencies
- Code changes
- Error details (if any)"""


@app.post("/api/project-chat")
async def project_chat(request: dict):
    """Chat endpoint for project-wide conversations.

    This endpoint handles chat messages about the overall project,
    providing insights about the approach, suggestions, and summaries.
    """
    thread_id = request.get("thread_id")
    message = request.get("message", "")
    project_context = request.get("project_context", {})

    response = generate_project_chat_response(message, project_context, thread_id)

    return JSONResponse({
        "response": response,
        "thread_id": thread_id,
    })


def generate_project_chat_response(message: str, context: dict, thread_id: str) -> str:
    """Generate a contextual response for project-wide chat.

    Args:
        message: The user's message
        context: Project context including nodes and edges
        thread_id: The execution thread ID

    Returns:
        A helpful response about the project
    """
    message_lower = message.lower()
    nodes = context.get("nodes", [])
    edges = context.get("edges", [])

    completed = len([n for n in nodes if n.get("status") == "completed"])
    failed = len([n for n in nodes if n.get("status") == "failed"])
    pending = len([n for n in nodes if n.get("status") in ["pending", None]])
    roles = list(set(n.get("role", "unknown") for n in nodes))

    if "summar" in message_lower:
        role_breakdown = "\n".join([
            f"- **{role}**: {len([n for n in nodes if n.get('role') == role])} task(s)"
            for role in roles
        ])

        return f"""**Project Summary**

This project contains **{len(nodes)} tasks** organized in a dependency graph with **{len(edges)} connections**.

**Current Status:**
- Completed: **{completed}** tasks
- Failed: **{failed}** tasks
- Pending: **{pending}** tasks

**Tasks by Role:**
{role_breakdown}

The execution follows the dependency graph, running tasks in parallel when possible."""

    if "why" in message_lower or "approach" in message_lower or "this way" in message_lower:
        return f"""**Why This Approach?**

The project uses a **task decomposition pattern** for several key benefits:

1. **Parallel Execution**
   - {len([n for n in nodes if not n.get('dependencies')])} tasks can run immediately (no dependencies)
   - Maximizes throughput by utilizing multiple agents simultaneously

2. **Stacked PRs**
   - Each task creates its own branch and pull request
   - Enables incremental code review as work progresses
   - Dependent tasks branch from their parent's branch

3. **Specialized Agents**
   - Tasks are assigned to specialist roles: {', '.join(roles)}
   - Each role has domain-specific knowledge and tooling

4. **Fault Isolation**
   - If one task fails, others can continue
   - Easy to retry individual tasks without affecting completed work

This approach scales well for complex features requiring multiple concerns."""

    if "improve" in message_lower or "better" in message_lower or "suggestion" in message_lower:
        suggestions = []

        if failed > 0:
            failed_tasks = [n.get("label", n.get("id")) for n in nodes if n.get("status") == "failed"]
            suggestions.append(f"**Fix Failed Tasks:** {', '.join(failed_tasks[:3])}{'...' if len(failed_tasks) > 3 else ''}")

        high_complexity = [n for n in nodes if n.get("complexity", 0) > 7]
        if high_complexity:
            suggestions.append(f"**Break Down Complex Tasks:** {len(high_complexity)} task(s) have complexity > 7")

        if len(edges) == 0 and len(nodes) > 1:
            suggestions.append("**Add Dependencies:** Tasks appear unconnected - consider adding relationships")

        if not any(n.get("role") == "test" for n in nodes):
            suggestions.append("**Add Test Tasks:** Consider adding dedicated testing tasks")

        if not suggestions:
            suggestions.append("**Looking Good:** The current structure appears well-organized!")

        return f"""**Improvement Suggestions**

{chr(10).join(f'- {s}' for s in suggestions)}

**Best Practices:**
- Review PRs in dependency order (bottom-up)
- Ensure adequate test coverage per task
- Consider adding documentation for complex changes
- Monitor execution time to identify bottlenecks"""

    if "status" in message_lower or "progress" in message_lower:
        percent = round((completed / len(nodes)) * 100) if nodes else 0
        bar_filled = int(percent / 10)
        bar_empty = 10 - bar_filled
        progress_bar = "█" * bar_filled + "░" * bar_empty

        return f"""**Project Progress**

{progress_bar} **{percent}%**

| Status | Count |
|--------|-------|
| ✅ Completed | {completed} |
| ❌ Failed | {failed} |
| ⏳ Pending | {pending} |

**Total Tasks:** {len(nodes)}

{f'⚠️ **Action Required:** {failed} task(s) need attention' if failed > 0 else '✨ All tasks on track!' if pending > 0 else '🎉 **All tasks completed!**'}"""

    if "task" in message_lower and ("list" in message_lower or "all" in message_lower):
        task_list = []
        for n in nodes:
            status = n.get("status", "pending")
            icon = "✅" if status == "completed" else "❌" if status == "failed" else "🔄" if status == "in_progress" else "⏳"
            task_list.append(f"{icon} **{n.get('label', n.get('id'))}** ({n.get('role', 'task')})")

        return f"""**All Tasks ({len(nodes)})**

{chr(10).join(task_list)}"""

    if "pr" in message_lower or "pull request" in message_lower:
        prs = [n for n in nodes if n.get("pr_number")]

        if prs:
            pr_list = [f"- **PR #{n.get('pr_number')}**: {n.get('label', n.get('id'))}" for n in prs]
            return f"""**Pull Requests ({len(prs)})**

{chr(10).join(pr_list)}

PRs are created automatically when tasks complete. Review them in dependency order for best results."""
        else:
            return "No pull requests have been created yet. PRs are generated when tasks complete successfully."

    if "depend" in message_lower:
        if edges:
            dep_summary = f"The project has **{len(edges)} dependencies** connecting tasks."
            root_tasks = [n.get("label", n.get("id")) for n in nodes if not n.get("dependencies")]
            if root_tasks:
                dep_summary += f"\n\n**Root tasks (no dependencies):**\n{chr(10).join(f'- {t}' for t in root_tasks[:5])}"
        else:
            dep_summary = "Tasks have no explicit dependencies and can run in any order."

        return f"""**Dependency Analysis**

{dep_summary}

Dependencies ensure tasks execute in the correct order. Dependent tasks branch from their parent's branch to create stacked PRs."""

    # Default help response
    return """**How can I help?**

I can answer questions about this project:

- **"Summarize"** - Get an overview of all tasks
- **"Why this approach?"** - Understand the architecture decisions
- **"Improvements?"** - Get suggestions for the project
- **"Status"** - See current progress with visual progress bar
- **"List tasks"** - View all tasks and their status
- **"Show PRs"** - View created pull requests
- **"Dependencies"** - Understand the task graph

Ask me anything about the project!"""


# ============================================================================
# DASHBOARD HTML
# ============================================================================

def get_dashboard_html() -> str:
    """Get the dashboard HTML."""
    return """
<!DOCTYPE html>
<html>
<head>
    <meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
    <meta http-equiv="Pragma" content="no-cache">
    <meta http-equiv="Expires" content="0">
    <title>Aether</title>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        :root {
            --bg-primary: #0d1117;
            --bg-secondary: #161b22;
            --bg-tertiary: #1c2128;
            --bg-hover: #21262d;
            --border-primary: #30363d;
            --border-secondary: #21262d;
            --text-primary: #e6edf3;
            --text-secondary: #8b949e;
            --text-muted: #6e7681;
            --accent-green: #3fb950;
            --accent-red: #f85149;
            --accent-blue: #58a6ff;
            --accent-purple: #a371f7;
            --accent-orange: #d29922;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif;
            background: var(--bg-primary);
            color: var(--text-primary);
            font-size: 14px;
            line-height: 1.5;
            height: 100vh;
            overflow: hidden;
        }

        .app-container {
            display: flex;
            height: 100vh;
        }

        /* Left Sidebar */
        .sidebar {
            width: 260px;
            background: var(--bg-secondary);
            border-right: 1px solid var(--border-primary);
            display: flex;
            flex-direction: column;
            flex-shrink: 0;
        }

        .sidebar-header {
            padding: 12px 16px;
            border-bottom: 1px solid var(--border-primary);
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .sidebar-header svg {
            width: 20px;
            height: 20px;
            color: var(--text-secondary);
        }

        .sidebar-header h1 {
            font-size: 14px;
            font-weight: 600;
            color: var(--text-primary);
        }

        .sidebar-section {
            padding: 8px 0;
        }

        .sidebar-section-header {
            padding: 6px 16px;
            font-size: 12px;
            font-weight: 500;
            color: var(--text-muted);
            display: flex;
            align-items: center;
            justify-content: space-between;
        }

        .sidebar-item {
            padding: 8px 16px;
            display: flex;
            align-items: center;
            gap: 10px;
            cursor: pointer;
            color: var(--text-secondary);
            transition: all 0.15s ease;
        }

        .sidebar-item:hover {
            background: var(--bg-hover);
            color: var(--text-primary);
        }

        .sidebar-item.active {
            background: var(--bg-hover);
            color: var(--text-primary);
        }

        .sidebar-item-icon {
            width: 16px;
            height: 16px;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .sidebar-item-content {
            flex: 1;
            min-width: 0;
        }

        .sidebar-item-title {
            font-size: 13px;
            font-weight: 500;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .sidebar-item-meta {
            font-size: 11px;
            color: var(--text-muted);
            display: flex;
            align-items: center;
            gap: 6px;
            margin-top: 2px;
        }

        .sidebar-item-badge {
            display: flex;
            align-items: center;
            gap: 4px;
            font-size: 11px;
            font-weight: 500;
        }

        .badge-green {
            color: var(--accent-green);
        }

        .badge-red {
            color: var(--accent-red);
        }

        .sidebar-item-shortcut {
            font-size: 11px;
            color: var(--text-muted);
            background: var(--bg-tertiary);
            padding: 2px 6px;
            border-radius: 4px;
            font-family: monospace;
        }

        .sidebar-footer {
            margin-top: auto;
            padding: 12px 16px;
            border-top: 1px solid var(--border-primary);
        }

        .sidebar-footer-item {
            padding: 6px 0;
            display: flex;
            align-items: center;
            gap: 10px;
            color: var(--text-secondary);
            cursor: pointer;
            font-size: 13px;
        }

        .sidebar-footer-item:hover {
            color: var(--text-primary);
        }

        /* Main Content */
        .main-content {
            flex: 1;
            display: flex;
            flex-direction: column;
            min-width: 0;
        }

        .main-header {
            padding: 0 16px;
            height: 48px;
            border-bottom: 1px solid var(--border-primary);
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: var(--bg-secondary);
        }

        .header-left {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .thread-title {
            font-size: 14px;
            font-weight: 600;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .thread-title svg {
            color: var(--accent-purple);
        }

        .branch-selector {
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 4px 10px;
            background: var(--bg-tertiary);
            border: 1px solid var(--border-primary);
            border-radius: 6px;
            font-size: 12px;
            color: var(--text-secondary);
            cursor: pointer;
        }

        .branch-selector:hover {
            border-color: var(--border-secondary);
            color: var(--text-primary);
        }

        .header-right {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .status-badge {
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 4px 12px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: 500;
        }

        .status-badge.ready {
            background: rgba(63, 185, 80, 0.15);
            color: var(--accent-green);
        }

        .status-badge.running {
            background: rgba(210, 153, 34, 0.15);
            color: var(--accent-orange);
        }

        .status-badge.failed {
            background: rgba(248, 81, 73, 0.15);
            color: var(--accent-red);
        }

        .btn {
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 6px 12px;
            border-radius: 6px;
            font-size: 12px;
            font-weight: 500;
            cursor: pointer;
            border: 1px solid transparent;
            transition: all 0.15s ease;
        }

        .btn-primary {
            background: var(--accent-green);
            color: #fff;
        }

        .btn-primary:hover {
            background: #2ea043;
        }

        .btn-secondary {
            background: var(--bg-tertiary);
            border-color: var(--border-primary);
            color: var(--text-primary);
        }

        .btn-secondary:hover {
            background: var(--bg-hover);
        }

        /* Tabs */
        .tabs {
            display: flex;
            align-items: center;
            gap: 4px;
            padding: 0 16px;
            background: var(--bg-secondary);
            border-bottom: 1px solid var(--border-primary);
        }

        .tab {
            padding: 10px 14px;
            font-size: 13px;
            color: var(--text-secondary);
            cursor: pointer;
            border-bottom: 2px solid transparent;
            transition: all 0.15s ease;
            display: flex;
            align-items: center;
            gap: 6px;
        }

        .tab:hover {
            color: var(--text-primary);
        }

        .tab.active {
            color: var(--text-primary);
            border-bottom-color: var(--accent-orange);
        }

        .tab-icon {
            font-size: 14px;
        }

        .tab-add {
            padding: 10px 12px;
            color: var(--text-muted);
        }

        .tab-add:hover {
            color: var(--text-primary);
        }

        /* Content Area */
        .content-area {
            flex: 1;
            overflow-y: auto;
            padding: 20px;
        }

        .message-card {
            background: var(--bg-tertiary);
            border: 1px solid var(--border-primary);
            border-radius: 8px;
            margin-bottom: 16px;
            overflow: hidden;
        }

        .message-card.error {
            border-color: var(--accent-red);
            background: rgba(248, 81, 73, 0.08);
        }

        .message-card-header {
            padding: 10px 14px;
            font-size: 13px;
            color: var(--text-secondary);
            border-bottom: 1px solid var(--border-primary);
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .message-card-content {
            padding: 14px;
        }

        .error-text {
            color: var(--accent-red);
            font-family: 'SF Mono', 'Consolas', monospace;
            font-size: 13px;
        }

        .highlight {
            background: rgba(88, 166, 255, 0.2);
            color: var(--accent-blue);
            padding: 2px 6px;
            border-radius: 4px;
            font-family: monospace;
            font-size: 12px;
        }

        /* Collapsible Section */
        .collapsible {
            margin-bottom: 12px;
        }

        .collapsible-header {
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 8px 0;
            cursor: pointer;
            color: var(--text-secondary);
        }

        .collapsible-header:hover {
            color: var(--text-primary);
        }

        .collapsible-icon {
            transition: transform 0.15s ease;
        }

        .collapsible.open .collapsible-icon {
            transform: rotate(90deg);
        }

        .collapsible-title {
            font-size: 13px;
        }

        .collapsible-meta {
            display: flex;
            align-items: center;
            gap: 8px;
            margin-left: auto;
        }

        .collapsible-meta span {
            color: var(--text-muted);
            font-size: 12px;
        }

        .collapsible-content {
            display: none;
            padding: 12px 0 12px 20px;
        }

        .collapsible.open .collapsible-content {
            display: block;
        }

        /* Summary Section */
        .summary-section {
            margin-top: 20px;
        }

        .summary-section h2 {
            font-size: 20px;
            font-weight: 600;
            margin-bottom: 12px;
        }

        .summary-section h3 {
            font-size: 16px;
            font-weight: 600;
            margin: 16px 0 8px 0;
        }

        .summary-section p {
            color: var(--text-secondary);
            margin-bottom: 12px;
            line-height: 1.6;
        }

        .summary-section ol {
            padding-left: 20px;
            color: var(--text-secondary);
        }

        .summary-section li {
            margin-bottom: 8px;
            line-height: 1.6;
        }

        .summary-section strong {
            color: var(--text-primary);
        }

        /* Right Panel */
        .right-panel {
            width: 300px;
            background: var(--bg-secondary);
            border-left: 1px solid var(--border-primary);
            display: flex;
            flex-direction: column;
            flex-shrink: 0;
        }

        .right-panel-tabs {
            display: flex;
            align-items: center;
            padding: 0 12px;
            border-bottom: 1px solid var(--border-primary);
        }

        .right-panel-tab {
            padding: 10px 12px;
            font-size: 12px;
            font-weight: 500;
            color: var(--text-secondary);
            cursor: pointer;
        }

        .right-panel-tab.active {
            color: var(--text-primary);
        }

        .right-panel-tab-count {
            background: var(--bg-tertiary);
            color: var(--text-muted);
            padding: 1px 6px;
            border-radius: 10px;
            font-size: 11px;
            margin-left: 6px;
        }

        .right-panel-content {
            flex: 1;
            overflow-y: auto;
        }

        .file-list {
            padding: 8px 0;
        }

        .file-item {
            padding: 6px 14px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            cursor: pointer;
            font-size: 12px;
        }

        .file-item:hover {
            background: var(--bg-hover);
        }

        .file-item-path {
            color: var(--text-secondary);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .file-item-stats {
            display: flex;
            align-items: center;
            gap: 4px;
            font-size: 11px;
            flex-shrink: 0;
            margin-left: 8px;
        }

        .file-stat-add {
            color: var(--accent-green);
        }

        .file-stat-del {
            color: var(--accent-red);
        }

        /* Bottom Bar */
        .bottom-bar {
            background: var(--bg-secondary);
            border-top: 1px solid var(--border-primary);
        }

        .terminal-tabs {
            display: flex;
            align-items: center;
            padding: 0 12px;
            border-bottom: 1px solid var(--border-primary);
        }

        .terminal-tab {
            padding: 8px 14px;
            font-size: 12px;
            color: var(--text-secondary);
            cursor: pointer;
        }

        .terminal-tab.active {
            color: var(--text-primary);
        }

        .terminal-tab-add {
            padding: 8px 10px;
            color: var(--text-muted);
        }

        .input-area {
            padding: 12px 16px;
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .input-field {
            flex: 1;
            background: var(--bg-tertiary);
            border: 1px solid var(--border-primary);
            border-radius: 8px;
            padding: 10px 14px;
            color: var(--text-primary);
            font-size: 13px;
            font-family: inherit;
        }

        .input-field:focus {
            outline: none;
            border-color: var(--accent-blue);
        }

        .input-field::placeholder {
            color: var(--text-muted);
        }

        .input-actions {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .model-selector {
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 6px 10px;
            background: var(--bg-tertiary);
            border: 1px solid var(--border-primary);
            border-radius: 6px;
            font-size: 12px;
            color: var(--text-secondary);
            cursor: pointer;
        }

        .model-dot {
            width: 8px;
            height: 8px;
            background: var(--accent-purple);
            border-radius: 50%;
        }

        /* Task Graph Container */
        .task-graph-container {
            position: relative;
            min-height: 400px;
            padding: 20px;
        }

        .task-graph-svg {
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            pointer-events: none;
            z-index: 0;
        }

        .task-graph-svg path {
            fill: none;
            stroke: var(--border-primary);
            stroke-width: 2;
            opacity: 0.6;
        }

        .task-graph-svg path.active {
            stroke: var(--accent-green);
            opacity: 1;
            stroke-dasharray: 5, 5;
            animation: flowingDash 1s linear infinite;
        }

        @keyframes flowingDash {
            to {
                stroke-dashoffset: -10;
            }
        }

        /* Task nodes grid */
        .task-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
            gap: 20px;
            margin-top: 16px;
            position: relative;
            z-index: 1;
        }

        .task-node {
            background: var(--bg-tertiary);
            border: 1px solid var(--border-primary);
            border-radius: 12px;
            padding: 16px;
            transition: all 0.3s ease;
            position: relative;
            overflow: hidden;
        }

        .task-node::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: var(--text-muted);
            transition: all 0.3s ease;
        }

        .task-node:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 25px rgba(0, 0, 0, 0.3);
            border-color: var(--text-muted);
        }

        /* Completed state - Green glow */
        .task-node.completed {
            border-color: rgba(63, 185, 80, 0.3);
        }

        .task-node.completed::before {
            background: linear-gradient(90deg, var(--accent-green), #2ea043);
        }

        .task-node.completed:hover {
            box-shadow: 0 8px 25px rgba(63, 185, 80, 0.2);
        }

        /* Running state - Animated glow effect */
        .task-node.running, .task-node.in_progress {
            border-color: rgba(63, 185, 80, 0.5);
            animation: runningGlow 2s ease-in-out infinite;
        }

        .task-node.running::before, .task-node.in_progress::before {
            background: linear-gradient(90deg, var(--accent-green), #00ff88, var(--accent-green));
            background-size: 200% 100%;
            animation: shimmer 2s linear infinite;
        }

        .task-node.running::after, .task-node.in_progress::after {
            content: '';
            position: absolute;
            top: -50%;
            left: -50%;
            right: -50%;
            bottom: -50%;
            background: radial-gradient(circle, rgba(63, 185, 80, 0.15) 0%, transparent 70%);
            animation: pulseHalo 2s ease-in-out infinite;
            pointer-events: none;
            z-index: -1;
        }

        @keyframes runningGlow {
            0%, 100% {
                box-shadow: 0 0 20px rgba(63, 185, 80, 0.3), 0 0 40px rgba(63, 185, 80, 0.1);
            }
            50% {
                box-shadow: 0 0 30px rgba(63, 185, 80, 0.5), 0 0 60px rgba(63, 185, 80, 0.2);
            }
        }

        @keyframes shimmer {
            0% { background-position: 200% 0; }
            100% { background-position: -200% 0; }
        }

        @keyframes pulseHalo {
            0%, 100% {
                transform: scale(0.8);
                opacity: 0.5;
            }
            50% {
                transform: scale(1.1);
                opacity: 0.8;
            }
        }

        /* Failed state - Red glow */
        .task-node.failed {
            border-color: rgba(248, 81, 73, 0.5);
            animation: failedPulse 3s ease-in-out infinite;
        }

        .task-node.failed::before {
            background: linear-gradient(90deg, var(--accent-red), #ff6b6b);
        }

        .task-node.failed:hover {
            box-shadow: 0 8px 25px rgba(248, 81, 73, 0.3);
        }

        @keyframes failedPulse {
            0%, 100% {
                box-shadow: 0 0 15px rgba(248, 81, 73, 0.2);
            }
            50% {
                box-shadow: 0 0 25px rgba(248, 81, 73, 0.4);
            }
        }

        /* Pending state */
        .task-node.pending {
            opacity: 0.7;
        }

        .task-node.pending::before {
            background: var(--text-muted);
        }

        .task-node-header {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            margin-bottom: 10px;
        }

        .task-node-title {
            font-weight: 600;
            font-size: 14px;
            line-height: 1.4;
        }

        .task-node-status {
            font-size: 11px;
            padding: 4px 10px;
            border-radius: 12px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }

        .task-node-status.completed {
            background: rgba(63, 185, 80, 0.2);
            color: var(--accent-green);
        }

        .task-node-status.running, .task-node-status.in_progress {
            background: rgba(63, 185, 80, 0.2);
            color: var(--accent-green);
            animation: statusPulse 1.5s ease-in-out infinite;
        }

        @keyframes statusPulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.6; }
        }

        .task-node-status.failed {
            background: rgba(248, 81, 73, 0.2);
            color: var(--accent-red);
        }

        .task-node-status.pending {
            background: var(--bg-hover);
            color: var(--text-muted);
        }

        .task-node-meta {
            font-size: 12px;
            color: var(--text-secondary);
            margin-bottom: 12px;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .task-node-meta .role-badge {
            background: var(--bg-hover);
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            color: var(--accent-purple);
        }

        .task-node-footer {
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 11px;
            color: var(--text-muted);
            padding-top: 12px;
            border-top: 1px solid var(--border-primary);
            margin-top: 12px;
        }

        .task-node-deps {
            display: flex;
            align-items: center;
            gap: 4px;
            font-size: 11px;
            color: var(--text-muted);
            margin-top: 8px;
        }

        .task-node-deps svg {
            opacity: 0.6;
        }

        /* Running indicator dot */
        .running-indicator {
            display: inline-flex;
            align-items: center;
            gap: 6px;
        }

        .running-dot {
            width: 8px;
            height: 8px;
            background: var(--accent-green);
            border-radius: 50%;
            animation: runningDot 1s ease-in-out infinite;
        }

        @keyframes runningDot {
            0%, 100% {
                transform: scale(1);
                box-shadow: 0 0 0 0 rgba(63, 185, 80, 0.7);
            }
            50% {
                transform: scale(1.2);
                box-shadow: 0 0 0 8px rgba(63, 185, 80, 0);
            }
        }

        /* Git branch items */
        .branch-list {
            margin-top: 12px;
        }

        .branch-item {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 10px 14px;
            background: var(--bg-tertiary);
            border: 1px solid var(--border-primary);
            border-radius: 6px;
            margin-bottom: 8px;
        }

        .branch-item:hover {
            border-color: var(--border-secondary);
        }

        .branch-icon {
            color: var(--accent-purple);
        }

        .branch-info {
            flex: 1;
        }

        .branch-name {
            font-size: 13px;
            font-weight: 500;
            font-family: monospace;
        }

        .branch-parent {
            font-size: 11px;
            color: var(--text-muted);
            margin-top: 2px;
        }

        .branch-pr {
            font-size: 12px;
            color: var(--accent-blue);
            text-decoration: none;
        }

        .branch-pr:hover {
            text-decoration: underline;
        }

        /* Chat Panel */
        .chat-panel {
            position: fixed;
            top: 0;
            right: -400px;
            width: 400px;
            height: 100vh;
            background: var(--bg-secondary);
            border-left: 1px solid var(--border-primary);
            display: flex;
            flex-direction: column;
            z-index: 1000;
            transition: right 0.3s ease;
            box-shadow: -4px 0 20px rgba(0, 0, 0, 0.3);
        }

        .chat-panel.open {
            right: 0;
        }

        .chat-panel-header {
            padding: 16px;
            border-bottom: 1px solid var(--border-primary);
            display: flex;
            align-items: center;
            justify-content: space-between;
            background: var(--bg-tertiary);
        }

        .chat-panel-title {
            font-size: 14px;
            font-weight: 600;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .chat-panel-title svg {
            color: var(--accent-purple);
        }

        .chat-panel-close {
            background: none;
            border: none;
            color: var(--text-muted);
            cursor: pointer;
            padding: 4px;
            border-radius: 4px;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .chat-panel-close:hover {
            background: var(--bg-hover);
            color: var(--text-primary);
        }

        .chat-task-context {
            padding: 16px;
            border-bottom: 1px solid var(--border-primary);
            background: var(--bg-primary);
        }

        .chat-task-name {
            font-size: 14px;
            font-weight: 600;
            margin-bottom: 8px;
            color: var(--text-primary);
        }

        .chat-task-meta {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 10px;
        }

        .chat-task-badge {
            font-size: 11px;
            padding: 3px 8px;
            border-radius: 4px;
            background: var(--bg-tertiary);
        }

        .chat-task-badge.role {
            color: var(--accent-purple);
        }

        .chat-task-badge.status-completed {
            background: rgba(63, 185, 80, 0.2);
            color: var(--accent-green);
        }

        .chat-task-badge.status-running {
            background: rgba(210, 153, 34, 0.2);
            color: var(--accent-orange);
        }

        .chat-task-badge.status-failed {
            background: rgba(248, 81, 73, 0.2);
            color: var(--accent-red);
        }

        .chat-task-badge.status-pending {
            color: var(--text-muted);
        }

        .chat-task-desc {
            font-size: 12px;
            color: var(--text-secondary);
            line-height: 1.5;
        }

        .chat-messages {
            flex: 1;
            overflow-y: auto;
            padding: 16px;
            display: flex;
            flex-direction: column;
            gap: 12px;
        }

        .chat-message {
            max-width: 85%;
            padding: 10px 14px;
            border-radius: 12px;
            font-size: 13px;
            line-height: 1.5;
        }

        .chat-message.user {
            align-self: flex-end;
            background: var(--accent-blue);
            color: #fff;
            border-bottom-right-radius: 4px;
        }

        .chat-message.assistant {
            align-self: flex-start;
            background: var(--bg-tertiary);
            border: 1px solid var(--border-primary);
            border-bottom-left-radius: 4px;
        }

        .chat-message.system {
            align-self: center;
            background: transparent;
            color: var(--text-muted);
            font-size: 12px;
            padding: 6px 12px;
        }

        .chat-message-time {
            font-size: 10px;
            color: var(--text-muted);
            margin-top: 4px;
            opacity: 0.7;
        }

        .chat-message.user .chat-message-time {
            color: rgba(255, 255, 255, 0.7);
        }

        .chat-typing {
            display: flex;
            align-items: center;
            gap: 6px;
            padding: 10px 14px;
            color: var(--text-muted);
            font-size: 13px;
        }

        .chat-typing-dots {
            display: flex;
            gap: 3px;
        }

        .chat-typing-dot {
            width: 6px;
            height: 6px;
            background: var(--text-muted);
            border-radius: 50%;
            animation: typingBounce 1.4s ease-in-out infinite;
        }

        .chat-typing-dot:nth-child(2) {
            animation-delay: 0.2s;
        }

        .chat-typing-dot:nth-child(3) {
            animation-delay: 0.4s;
        }

        @keyframes typingBounce {
            0%, 60%, 100% { transform: translateY(0); }
            30% { transform: translateY(-4px); }
        }

        .chat-input-area {
            padding: 12px 16px;
            border-top: 1px solid var(--border-primary);
            background: var(--bg-tertiary);
        }

        .chat-suggestions {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            margin-bottom: 10px;
        }

        .chat-suggestion {
            font-size: 11px;
            padding: 5px 10px;
            background: var(--bg-secondary);
            border: 1px solid var(--border-primary);
            border-radius: 14px;
            color: var(--text-secondary);
            cursor: pointer;
            transition: all 0.15s ease;
        }

        .chat-suggestion:hover {
            background: var(--bg-hover);
            color: var(--text-primary);
            border-color: var(--accent-blue);
        }

        .chat-input-row {
            display: flex;
            gap: 8px;
        }

        .chat-input {
            flex: 1;
            background: var(--bg-secondary);
            border: 1px solid var(--border-primary);
            border-radius: 8px;
            padding: 10px 14px;
            color: var(--text-primary);
            font-size: 13px;
            font-family: inherit;
            resize: none;
            min-height: 40px;
            max-height: 120px;
        }

        .chat-input:focus {
            outline: none;
            border-color: var(--accent-blue);
        }

        .chat-input::placeholder {
            color: var(--text-muted);
        }

        .chat-send-btn {
            background: var(--accent-blue);
            border: none;
            border-radius: 8px;
            padding: 10px 14px;
            color: #fff;
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            transition: all 0.15s ease;
        }

        .chat-send-btn:hover {
            background: #4a9eff;
        }

        .chat-send-btn:disabled {
            opacity: 0.5;
            cursor: not-allowed;
        }

        /* Overlay when chat is open */
        .chat-overlay {
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: rgba(0, 0, 0, 0.4);
            z-index: 999;
            opacity: 0;
            visibility: hidden;
            transition: all 0.3s ease;
        }

        .chat-overlay.open {
            opacity: 1;
            visibility: visible;
        }

        /* Make task nodes clickable */
        .task-node {
            cursor: pointer;
        }

        .task-node:active {
            transform: scale(0.98);
        }

        /* Chat indicator on task nodes */
        .task-chat-indicator {
            position: absolute;
            top: 12px;
            right: 12px;
            width: 28px;
            height: 28px;
            background: var(--bg-hover);
            border-radius: 6px;
            display: flex;
            align-items: center;
            justify-content: center;
            opacity: 0;
            transition: all 0.2s ease;
            color: var(--text-muted);
        }

        .task-node:hover .task-chat-indicator {
            opacity: 1;
        }

        .task-node:hover .task-chat-indicator:hover {
            background: var(--accent-blue);
            color: #fff;
        }

        /* Project Chat in Right Panel */
        .project-chat-messages {
            flex: 1;
            overflow-y: auto;
            padding: 12px;
            display: flex;
            flex-direction: column;
            gap: 10px;
            min-height: 0;
        }

        .project-chat-messages .chat-message {
            max-width: 95%;
            padding: 8px 12px;
            font-size: 12px;
        }

        .project-chat-input-area {
            padding: 10px 12px;
            border-top: 1px solid var(--border-primary);
            background: var(--bg-tertiary);
        }

        .project-chat-suggestions {
            display: flex;
            flex-wrap: wrap;
            gap: 4px;
            margin-bottom: 8px;
        }

        .project-chat-suggestions .chat-suggestion {
            font-size: 10px;
            padding: 4px 8px;
        }

        #project-chat-panel .chat-input {
            font-size: 12px;
            padding: 8px 10px;
        }

        #project-chat-panel .chat-send-btn {
            padding: 8px 10px;
        }

        /* Right panel tab styling for Chat */
        .right-panel-tab {
            display: flex;
            align-items: center;
        }

        /* Runs Table - Professional List View */
        .runs-table {
            width: 100%;
            border-collapse: collapse;
        }

        .runs-table-header {
            display: grid;
            grid-template-columns: 32px 1fr 100px 70px 90px 80px;
            padding: 12px 20px;
            border-bottom: 1px solid var(--border-primary);
            font-size: 11px;
            font-weight: 500;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.5px;
            position: sticky;
            top: 0;
            background: var(--bg-primary);
            z-index: 10;
        }

        .runs-table-body {
            display: flex;
            flex-direction: column;
        }

        .run-row {
            display: grid;
            grid-template-columns: 32px 1fr 100px 70px 90px 80px;
            padding: 16px 20px;
            border-bottom: 1px solid var(--border-secondary);
            align-items: center;
            cursor: pointer;
            transition: all 0.15s ease;
        }

        .run-row:hover {
            background: var(--bg-hover);
        }

        .run-row:last-child {
            border-bottom: none;
        }

        .run-status-indicator {
            width: 8px;
            height: 8px;
            border-radius: 50%;
        }

        .run-status-indicator.completed {
            background: var(--accent-green);
        }

        .run-status-indicator.failed {
            background: var(--accent-red);
        }

        .run-status-indicator.running {
            background: var(--accent-orange);
            animation: pulse 2s ease-in-out infinite;
        }

        .run-title-cell {
            display: flex;
            flex-direction: column;
            gap: 3px;
            min-width: 0;
            padding-right: 20px;
        }

        .run-title {
            font-size: 13px;
            font-weight: 500;
            color: var(--text-primary);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .run-subtitle {
            font-size: 11px;
            color: var(--text-muted);
            font-family: 'SF Mono', Monaco, monospace;
        }

        .run-tasks-cell {
            font-size: 13px;
            color: var(--text-secondary);
            font-variant-numeric: tabular-nums;
        }

        .run-tasks-cell .completed {
            color: var(--accent-green);
        }

        .run-tasks-cell .failed {
            color: var(--accent-red);
            font-size: 11px;
            margin-left: 4px;
        }

        .run-tasks-cell .total {
            color: var(--text-muted);
        }

        .run-prs-cell {
            font-size: 13px;
            color: var(--text-secondary);
            display: flex;
            align-items: center;
            gap: 4px;
        }

        .run-prs-cell svg {
            width: 14px;
            height: 14px;
            color: var(--text-muted);
        }

        .run-prs-cell.has-prs {
            color: var(--accent-blue);
        }

        .run-prs-cell.has-prs svg {
            color: var(--accent-blue);
        }

        .run-prs-cell.empty {
            color: var(--text-muted);
        }

        .run-status-badge {
            font-size: 11px;
            padding: 3px 8px;
            border-radius: 4px;
            font-weight: 500;
            text-align: center;
            display: inline-block;
        }

        .run-status-badge.completed {
            background: rgba(63, 185, 80, 0.12);
            color: var(--accent-green);
        }

        .run-status-badge.failed {
            background: rgba(248, 81, 73, 0.12);
            color: var(--accent-red);
        }

        .run-status-badge.running {
            background: rgba(210, 153, 34, 0.12);
            color: var(--accent-orange);
        }

        .run-date-cell {
            font-size: 12px;
            color: var(--text-muted);
            text-align: right;
        }

        .runs-empty-state {
            text-align: center;
            padding: 80px 20px;
            color: var(--text-muted);
        }

        .runs-empty-state svg {
            width: 48px;
            height: 48px;
            margin-bottom: 16px;
            opacity: 0.3;
        }

        .runs-empty-state h3 {
            font-size: 14px;
            font-weight: 500;
            color: var(--text-secondary);
            margin-bottom: 6px;
        }

        .runs-empty-state p {
            font-size: 13px;
        }

        /* Scrollbar */
        ::-webkit-scrollbar {
            width: 8px;
            height: 8px;
        }

        ::-webkit-scrollbar-track {
            background: transparent;
        }

        ::-webkit-scrollbar-thumb {
            background: var(--border-primary);
            border-radius: 4px;
        }

        ::-webkit-scrollbar-thumb:hover {
            background: var(--text-muted);
        }

        /* Animations */
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }

        .pulse {
            animation: pulse 2s ease-in-out infinite;
        }

        /* Empty state */
        .empty-state {
            text-align: center;
            padding: 40px 20px;
            color: var(--text-muted);
        }

        .empty-state svg {
            width: 48px;
            height: 48px;
            margin-bottom: 16px;
            opacity: 0.5;
        }

        .empty-state h3 {
            font-size: 14px;
            font-weight: 500;
            color: var(--text-secondary);
            margin-bottom: 8px;
        }

        .empty-state p {
            font-size: 13px;
        }
    </style>
</head>
<body>
    <div class="app-container">
        <!-- Left Sidebar -->
        <div class="sidebar">
            <div class="sidebar-header">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <circle cx="12" cy="12" r="10"/>
                    <path d="M12 6v6l4 2"/>
                </svg>
                <h1>Aether</h1>
            </div>

            <div class="sidebar-section">
                <div class="sidebar-item" onclick="showSection('home')">
                    <div class="sidebar-item-icon">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
                        </svg>
                    </div>
                    <span class="sidebar-item-title">Home</span>
                </div>
            </div>

            <div class="sidebar-section">
                <div class="sidebar-section-header">
                    <span>Threads</span>
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M12 5v14M5 12h14"/>
                    </svg>
                </div>
                <div id="thread-list">
                    <!-- Thread items will be populated here -->
                </div>
            </div>

            <div class="sidebar-footer">
                <div class="sidebar-footer-item">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <circle cx="12" cy="12" r="3"/>
                        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/>
                    </svg>
                    <span>Settings</span>
                </div>
            </div>
        </div>

        <!-- Main Content -->
        <div class="main-content">
            <div class="main-header">
                <div class="header-left">
                    <div class="thread-title">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/>
                            <polyline points="14 2 14 8 20 8"/>
                        </svg>
                        <span id="current-thread-title">No thread selected</span>
                    </div>
                    <div class="branch-selector" id="branch-selector">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <line x1="6" y1="3" x2="6" y2="15"/>
                            <circle cx="18" cy="6" r="3"/>
                            <circle cx="6" cy="18" r="3"/>
                            <path d="M18 9a9 9 0 0 1-9 9"/>
                        </svg>
                        <span>main</span>
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polyline points="6 9 12 15 18 9"/>
                        </svg>
                    </div>
                </div>
                <div class="header-right">
                    <div class="status-badge ready" id="status-badge">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <circle cx="12" cy="12" r="10"/>
                            <polyline points="12 6 12 12 16 14"/>
                        </svg>
                        <span id="status-text">Ready</span>
                    </div>
                    <button class="btn btn-secondary" onclick="pauseThread()">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <rect x="6" y="4" width="4" height="16"/>
                            <rect x="14" y="4" width="4" height="16"/>
                        </svg>
                        Pause
                    </button>
                    <button class="btn btn-primary" onclick="approveThread()">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <polyline points="20 6 9 17 4 12"/>
                        </svg>
                        Approve
                    </button>
                </div>
            </div>

            <div class="tabs">
                <div class="tab active" onclick="switchTab('tasks')">
                    <span class="tab-icon">◉</span>
                    Task Graph
                </div>
                <div class="tab" onclick="switchTab('git')">
                    <span class="tab-icon">⎇</span>
                    Git Stack
                </div>
                <div class="tab" onclick="switchTab('logs')">
                    <span class="tab-icon">▤</span>
                    Activity
                </div>
                <div class="tab tab-add">+</div>
            </div>

            <div class="content-area" id="content-area">
                <!-- Home View - All Runs -->
                <div id="home-content">
                    <div class="runs-table">
                        <div class="runs-table-header">
                            <span></span>
                            <span>Project</span>
                            <span>Tasks</span>
                            <span>PRs</span>
                            <span>Status</span>
                            <span style="text-align: right;">Created</span>
                        </div>
                        <div class="runs-table-body" id="runs-list"></div>
                    </div>
                </div>

                <div id="tasks-content" style="display: none;">
                    <div class="empty-state" id="empty-state">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                            <path d="M12 2L2 7l10 5 10-5-10-5z"/>
                            <path d="M2 17l10 5 10-5"/>
                            <path d="M2 12l10 5 10-5"/>
                        </svg>
                        <h3>No thread loaded</h3>
                        <p>Enter a thread ID below to get started</p>
                    </div>
                    <div id="dag-container" class="task-grid" style="display: none;"></div>
                </div>

                <div id="git-content" style="display: none;">
                    <h3 style="font-size: 14px; font-weight: 600; margin-bottom: 12px;">Branch Stack</h3>
                    <div id="git-stack" class="branch-list"></div>
                </div>

                <div id="logs-content" style="display: none;">
                    <h3 style="font-size: 14px; font-weight: 600; margin-bottom: 12px;">Activity Log</h3>
                    <div id="activity-log"></div>
                </div>
            </div>

            <div class="bottom-bar">
                <div class="terminal-tabs">
                    <div class="terminal-tab active">Run</div>
                    <div class="terminal-tab">Terminal</div>
                    <div class="terminal-tab terminal-tab-add">+</div>
                    <div style="margin-left: auto; display: flex; align-items: center; gap: 8px; padding: 8px;">
                        <span style="font-size: 12px; color: var(--text-muted);">⌘L to focus</span>
                    </div>
                </div>
                <div class="input-area">
                    <input type="text" class="input-field" id="thread-input" placeholder="Enter thread ID (e.g., LIN-123_20240115_143022)">
                    <div class="input-actions">
                        <div class="model-selector">
                            <span class="model-dot"></span>
                            <span>Aether v1</span>
                        </div>
                        <button class="btn btn-primary" onclick="loadThread()">
                            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                <line x1="22" y1="2" x2="11" y2="13"/>
                                <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                            </svg>
                            Load
                        </button>
                    </div>
                </div>
            </div>
        </div>

        <!-- Right Panel -->
        <div class="right-panel">
            <div class="right-panel-tabs">
                <div class="right-panel-tab active" onclick="switchRightTab('stats')">
                    Stats
                    <span class="right-panel-tab-count" id="stats-count">0</span>
                </div>
                <div class="right-panel-tab" onclick="switchRightTab('files')">Files</div>
                <div class="right-panel-tab" onclick="switchRightTab('project-chat')">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin-right: 4px;">
                        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
                    </svg>
                    Chat
                </div>
            </div>
            <div class="right-panel-content">
                <div class="file-list" id="stats-panel">
                    <div class="file-item">
                        <span class="file-item-path">Total Tasks</span>
                        <span class="file-item-stats">
                            <span id="total-tasks">0</span>
                        </span>
                    </div>
                    <div class="file-item">
                        <span class="file-item-path">Completed</span>
                        <span class="file-item-stats">
                            <span class="file-stat-add" id="completed-tasks">+0</span>
                        </span>
                    </div>
                    <div class="file-item">
                        <span class="file-item-path">Failed</span>
                        <span class="file-item-stats">
                            <span class="file-stat-del" id="failed-tasks">-0</span>
                        </span>
                    </div>
                    <div class="file-item">
                        <span class="file-item-path">Execution Time</span>
                        <span class="file-item-stats">
                            <span id="exec-time">0s</span>
                        </span>
                    </div>
                </div>
                <div id="files-panel" style="display: none;">
                    <div class="file-list" id="modified-files"></div>
                </div>
                <div id="project-chat-panel" style="display: none; height: 100%; flex-direction: column;">
                    <div class="project-chat-messages" id="project-chat-messages">
                        <div class="chat-message system">
                            Ask questions about this project
                        </div>
                    </div>
                    <div class="project-chat-input-area">
                        <div class="project-chat-suggestions">
                            <span class="chat-suggestion" onclick="sendProjectSuggestion('Summarize this project')">Summarize</span>
                            <span class="chat-suggestion" onclick="sendProjectSuggestion('Why was it done this way?')">Why this way?</span>
                            <span class="chat-suggestion" onclick="sendProjectSuggestion('What could be improved?')">Improvements?</span>
                        </div>
                        <div class="chat-input-row">
                            <textarea class="chat-input" id="project-chat-input" placeholder="Ask about the project..." rows="1" onkeydown="handleProjectChatKeydown(event)"></textarea>
                            <button class="chat-send-btn" onclick="sendProjectChatMessage()">
                                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                    <line x1="22" y1="2" x2="11" y2="13"/>
                                    <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                                </svg>
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <!-- Chat Overlay -->
    <div class="chat-overlay" id="chat-overlay" onclick="closeChatPanel()"></div>

    <!-- Chat Panel -->
    <div class="chat-panel" id="chat-panel">
        <div class="chat-panel-header">
            <div class="chat-panel-title">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
                </svg>
                <span>Task Chat</span>
            </div>
            <button class="chat-panel-close" onclick="closeChatPanel()">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <line x1="18" y1="6" x2="6" y2="18"/>
                    <line x1="6" y1="6" x2="18" y2="18"/>
                </svg>
            </button>
        </div>

        <div class="chat-task-context" id="chat-task-context">
            <div class="chat-task-name" id="chat-task-name">Select a task</div>
            <div class="chat-task-meta" id="chat-task-meta"></div>
            <div class="chat-task-desc" id="chat-task-desc">Click on a task in the graph to chat about it.</div>
        </div>

        <div class="chat-messages" id="chat-messages">
            <div class="chat-message system">
                Click on a task to start chatting
            </div>
        </div>

        <div class="chat-input-area">
            <div class="chat-suggestions" id="chat-suggestions">
                <span class="chat-suggestion" onclick="sendSuggestion('What does this task do?')">What does this task do?</span>
                <span class="chat-suggestion" onclick="sendSuggestion('How can I help?')">How can I help?</span>
                <span class="chat-suggestion" onclick="sendSuggestion('Show the code changes')">Show code changes</span>
            </div>
            <div class="chat-input-row">
                <textarea class="chat-input" id="chat-input" placeholder="Ask about this task..." rows="1" onkeydown="handleChatKeydown(event)"></textarea>
                <button class="chat-send-btn" id="chat-send-btn" onclick="sendChatMessage()">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <line x1="22" y1="2" x2="11" y2="13"/>
                        <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                    </svg>
                </button>
            </div>
        </div>
    </div>

    <script>
        let currentThreadId = null;
        let ws = null;
        let currentTab = 'tasks';
        let currentChatTask = null;
        let chatHistory = {};  // Store chat history per task

        // Chat Panel Functions
        function openChatPanel(taskId) {
            const task = window.dagNodes?.find(n => n.id === taskId);
            if (!task) return;

            currentChatTask = task;

            // Update task context
            document.getElementById('chat-task-name').textContent = task.label || task.id;

            const statusClass = task.status === 'completed' ? 'status-completed' :
                               task.status === 'in_progress' || task.status === 'running' ? 'status-running' :
                               task.status === 'failed' ? 'status-failed' : 'status-pending';

            document.getElementById('chat-task-meta').innerHTML = `
                <span class="chat-task-badge role">${task.role || 'Task'}</span>
                <span class="chat-task-badge ${statusClass}">${task.status || 'pending'}</span>
                <span class="chat-task-badge">Complexity: ${task.complexity || '?'}/10</span>
            `;

            // Build description
            let descHtml = `<strong>Task ID:</strong> ${task.id}`;
            if (task.pr_number) {
                descHtml += `<br><strong>PR:</strong> <a href="${task.pr_url}" target="_blank" style="color: var(--accent-blue);">#${task.pr_number}</a>`;
            }
            if (task.branch_name) {
                descHtml += `<br><strong>Branch:</strong> <code style="background: var(--bg-tertiary); padding: 2px 6px; border-radius: 3px;">${task.branch_name}</code>`;
            }
            if (task.error) {
                descHtml += `<br><span style="color: var(--accent-red);"><strong>Error:</strong> ${task.error}</span>`;
            }
            document.getElementById('chat-task-desc').innerHTML = descHtml;

            // Load or initialize chat history for this task
            if (!chatHistory[taskId]) {
                chatHistory[taskId] = [];
                // Add initial system message
                addChatMessage('system', `Chat started for task: ${task.label || task.id}`);
            } else {
                // Restore chat history
                const messagesContainer = document.getElementById('chat-messages');
                messagesContainer.innerHTML = '';
                chatHistory[taskId].forEach(msg => {
                    addChatMessageToDOM(msg.type, msg.content, msg.time);
                });
            }

            // Update suggestions based on task status
            updateChatSuggestions(task);

            // Open panel
            document.getElementById('chat-panel').classList.add('open');
            document.getElementById('chat-overlay').classList.add('open');

            // Focus input
            setTimeout(() => document.getElementById('chat-input').focus(), 300);
        }

        function closeChatPanel() {
            document.getElementById('chat-panel').classList.remove('open');
            document.getElementById('chat-overlay').classList.remove('open');
        }

        function updateChatSuggestions(task) {
            const suggestions = document.getElementById('chat-suggestions');
            let suggestionsHtml = '';

            if (task.status === 'failed') {
                suggestionsHtml = `
                    <span class="chat-suggestion" onclick="sendSuggestion('Why did this task fail?')">Why did it fail?</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('How can I fix this error?')">How to fix?</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('Show the error logs')">Show error logs</span>
                `;
            } else if (task.status === 'completed') {
                suggestionsHtml = `
                    <span class="chat-suggestion" onclick="sendSuggestion('What changes were made?')">What changed?</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('Review the code')">Review code</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('Are there any tests?')">Check tests</span>
                `;
            } else if (task.status === 'in_progress' || task.status === 'running') {
                suggestionsHtml = `
                    <span class="chat-suggestion" onclick="sendSuggestion('What is happening now?')">Current progress?</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('How long will it take?')">Time estimate?</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('Show live output')">Show output</span>
                `;
            } else {
                suggestionsHtml = `
                    <span class="chat-suggestion" onclick="sendSuggestion('What does this task do?')">What does it do?</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('What are the dependencies?')">Dependencies?</span>
                    <span class="chat-suggestion" onclick="sendSuggestion('Start this task')">Start task</span>
                `;
            }

            suggestions.innerHTML = suggestionsHtml;
        }

        function sendSuggestion(text) {
            document.getElementById('chat-input').value = text;
            sendChatMessage();
        }

        function handleChatKeydown(event) {
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                sendChatMessage();
            }
        }

        async function sendChatMessage() {
            const input = document.getElementById('chat-input');
            const message = input.value.trim();

            if (!message || !currentChatTask) return;

            // Clear input
            input.value = '';

            // Add user message
            addChatMessage('user', message);

            // Show typing indicator
            showTypingIndicator();

            try {
                // Send to backend API
                const response = await fetch('/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        thread_id: currentThreadId,
                        task_id: currentChatTask.id,
                        message: message,
                        task_context: currentChatTask
                    })
                });

                hideTypingIndicator();

                if (response.ok) {
                    const data = await response.json();
                    addChatMessage('assistant', data.response);
                } else {
                    // Fallback for demo - simulate response
                    simulateResponse(message);
                }
            } catch (error) {
                hideTypingIndicator();
                // Fallback response for demo
                simulateResponse(message);
            }
        }

        function simulateResponse(userMessage) {
            // Demo responses based on message content
            let response = '';
            const task = currentChatTask;

            if (userMessage.toLowerCase().includes('what') && userMessage.toLowerCase().includes('do')) {
                response = `This task "${task.label}" is a ${task.role || 'general'} task with complexity ${task.complexity}/10. It's currently ${task.status || 'pending'}.`;
            } else if (userMessage.toLowerCase().includes('fail') || userMessage.toLowerCase().includes('error')) {
                if (task.error) {
                    response = `The task failed with error: "${task.error}". This might be due to a configuration issue or missing dependencies. Would you like me to suggest some fixes?`;
                } else {
                    response = `This task hasn't failed. It's currently ${task.status || 'pending'}.`;
                }
            } else if (userMessage.toLowerCase().includes('change') || userMessage.toLowerCase().includes('code')) {
                if (task.pr_number) {
                    response = `You can view the code changes in PR #${task.pr_number}. The changes were made on branch "${task.branch_name}".`;
                } else {
                    response = `No PR has been created for this task yet. The task is ${task.status || 'pending'}.`;
                }
            } else if (userMessage.toLowerCase().includes('depend')) {
                response = `This task ${task.dependencies?.length > 0 ? 'depends on: ' + task.dependencies.join(', ') : 'has no dependencies and can run independently'}.`;
            } else if (userMessage.toLowerCase().includes('progress') || userMessage.toLowerCase().includes('status')) {
                response = `Current status: ${task.status || 'pending'}. ${task.status === 'in_progress' ? 'The agent is actively working on this task.' : task.status === 'completed' ? 'This task has been completed successfully.' : 'This task is waiting to be executed.'}`;
            } else {
                response = `I understand you're asking about "${task.label}". This ${task.role || 'task'} is currently ${task.status || 'pending'}. Is there something specific you'd like to know about it?`;
            }

            addChatMessage('assistant', response);
        }

        function addChatMessage(type, content) {
            const time = new Date().toLocaleTimeString();

            // Store in history
            if (currentChatTask) {
                if (!chatHistory[currentChatTask.id]) {
                    chatHistory[currentChatTask.id] = [];
                }
                chatHistory[currentChatTask.id].push({ type, content, time });
            }

            addChatMessageToDOM(type, content, time);
        }

        function addChatMessageToDOM(type, content, time) {
            const messagesContainer = document.getElementById('chat-messages');
            const messageDiv = document.createElement('div');
            messageDiv.className = `chat-message ${type}`;

            if (type === 'system') {
                messageDiv.textContent = content;
            } else {
                // Parse basic markdown
                const formattedContent = parseMarkdown(content);
                messageDiv.innerHTML = `
                    <div>${formattedContent}</div>
                    <div class="chat-message-time">${time}</div>
                `;
            }

            messagesContainer.appendChild(messageDiv);
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }

        function parseMarkdown(text) {
            // Convert code blocks
            text = text.replace(/```([\\s\\S]*?)```/g, '<pre style="background: var(--bg-primary); padding: 8px; border-radius: 4px; margin: 8px 0; overflow-x: auto; font-size: 12px;">$1</pre>');
            // Convert inline code
            text = text.replace(/`([^`]+)`/g, '<code style="background: var(--bg-primary); padding: 2px 6px; border-radius: 3px; font-size: 12px;">$1</code>');
            // Convert bold
            text = text.replace(/\\*\\*([^*]+)\\*\\*/g, '<strong>$1</strong>');
            // Convert line breaks
            text = text.replace(/\\n/g, '<br>');
            // Convert bullet points
            text = text.replace(/^- (.+)$/gm, '<li style="margin-left: 16px;">$1</li>');
            // Convert numbered lists
            text = text.replace(/^(\\d+)\\. (.+)$/gm, '<li style="margin-left: 16px;">$2</li>');
            return text;
        }

        function showTypingIndicator() {
            const messagesContainer = document.getElementById('chat-messages');
            const typingDiv = document.createElement('div');
            typingDiv.className = 'chat-typing';
            typingDiv.id = 'typing-indicator';
            typingDiv.innerHTML = `
                <div class="chat-typing-dots">
                    <span class="chat-typing-dot"></span>
                    <span class="chat-typing-dot"></span>
                    <span class="chat-typing-dot"></span>
                </div>
                <span>Aether is thinking...</span>
            `;
            messagesContainer.appendChild(typingDiv);
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }

        function hideTypingIndicator() {
            const indicator = document.getElementById('typing-indicator');
            if (indicator) indicator.remove();
        }

        // Close chat panel with Escape key
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') {
                closeChatPanel();
            }
        });

        // Project Chat Functions
        let projectChatHistory = [];
        let currentRightTab = 'stats';

        function switchRightTab(tab) {
            currentRightTab = tab;

            // Update tab active states
            document.querySelectorAll('.right-panel-tab').forEach((t, i) => {
                t.classList.remove('active');
                if ((tab === 'stats' && i === 0) || (tab === 'files' && i === 1) || (tab === 'project-chat' && i === 2)) {
                    t.classList.add('active');
                }
            });

            // Show/hide panels
            document.getElementById('stats-panel').style.display = tab === 'stats' ? 'block' : 'none';
            document.getElementById('files-panel').style.display = tab === 'files' ? 'block' : 'none';
            document.getElementById('project-chat-panel').style.display = tab === 'project-chat' ? 'flex' : 'none';

            // Focus input if chat tab
            if (tab === 'project-chat') {
                setTimeout(() => document.getElementById('project-chat-input').focus(), 100);
            }
        }

        function sendProjectSuggestion(text) {
            document.getElementById('project-chat-input').value = text;
            sendProjectChatMessage();
        }

        function handleProjectChatKeydown(event) {
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                sendProjectChatMessage();
            }
        }

        async function sendProjectChatMessage() {
            const input = document.getElementById('project-chat-input');
            const message = input.value.trim();

            if (!message) return;

            // Clear input
            input.value = '';

            // Add user message
            addProjectChatMessage('user', message);

            // Show typing indicator
            showProjectTypingIndicator();

            try {
                // Send to backend API
                const response = await fetch('/api/project-chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        thread_id: currentThreadId,
                        message: message,
                        project_context: {
                            nodes: window.dagNodes || [],
                            edges: window.dagEdges || []
                        }
                    })
                });

                hideProjectTypingIndicator();

                if (response.ok) {
                    const data = await response.json();
                    addProjectChatMessage('assistant', data.response);
                } else {
                    simulateProjectResponse(message);
                }
            } catch (error) {
                hideProjectTypingIndicator();
                simulateProjectResponse(message);
            }
        }

        function simulateProjectResponse(userMessage) {
            const nodes = window.dagNodes || [];
            const edges = window.dagEdges || [];
            const completed = nodes.filter(n => n.status === 'completed').length;
            const failed = nodes.filter(n => n.status === 'failed').length;
            const pending = nodes.filter(n => n.status === 'pending').length;

            let response = '';
            const msgLower = userMessage.toLowerCase();

            if (msgLower.includes('summar')) {
                const roles = [...new Set(nodes.map(n => n.role))];
                const roleBreakdown = roles.map(role => {
                    const count = nodes.filter(n => n.role === role).length;
                    return '- ' + role + ': ' + count + ' task(s)';
                }).join('\\n');

                response = '**Project Summary**\\n\\n' +
                    'This project contains **' + nodes.length + ' tasks** with the following status:\\n' +
                    '- Completed: **' + completed + '**\\n' +
                    '- Failed: **' + failed + '**\\n' +
                    '- Pending: **' + pending + '**\\n\\n' +
                    '**Tasks breakdown by role:**\\n' + roleBreakdown + '\\n\\n' +
                    'The task graph has **' + edges.length + ' dependencies** defining the execution order.';
            } else if (msgLower.includes('why') || msgLower.includes('approach') || msgLower.includes('this way')) {
                const roles = [...new Set(nodes.map(n => n.role))].join(', ');
                response = '**Why This Approach?**\\n\\n' +
                    'The project was decomposed into ' + nodes.length + ' tasks to enable:\\n\\n' +
                    '1. **Parallel Execution** - Tasks without dependencies can run simultaneously\\n' +
                    '2. **Stacked PRs** - Each task creates its own branch and PR for easy review\\n' +
                    '3. **Specialized Agents** - Different roles (' + roles + ') handle different concerns\\n' +
                    '4. **Incremental Progress** - Smaller, focused changes are easier to review and merge\\n\\n' +
                    'This approach follows best practices for large feature development.';
            } else if (msgLower.includes('improve') || msgLower.includes('better') || msgLower.includes('suggestion')) {
                const suggestions = [];
                if (failed > 0) suggestions.push('- Fix the **' + failed + ' failed task(s)** before proceeding');
                if (nodes.some(n => n.complexity > 7)) suggestions.push('- Consider breaking down high-complexity tasks further');
                if (edges.length === 0 && nodes.length > 1) suggestions.push('- Add dependencies between related tasks');
                if (!suggestions.length) suggestions.push('- The current structure looks good!');

                response = '**Improvement Suggestions**\\n\\n' + suggestions.join('\\n') + '\\n\\n' +
                    '**General recommendations:**\\n' +
                    '- Ensure all tasks have proper test coverage\\n' +
                    '- Review PRs in dependency order\\n' +
                    '- Consider adding documentation tasks';
            } else if (msgLower.includes('status') || msgLower.includes('progress')) {
                const percent = nodes.length > 0 ? Math.round((completed / nodes.length) * 100) : 0;
                let statusMsg = 'Execution is in progress...';
                if (failed > 0) statusMsg = '**Attention:** ' + failed + ' task(s) need to be fixed.';
                else if (completed === nodes.length && nodes.length > 0) statusMsg = '**All tasks completed successfully!**';

                response = '**Project Progress: ' + percent + '%**\\n\\n' +
                    '- Completed: ' + completed + '/' + nodes.length + ' tasks\\n' +
                    '- Failed: ' + failed + ' tasks\\n' +
                    '- Pending: ' + pending + ' tasks\\n\\n' + statusMsg;
            } else if (msgLower.includes('task') && (msgLower.includes('list') || msgLower.includes('all'))) {
                const taskList = nodes.map(n => {
                    const statusIcon = n.status === 'completed' ? '[done]' : n.status === 'failed' ? '[failed]' : n.status === 'in_progress' ? '[running]' : '[pending]';
                    return statusIcon + ' **' + n.label + '** (' + n.role + ')';
                }).join('\\n');
                response = '**All Tasks**\\n\\n' + taskList;
            } else if (msgLower.includes('pr') || msgLower.includes('pull request')) {
                const prs = nodes.filter(n => n.pr_number);
                if (prs.length > 0) {
                    const prList = prs.map(n => '- PR #' + n.pr_number + ': **' + n.label + '**').join('\\n');
                    response = '**Pull Requests**\\n\\n' + prList + '\\n\\nTotal: **' + prs.length + ' PRs** created';
                } else {
                    response = 'No pull requests have been created yet. PRs are created when tasks complete successfully.';
                }
            } else {
                response = '**How can I help?**\\n\\n' +
                    'Try asking:\\n' +
                    '- **"Summarize"** - Get project overview\\n' +
                    '- **"Why this approach?"** - Understand decisions\\n' +
                    '- **"Improvements?"** - Get suggestions\\n' +
                    '- **"Status"** - See progress\\n' +
                    '- **"List tasks"** - View all tasks\\n' +
                    '- **"Show PRs"** - View pull requests';
            }

            addProjectChatMessage('assistant', response);
        }

        function addProjectChatMessage(type, content) {
            const time = new Date().toLocaleTimeString();
            projectChatHistory.push({ type, content, time });

            const messagesContainer = document.getElementById('project-chat-messages');
            const messageDiv = document.createElement('div');
            messageDiv.className = `chat-message ${type}`;

            if (type === 'system') {
                messageDiv.textContent = content;
            } else {
                const formattedContent = parseMarkdown(content);
                messageDiv.innerHTML = `
                    <div>${formattedContent}</div>
                    <div class="chat-message-time">${time}</div>
                `;
            }

            messagesContainer.appendChild(messageDiv);
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }

        function showProjectTypingIndicator() {
            const messagesContainer = document.getElementById('project-chat-messages');
            const typingDiv = document.createElement('div');
            typingDiv.className = 'chat-typing';
            typingDiv.id = 'project-typing-indicator';
            typingDiv.innerHTML = `
                <div class="chat-typing-dots">
                    <span class="chat-typing-dot"></span>
                    <span class="chat-typing-dot"></span>
                    <span class="chat-typing-dot"></span>
                </div>
                <span>Thinking...</span>
            `;
            messagesContainer.appendChild(typingDiv);
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        }

        function hideProjectTypingIndicator() {
            const indicator = document.getElementById('project-typing-indicator');
            if (indicator) indicator.remove();
        }

        // Connect to WebSocket
        function connectWebSocket() {
            const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                logActivity(`WebSocket: ${data.type || 'message'}`);

                if (data.type === 'approval' || data.type === 'pause') {
                    loadThread();
                }
            };

            ws.onclose = () => {
                logActivity('Reconnecting...');
                setTimeout(connectWebSocket, 3000);
            };
        }

        connectWebSocket();

        // Load all runs on page load
        loadAllRuns();

        // Auto-load thread from URL parameter
        const urlParams = new URLSearchParams(window.location.search);
        const threadIdFromUrl = urlParams.get('thread_id');
        if (threadIdFromUrl) {
            document.getElementById('thread-input').value = threadIdFromUrl;
            selectRun(threadIdFromUrl);
        }

        async function loadAllRuns() {
            const container = document.getElementById('runs-list');
            const threadList = document.getElementById('thread-list');

            if (!container) return;

            try {
                const response = await fetch('/api/threads');
                if (!response.ok) {
                    container.innerHTML = '<div class="runs-empty-state"><h3>Error loading runs</h3><p>API returned ' + response.status + '</p></div>';
                    return;
                }
                const data = await response.json();

                if (!data.threads || data.threads.length === 0) {
                    container.innerHTML = '<div class="runs-empty-state"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg><h3>No runs yet</h3><p>Start a new run with the CLI to see it here</p></div>';
                    return;
                }

                let html = '';
                let sidebarHtml = '';

                for (const thread of data.threads) {
                    const statusClass = thread.status === 'completed' ? 'completed' :
                                       thread.status === 'failed' ? 'failed' : 'running';
                    const statusLabel = thread.status === 'completed' ? 'Completed' :
                                       thread.status === 'failed' ? 'Failed' : 'Running';
                    const totalTasks = thread.completed_count + thread.failed_count + (thread.task_count - thread.completed_count - thread.failed_count);

                    // Format date nicely
                    const createdDate = new Date(thread.created_at);
                    const now = new Date();
                    const diffMs = now - createdDate;
                    const diffMins = Math.floor(diffMs / 60000);
                    const diffHours = Math.floor(diffMs / 3600000);
                    const diffDays = Math.floor(diffMs / 86400000);

                    let dateStr;
                    if (diffMins < 1) dateStr = 'Just now';
                    else if (diffMins < 60) dateStr = diffMins + 'm ago';
                    else if (diffHours < 24) dateStr = diffHours + 'h ago';
                    else if (diffDays < 7) dateStr = diffDays + 'd ago';
                    else dateStr = createdDate.toLocaleDateString();

                    // Table row - clean professional design
                    const taskDisplay = thread.failed_count > 0
                        ? `<span class="completed">${thread.completed_count}</span><span class="total">/${thread.task_count || totalTasks}</span><span class="failed">${thread.failed_count} failed</span>`
                        : `<span class="completed">${thread.completed_count}</span><span class="total">/${thread.task_count || totalTasks}</span>`;

                    const prDisplay = thread.pr_count > 0
                        ? `<svg viewBox="0 0 16 16" fill="currentColor"><path d="M5 3.25a.75.75 0 1 1-1.5 0 .75.75 0 0 1 1.5 0Zm0 2.122a2.25 2.25 0 1 0-1.5 0v.878A2.25 2.25 0 0 0 5.75 8.5h1.5v2.128a2.251 2.251 0 1 0 1.5 0V8.5h1.5a2.25 2.25 0 0 0 2.25-2.25v-.878a2.25 2.25 0 1 0-1.5 0v.878a.75.75 0 0 1-.75.75h-4.5a.75.75 0 0 1-.75-.75v-.878Z"/></svg>${thread.pr_count}`
                        : '-';

                    const rowHtml = `
                        <div class="run-row" onclick="selectRun('${thread.thread_id}')">
                            <div class="run-status-indicator ${statusClass}"></div>
                            <div class="run-title-cell">
                                <span class="run-title">${thread.ticket_title || thread.ticket_id}</span>
                                <span class="run-subtitle">${thread.ticket_id}</span>
                            </div>
                            <div class="run-tasks-cell">${taskDisplay}</div>
                            <div class="run-prs-cell ${thread.pr_count > 0 ? 'has-prs' : 'empty'}">${prDisplay}</div>
                            <div><span class="run-status-badge ${statusClass}">${statusLabel}</span></div>
                            <div class="run-date-cell">${dateStr}</div>
                        </div>
                    `;
                    html += rowHtml;

                    // Sidebar item
                    const sidebarItem = `
                        <div class="sidebar-item" data-thread-id="${thread.thread_id}" onclick="selectRun('${thread.thread_id}')">
                            <div class="sidebar-item-icon">
                                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                    <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/>
                                </svg>
                            </div>
                            <div class="sidebar-item-content">
                                <div class="sidebar-item-title">${thread.ticket_id}</div>
                                <div class="sidebar-item-meta">
                                    <span class="sidebar-item-badge">
                                        <span class="badge-green">+${thread.completed_count}</span>
                                        <span class="badge-red">-${thread.failed_count}</span>
                                    </span>
                                </div>
                            </div>
                        </div>
                    `;
                    sidebarHtml += sidebarItem;
                }

                container.innerHTML = html;
                if (threadList) threadList.innerHTML = sidebarHtml;
            } catch (error) {
                console.error('Failed to load runs:', error);
                if (container) {
                    container.innerHTML = '<div class="runs-empty-state"><h3>Error loading runs</h3><p>' + error.message + '</p></div>';
                }
            }
        }

        function showSection(section) {
            const homeContent = document.getElementById('home-content');
            const tasksContent = document.getElementById('tasks-content');
            const gitContent = document.getElementById('git-content');
            const logsContent = document.getElementById('logs-content');

            // Hide all
            homeContent.style.display = 'none';
            tasksContent.style.display = 'none';
            gitContent.style.display = 'none';
            logsContent.style.display = 'none';

            if (section === 'home') {
                homeContent.style.display = 'block';
                document.getElementById('current-thread-title').textContent = 'All Runs';
                currentThreadId = null;
                loadAllRuns();
            }
        }

        function selectRun(threadId) {
            document.getElementById('thread-input').value = threadId;
            document.getElementById('home-content').style.display = 'none';
            document.getElementById('tasks-content').style.display = 'block';
            loadThread();
        }

        function switchTab(tab) {
            currentTab = tab;
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelector(`.tab:nth-child(${tab === 'tasks' ? 1 : tab === 'git' ? 2 : 3})`).classList.add('active');

            document.getElementById('home-content').style.display = 'none';
            document.getElementById('tasks-content').style.display = tab === 'tasks' ? 'block' : 'none';
            document.getElementById('git-content').style.display = tab === 'git' ? 'block' : 'none';
            document.getElementById('logs-content').style.display = tab === 'logs' ? 'block' : 'none';
        }

        async function loadThread() {
            const threadId = document.getElementById('thread-input').value.trim();
            if (!threadId) {
                return;
            }

            currentThreadId = threadId;
            logActivity(`Loading thread: ${threadId}`);

            try {
                const response = await fetch(`/api/threads/${threadId}`);
                if (!response.ok) throw new Error('Thread not found');

                const data = await response.json();
                displayThreadStatus(data);
                loadDAG(threadId);
                loadGitStack(threadId);

                document.getElementById('empty-state').style.display = 'none';
                document.getElementById('dag-container').style.display = 'grid';

                // Add to sidebar
                addThreadToSidebar(threadId, data);

                logActivity('Thread loaded successfully');
            } catch (error) {
                logActivity(`Error: ${error.message}`);
            }
        }

        function addThreadToSidebar(threadId, data) {
            const threadList = document.getElementById('thread-list');
            const existingItem = document.querySelector(`[data-thread-id="${threadId}"]`);

            if (!existingItem) {
                const item = document.createElement('div');
                item.className = 'sidebar-item active';
                item.setAttribute('data-thread-id', threadId);
                item.onclick = () => {
                    document.getElementById('thread-input').value = threadId;
                    loadThread();
                };

                const shortId = threadId.split('_')[0] || threadId.substring(0, 12);
                const stats = `+${data.successful_tasks || 0} -${data.failed_tasks || 0}`;

                item.innerHTML = `
                    <div class="sidebar-item-icon">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2z"/>
                        </svg>
                    </div>
                    <div class="sidebar-item-content">
                        <div class="sidebar-item-title">${shortId}</div>
                        <div class="sidebar-item-meta">
                            <span class="sidebar-item-badge">
                                <span class="badge-green">+${data.successful_tasks || 0}</span>
                                <span class="badge-red">-${data.failed_tasks || 0}</span>
                            </span>
                        </div>
                    </div>
                `;

                threadList.insertBefore(item, threadList.firstChild);
            }
        }

        function displayThreadStatus(data) {
            document.getElementById('current-thread-title').textContent = data.ticket_id || data.thread_id;

            const statusBadge = document.getElementById('status-badge');
            const statusText = document.getElementById('status-text');

            statusBadge.className = 'status-badge ' + (data.status === 'completed' ? 'ready' : data.status === 'failed' ? 'failed' : 'running');
            statusText.textContent = data.status || 'Unknown';

            document.getElementById('total-tasks').textContent = data.total_tasks || 0;
            document.getElementById('completed-tasks').textContent = '+' + (data.successful_tasks || 0);
            document.getElementById('failed-tasks').textContent = '-' + (data.failed_tasks || 0);
            document.getElementById('exec-time').textContent = data.total_time_seconds ? `${data.total_time_seconds.toFixed(1)}s` : '0s';
            document.getElementById('stats-count').textContent = data.total_tasks || 0;
        }

        async function loadDAG(threadId) {
            try {
                const response = await fetch(`/api/threads/${threadId}/dag`);
                const data = await response.json();

                const container = document.getElementById('dag-container');

                if (!data.nodes || data.nodes.length === 0) {
                    container.innerHTML = '<div class="empty-state"><p>No tasks in this thread</p></div>';
                    return;
                }

                // Store nodes for edge rendering
                window.dagNodes = data.nodes;
                window.dagEdges = data.edges || [];

                let html = '';
                for (const node of data.nodes) {
                    const statusClass = node.status || 'pending';
                    const statusLabel = node.status === 'in_progress' ? 'Running' :
                                       node.status === 'completed' ? 'Done' :
                                       node.status === 'failed' ? 'Failed' : 'Pending';

                    // Find dependencies for this node
                    const deps = data.edges ? data.edges.filter(e => e.target === node.id).map(e => e.source) : [];
                    const depsHtml = deps.length > 0 ? `
                        <div class="task-node-deps">
                            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                <polyline points="17 1 21 5 17 9"/>
                                <path d="M3 11V9a4 4 0 0 1 4-4h14"/>
                            </svg>
                            <span>Depends on ${deps.length} task${deps.length > 1 ? 's' : ''}</span>
                        </div>
                    ` : '';

                    // Running indicator
                    const runningIndicator = (node.status === 'in_progress' || node.status === 'running') ? `
                        <div class="running-indicator">
                            <span class="running-dot"></span>
                            <span>Executing...</span>
                        </div>
                    ` : '';

                    html += `
                        <div class="task-node ${statusClass}" data-node-id="${node.id}" id="node-${node.id}" onclick="openChatPanel('${node.id}')" title="Click to chat about this task">
                            <div class="task-chat-indicator">
                                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
                                </svg>
                            </div>
                            <div class="task-node-header">
                                <span class="task-node-title">${node.label}</span>
                                <span class="task-node-status ${statusClass}">${statusLabel}</span>
                            </div>
                            <div class="task-node-meta">
                                <span class="role-badge">${node.role}</span>
                                <span>Complexity: ${node.complexity}/10</span>
                            </div>
                            ${runningIndicator}
                            ${node.error ? `
                                <div style="font-size: 11px; color: var(--accent-red); margin-top: 8px; padding: 10px; background: rgba(248, 81, 73, 0.1); border-radius: 6px; border-left: 3px solid var(--accent-red);">
                                    <strong>Error:</strong> ${node.error}
                                </div>
                            ` : ''}
                            ${depsHtml}
                            ${node.pr_number ? `
                                <div style="margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border-primary);">
                                    <a href="${node.pr_url}" target="_blank" class="branch-pr" style="display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; background: rgba(88, 166, 255, 0.1); border-radius: 6px; text-decoration: none;">
                                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                            <circle cx="18" cy="18" r="3"/>
                                            <circle cx="6" cy="6" r="3"/>
                                            <path d="M13 6h3a2 2 0 0 1 2 2v7"/>
                                            <line x1="6" y1="9" x2="6" y2="21"/>
                                        </svg>
                                        <span>PR #${node.pr_number}</span>
                                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="opacity: 0.6;">
                                            <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>
                                            <polyline points="15 3 21 3 21 9"/>
                                            <line x1="10" y1="14" x2="21" y2="3"/>
                                        </svg>
                                    </a>
                                </div>
                            ` : ''}
                            <div class="task-node-footer">
                                <span>${node.id}</span>
                                ${node.status === 'completed' ? `
                                    <span style="color: var(--accent-green);">
                                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align: middle;">
                                            <polyline points="20 6 9 17 4 12"/>
                                        </svg>
                                        Complete
                                    </span>
                                ` : ''}
                            </div>
                        </div>
                    `;
                }

                container.innerHTML = html;

                // Render edges after a short delay to let nodes position
                setTimeout(() => renderEdges(), 100);

            } catch (error) {
                logActivity(`DAG load error: ${error.message}`);
            }
        }

        function renderEdges() {
            // Remove existing SVG
            const existingSvg = document.querySelector('.task-graph-svg');
            if (existingSvg) existingSvg.remove();

            if (!window.dagEdges || window.dagEdges.length === 0) return;

            const container = document.getElementById('dag-container');
            const containerRect = container.getBoundingClientRect();

            // Create SVG overlay
            const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
            svg.setAttribute('class', 'task-graph-svg');
            svg.style.position = 'absolute';
            svg.style.top = '0';
            svg.style.left = '0';
            svg.style.width = '100%';
            svg.style.height = '100%';
            svg.style.pointerEvents = 'none';
            svg.style.zIndex = '0';

            // Draw edges
            for (const edge of window.dagEdges) {
                const sourceNode = document.getElementById(`node-${edge.source}`);
                const targetNode = document.getElementById(`node-${edge.target}`);

                if (!sourceNode || !targetNode) continue;

                const sourceRect = sourceNode.getBoundingClientRect();
                const targetRect = targetNode.getBoundingClientRect();

                // Calculate relative positions
                const x1 = sourceRect.left - containerRect.left + sourceRect.width / 2;
                const y1 = sourceRect.top - containerRect.top + sourceRect.height;
                const x2 = targetRect.left - containerRect.left + targetRect.width / 2;
                const y2 = targetRect.top - containerRect.top;

                // Create curved path
                const midY = (y1 + y2) / 2;
                const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
                path.setAttribute('d', `M ${x1} ${y1} C ${x1} ${midY}, ${x2} ${midY}, ${x2} ${y2}`);

                // Check if source is completed for active edge styling
                const sourceData = window.dagNodes.find(n => n.id === edge.source);
                if (sourceData && sourceData.status === 'completed') {
                    path.setAttribute('class', 'active');
                }

                svg.appendChild(path);

                // Add arrow marker at end
                const arrow = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
                arrow.setAttribute('points', `${x2-5},${y2-8} ${x2+5},${y2-8} ${x2},${y2}`);
                arrow.setAttribute('fill', sourceData && sourceData.status === 'completed' ? 'var(--accent-green)' : 'var(--border-primary)');
                arrow.style.opacity = '0.6';
                svg.appendChild(arrow);
            }

            container.style.position = 'relative';
            container.insertBefore(svg, container.firstChild);
        }

        // Re-render edges on window resize
        window.addEventListener('resize', () => {
            if (window.dagEdges && window.dagEdges.length > 0) {
                renderEdges();
            }
        });

        async function loadGitStack(threadId) {
            try {
                const response = await fetch(`/api/threads/${threadId}/git-stack`);
                const data = await response.json();

                const container = document.getElementById('git-stack');

                if (!data.branches || data.branches.length === 0) {
                    container.innerHTML = '<div class="empty-state"><p>No branches yet</p></div>';
                    return;
                }

                let html = '';
                for (const branch of data.branches) {
                    html += `
                        <div class="branch-item">
                            <svg class="branch-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                <line x1="6" y1="3" x2="6" y2="15"/>
                                <circle cx="18" cy="6" r="3"/>
                                <circle cx="6" cy="18" r="3"/>
                                <path d="M18 9a9 9 0 0 1-9 9"/>
                            </svg>
                            <div class="branch-info">
                                <div class="branch-name">${branch.branch_name}</div>
                                <div class="branch-parent">← ${branch.parent_branch}</div>
                            </div>
                            ${branch.pr_number ? `<a href="${branch.pr_url}" class="branch-pr" target="_blank">PR #${branch.pr_number}</a>` : ''}
                        </div>
                    `;
                }

                container.innerHTML = html;
            } catch (error) {
                logActivity(`Git stack load error: ${error.message}`);
            }
        }

        async function approveThread() {
            if (!currentThreadId) return;

            try {
                const response = await fetch(`/api/threads/${currentThreadId}/approve`, { method: 'POST' });
                if (!response.ok) throw new Error('Approval failed');
                logActivity('Thread approved');
                loadThread();
            } catch (error) {
                logActivity(`Approval error: ${error.message}`);
            }
        }

        async function pauseThread() {
            if (!currentThreadId) return;

            try {
                const response = await fetch(`/api/threads/${currentThreadId}/pause`, { method: 'POST' });
                if (!response.ok) throw new Error('Pause failed');
                logActivity('Thread paused');
                loadThread();
            } catch (error) {
                logActivity(`Pause error: ${error.message}`);
            }
        }

        function logActivity(message) {
            const log = document.getElementById('activity-log');
            const timestamp = new Date().toLocaleTimeString();
            const entry = document.createElement('div');
            entry.className = 'collapsible';
            entry.innerHTML = `
                <div class="collapsible-header">
                    <span style="color: var(--text-muted);">[${timestamp}]</span>
                    <span class="collapsible-title">${message}</span>
                </div>
            `;
            log.insertBefore(entry, log.firstChild);

            while (log.children.length > 50) {
                log.removeChild(log.lastChild);
            }
        }

        // Auto-refresh every 5 seconds
        setInterval(() => {
            if (currentThreadId) {
                loadThread();
            }
        }, 5000);

        // Keyboard shortcut
        document.addEventListener('keydown', (e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === 'l') {
                e.preventDefault();
                document.getElementById('thread-input').focus();
            }
        });
    </script>
</body>
</html>
"""


# ============================================================================
# SERVER LAUNCH
# ============================================================================

def run_dashboard(host: str = "0.0.0.0", port: int = 8000):
    """Run the dashboard server.

    Args:
        host: Host to bind to
        port: Port to bind to
    """
    print(f"🌐 Starting Aether Dashboard on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_dashboard()
