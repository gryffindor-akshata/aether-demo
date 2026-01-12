"""Linear integration for fetching tickets."""

import os
from typing import Optional, Dict, Any
from linear import LinearClient


class AetherLinearClient:
    """Client for interacting with Linear API."""

    def __init__(self, api_key: Optional[str] = None):
        """Initialize the Linear client.

        Args:
            api_key: Linear API key (defaults to LINEAR_API_KEY env var)
        """
        self.api_key = api_key or os.getenv("LINEAR_API_KEY")
        if not self.api_key:
            raise ValueError("LINEAR_API_KEY must be set")

        self.client = LinearClient(self.api_key)

    async def fetch_ticket(self, ticket_id: str) -> Dict[str, Any]:
        """Fetch a ticket from Linear.

        Args:
            ticket_id: The Linear ticket ID (e.g., "LIN-123")

        Returns:
            Dict with ticket information:
            - ticket_id: str
            - title: str
            - description: str
            - status: str
            - assignee: Optional[str]
            - labels: List[str]
        """
        # Query the issue
        issue = await self.client.issue(ticket_id)

        if not issue:
            raise ValueError(f"Ticket not found: {ticket_id}")

        return {
            "ticket_id": issue.identifier,
            "title": issue.title,
            "description": issue.description or "",
            "status": issue.state.name if issue.state else "Unknown",
            "assignee": issue.assignee.name if issue.assignee else None,
            "labels": [label.name for label in issue.labels] if issue.labels else [],
            "priority": issue.priority if hasattr(issue, "priority") else None,
            "url": issue.url if hasattr(issue, "url") else None,
        }

    async def update_ticket_status(self, ticket_id: str, status: str) -> None:
        """Update a ticket's status.

        Args:
            ticket_id: The Linear ticket ID
            status: New status
        """
        # Get the issue
        issue = await self.client.issue(ticket_id)
        if not issue:
            raise ValueError(f"Ticket not found: {ticket_id}")

        # Update status
        # Implementation depends on Linear SDK version
        # This is a placeholder
        print(f"Would update ticket {ticket_id} to status: {status}")

    async def add_comment(self, ticket_id: str, comment: str) -> None:
        """Add a comment to a ticket.

        Args:
            ticket_id: The Linear ticket ID
            comment: Comment text
        """
        # Get the issue
        issue = await self.client.issue(ticket_id)
        if not issue:
            raise ValueError(f"Ticket not found: {ticket_id}")

        # Create comment
        await self.client.create_comment(issue_id=issue.id, body=comment)

        print(f"✓ Added comment to ticket {ticket_id}")
