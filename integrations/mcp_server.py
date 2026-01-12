"""MCP (Model Context Protocol) server for codebase search and documentation.

This module provides a basic MCP server that allows AI agents to search
the codebase and read documentation. In a full implementation, this would
run as a separate server process.
"""

import os
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional
import json


class MCPServer:
    """MCP server for codebase navigation and search.

    This is a simplified implementation. A production MCP server would:
    - Run as a separate service
    - Implement the full MCP protocol
    - Support multiple search backends
    - Cache search results
    - Provide semantic search
    """

    def __init__(self, repo_path: str):
        """Initialize the MCP server.

        Args:
            repo_path: Path to the repository to index
        """
        self.repo_path = Path(repo_path)
        if not self.repo_path.exists():
            raise ValueError(f"Repository path does not exist: {repo_path}")

    async def search_code(
        self,
        query: str,
        file_pattern: Optional[str] = None,
        max_results: int = 10,
    ) -> List[Dict[str, Any]]:
        """Search for code matching a query.

        Args:
            query: Search query (keyword or regex)
            file_pattern: Optional file pattern to filter (e.g., "*.py")
            max_results: Maximum number of results to return

        Returns:
            List of search results with file path, line number, and content
        """
        results = []

        # Simple grep-like search
        # In production, use ripgrep or similar
        for file_path in self._iter_files(file_pattern):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    for line_num, line in enumerate(f, 1):
                        if query.lower() in line.lower():
                            results.append(
                                {
                                    "file": str(file_path.relative_to(self.repo_path)),
                                    "line": line_num,
                                    "content": line.rstrip(),
                                    "context": self._get_context(file_path, line_num),
                                }
                            )

                            if len(results) >= max_results:
                                return results
            except Exception:
                # Skip files that can't be read
                continue

        return results

    async def read_file(self, file_path: str) -> str:
        """Read a file from the repository.

        Args:
            file_path: Relative path to the file

        Returns:
            File contents
        """
        full_path = self.repo_path / file_path

        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        with open(full_path, "r", encoding="utf-8") as f:
            return f.read()

    async def list_files(self, pattern: Optional[str] = None) -> List[str]:
        """List files in the repository.

        Args:
            pattern: Optional glob pattern (e.g., "**/*.py")

        Returns:
            List of file paths
        """
        files = []

        for file_path in self._iter_files(pattern):
            files.append(str(file_path.relative_to(self.repo_path)))

        return files

    async def get_structure(self, max_depth: int = 3) -> Dict[str, Any]:
        """Get the repository structure as a tree.

        Args:
            max_depth: Maximum depth to traverse

        Returns:
            Tree structure as nested dict
        """
        # Simple implementation - build a tree
        tree: Dict[str, Any] = {"type": "directory", "children": {}}

        for file_path in self._iter_files():
            relative = file_path.relative_to(self.repo_path)
            parts = relative.parts

            if len(parts) > max_depth:
                continue

            current = tree["children"]
            for part in parts[:-1]:
                if part not in current:
                    current[part] = {"type": "directory", "children": {}}
                current = current[part]["children"]

            # Add file
            current[parts[-1]] = {"type": "file", "path": str(relative)}

        return tree

    def _iter_files(self, pattern: Optional[str] = None) -> List[Path]:
        """Iterate over files in the repository.

        Args:
            pattern: Optional glob pattern

        Returns:
            List of file paths
        """
        if pattern:
            return list(self.repo_path.glob(pattern))
        else:
            # Return all non-hidden files
            return [
                p
                for p in self.repo_path.rglob("*")
                if p.is_file() and not any(part.startswith(".") for part in p.parts)
            ]

    def _get_context(self, file_path: Path, line_num: int, context_lines: int = 2) -> List[str]:
        """Get context lines around a specific line.

        Args:
            file_path: Path to the file
            line_num: Line number
            context_lines: Number of lines before/after to include

        Returns:
            List of context lines
        """
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            start = max(0, line_num - context_lines - 1)
            end = min(len(lines), line_num + context_lines)

            return [line.rstrip() for line in lines[start:end]]
        except Exception:
            return []


# Example usage and testing
async def example_usage():
    """Example of how to use the MCP server."""
    # Create server instance
    server = MCPServer("/path/to/repo")

    # Search for code
    results = await server.search_code("def main", file_pattern="**/*.py")
    print(f"Found {len(results)} results")

    # Read a file
    content = await server.read_file("src/main.py")
    print(f"File content length: {len(content)}")

    # List Python files
    files = await server.list_files("**/*.py")
    print(f"Found {len(files)} Python files")

    # Get repository structure
    structure = await server.get_structure(max_depth=2)
    print(f"Repository structure: {json.dumps(structure, indent=2)}")


if __name__ == "__main__":
    asyncio.run(example_usage())
