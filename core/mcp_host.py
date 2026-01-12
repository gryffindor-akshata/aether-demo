"""MCP (Model Context Protocol) Host for Aether.

Provides codebase intelligence tools for AI agents:
- semantic_search: Find relevant code across the repository (powered by ripgrep)
- read_file: Read file contents
- list_files: List files matching pattern
- get_symbols: Extract functions/classes from files

Performance:
- Uses ripgrep (rg) for blazing-fast search when available
- Falls back to Python implementation if ripgrep not installed
- Respects .gitignore automatically via ripgrep
"""

import os
import re
import asyncio
import shutil
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from dataclasses import dataclass


@dataclass
class SearchResult:
    """A single search result."""

    file_path: str
    line_number: int
    content: str
    score: float
    context: List[str]  # Lines before and after


@dataclass
class Symbol:
    """A code symbol (function, class, etc.)."""

    name: str
    type: str  # function, class, method, variable
    file_path: str
    line_number: int
    signature: Optional[str] = None


class MCPHost:
    """Model Context Protocol host for codebase intelligence.

    Provides tools that AI agents can use to understand and navigate
    the codebase intelligently.

    Performance features:
    - Ripgrep (rg) for fast searching
    - Parallel file processing
    - Automatic .gitignore respect
    """

    def __init__(self, repo_path: str):
        """Initialize MCP host.

        Args:
            repo_path: Path to the repository
        """
        self.repo_path = Path(repo_path)

        if not self.repo_path.exists():
            raise ValueError(f"Repository path does not exist: {repo_path}")

        # Check if ripgrep is available
        self.has_ripgrep = self._check_ripgrep_available()

        if self.has_ripgrep:
            print("✓ Ripgrep detected - using high-performance search")
        else:
            print("⚠ Ripgrep not found - falling back to Python search")
            print("  Install ripgrep for better performance: https://github.com/BurntSushi/ripgrep")

        # Build index on initialization
        self.file_index: Dict[str, Dict[str, Any]] = {}
        self.symbol_index: Dict[str, List[Symbol]] = {}

        # Run async initialization
        asyncio.run(self._async_init())

    def _check_ripgrep_available(self) -> bool:
        """Check if ripgrep (rg) executable is available on the system.

        Returns:
            True if ripgrep is installed and accessible
        """
        return shutil.which("rg") is not None

    async def _async_init(self) -> None:
        """Async initialization - build index."""
        await self._build_index()

    async def _build_index(self) -> None:
        """Build keyword and symbol index for the repository.

        Uses ripgrep for fast file listing if available.
        """
        print(f"🔍 Building codebase index for {self.repo_path}...")

        indexed_files = 0

        # Get list of code files
        if self.has_ripgrep:
            # Use ripgrep for fast file listing
            code_files = await self._list_files_ripgrep()
        else:
            # Fallback to Python glob
            code_files = self._list_files_python()

        # Index each file
        for file_path in code_files:
            try:
                full_path = self.repo_path / file_path

                if not full_path.exists() or full_path.is_dir():
                    continue

                # Read file content
                with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()

                # Extract keywords (simple word tokenization)
                words = set(re.findall(r'\b\w+\b', content.lower()))

                self.file_index[file_path] = {
                    "path": file_path,
                    "size": len(content),
                    "lines": content.count('\n') + 1,
                    "keywords": words,
                    "content": content,
                }

                # Extract symbols
                symbols = self._extract_symbols(file_path, content)
                if symbols:
                    self.symbol_index[file_path] = symbols

                indexed_files += 1

            except Exception as e:
                print(f"  ⚠ Could not index {file_path}: {e}")

        print(f"✓ Indexed {indexed_files} files with {len(self.symbol_index)} symbol files")

    async def _list_files_ripgrep(self) -> List[str]:
        """List code files using ripgrep --files.

        Returns:
            List of relative file paths
        """
        try:
            # Use rg --files to list all files (respects .gitignore)
            # Filter by common code extensions
            process = await asyncio.create_subprocess_exec(
                "rg",
                "--files",
                "--type-add", "code:*.{py,js,ts,tsx,jsx,java,go,rs,c,cpp,h,hpp,rb,php}",
                "--type", "code",
                cwd=str(self.repo_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=30.0  # 30 second timeout
            )

            if process.returncode == 0:
                # Parse output - one file per line
                files = stdout.decode("utf-8").strip().split("\n")
                return [f for f in files if f]
            else:
                print(f"⚠ ripgrep --files failed: {stderr.decode()}")
                return self._list_files_python()

        except asyncio.TimeoutError:
            print("⚠ ripgrep --files timeout, falling back to Python")
            return self._list_files_python()
        except Exception as e:
            print(f"⚠ ripgrep error: {e}, falling back to Python")
            return self._list_files_python()

    def _list_files_python(self) -> List[str]:
        """Fallback: List code files using Python pathlib.

        Returns:
            List of relative file paths
        """
        skip_patterns = {
            ".git", "__pycache__", "node_modules", ".venv", "venv",
            "build", "dist", ".egg-info", ".pytest_cache",
        }

        code_extensions = {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".c", ".cpp", ".h", ".hpp", ".rb", ".php"}

        files = []
        for file_path in self.repo_path.rglob("*"):
            # Skip directories
            if file_path.is_dir():
                continue

            # Skip if any parent matches skip patterns
            if any(pattern in str(file_path) for pattern in skip_patterns):
                continue

            # Only include code files
            if file_path.suffix in code_extensions:
                relative_path = str(file_path.relative_to(self.repo_path))
                files.append(relative_path)

        return files

    def _extract_symbols(self, file_path: str, content: str) -> List[Symbol]:
        """Extract functions, classes, and methods from code."""
        symbols = []

        # Python
        if file_path.endswith(".py"):
            # Classes
            for match in re.finditer(r'^class\s+(\w+)', content, re.MULTILINE):
                line_num = content[:match.start()].count('\n') + 1
                symbols.append(Symbol(
                    name=match.group(1),
                    type="class",
                    file_path=file_path,
                    line_number=line_num,
                ))

            # Functions
            for match in re.finditer(r'^def\s+(\w+)\s*\(([^)]*)\)', content, re.MULTILINE):
                line_num = content[:match.start()].count('\n') + 1
                symbols.append(Symbol(
                    name=match.group(1),
                    type="function",
                    file_path=file_path,
                    line_number=line_num,
                    signature=f"def {match.group(1)}({match.group(2)})",
                ))

        # JavaScript/TypeScript
        elif file_path.endswith((".js", ".ts", ".tsx", ".jsx")):
            # Functions
            for match in re.finditer(r'function\s+(\w+)\s*\(([^)]*)\)', content):
                line_num = content[:match.start()].count('\n') + 1
                symbols.append(Symbol(
                    name=match.group(1),
                    type="function",
                    file_path=file_path,
                    line_number=line_num,
                    signature=f"function {match.group(1)}({match.group(2)})",
                ))

            # Arrow functions assigned to const
            for match in re.finditer(r'const\s+(\w+)\s*=\s*\(([^)]*)\)\s*=>', content):
                line_num = content[:match.start()].count('\n') + 1
                symbols.append(Symbol(
                    name=match.group(1),
                    type="function",
                    file_path=file_path,
                    line_number=line_num,
                    signature=f"const {match.group(1)} = ({match.group(2)}) =>",
                ))

            # Classes
            for match in re.finditer(r'class\s+(\w+)', content):
                line_num = content[:match.start()].count('\n') + 1
                symbols.append(Symbol(
                    name=match.group(1),
                    type="class",
                    file_path=file_path,
                    line_number=line_num,
                ))

        return symbols

    async def semantic_search(
        self,
        query: str,
        max_results: int = 10,
        file_pattern: Optional[str] = None,
        case_sensitive: bool = False,
    ) -> List[SearchResult]:
        """Search for code relevant to the query.

        TODO: Future enhancement - integrate vector database (Chroma, Milvus, or Qdrant)
        for true semantic "natural language" search using embeddings. This would enable
        queries like "find authentication logic" to work semantically rather than just
        keyword matching.

        Current implementation uses:
        - Ripgrep (rg) for blazing-fast text search when available
        - Keyword matching with relevance scoring
        - Automatic .gitignore respect

        Args:
            query: Search query (keywords or phrase)
            max_results: Maximum results to return
            file_pattern: Optional file pattern filter (e.g., "*.py")
            case_sensitive: Whether to do case-sensitive search

        Returns:
            List of SearchResult objects ranked by relevance
        """
        if self.has_ripgrep:
            return await self._search_ripgrep(query, max_results, file_pattern, case_sensitive)
        else:
            return self._search_python(query, max_results, file_pattern, case_sensitive)

    async def _search_ripgrep(
        self,
        query: str,
        max_results: int,
        file_pattern: Optional[str],
        case_sensitive: bool,
    ) -> List[SearchResult]:
        """Search using ripgrep with JSON output.

        Args:
            query: Search query
            max_results: Maximum results to return
            file_pattern: Optional file pattern filter
            case_sensitive: Case-sensitive search

        Returns:
            List of SearchResult objects
        """
        try:
            # Build ripgrep command
            cmd = [
                "rg",
                "--json",  # JSON output for easy parsing
                "--max-columns", "500",  # Avoid token bloat from minified files
                "--context", "2",  # 2 lines before and after for context
                "--max-count", str(max_results * 2),  # Get more results for scoring
            ]

            # Case sensitivity
            if case_sensitive:
                cmd.append("--case-sensitive")
            else:
                cmd.append("--ignore-case")

            # File pattern (glob)
            if file_pattern:
                cmd.extend(["--glob", file_pattern])

            # Query (last argument)
            cmd.append(query)

            # Execute ripgrep
            process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(self.repo_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=10.0  # 10 second timeout
            )

            # Parse JSON output
            results = []
            seen_locations = set()  # Deduplicate

            for line in stdout.decode("utf-8").strip().split("\n"):
                if not line:
                    continue

                try:
                    data = json.loads(line)

                    # ripgrep JSON has different message types
                    if data.get("type") == "match":
                        match_data = data["data"]

                        file_path = match_data["path"]["text"]
                        line_number = match_data["line_number"]
                        content = match_data["lines"]["text"].strip()

                        # Make file path relative
                        try:
                            file_path = str(Path(file_path).relative_to(self.repo_path))
                        except ValueError:
                            # Already relative
                            pass

                        # Deduplicate by location
                        location = (file_path, line_number)
                        if location in seen_locations:
                            continue
                        seen_locations.add(location)

                        # Get context from surrounding lines
                        context = await self._get_context_lines(file_path, line_number, 2)

                        # Calculate relevance score
                        query_words = set(re.findall(r'\b\w+\b', query.lower()))
                        content_words = set(re.findall(r'\b\w+\b', content.lower()))
                        matches = query_words & content_words
                        score = len(matches) / len(query_words) if query_words else 0.5

                        results.append(SearchResult(
                            file_path=file_path,
                            line_number=line_number,
                            content=content,
                            score=score,
                            context=context,
                        ))

                except json.JSONDecodeError:
                    continue

            # Sort by score and limit
            results.sort(key=lambda r: r.score, reverse=True)
            return results[:max_results]

        except asyncio.TimeoutError:
            print("⚠ ripgrep search timeout, falling back to Python")
            return self._search_python(query, max_results, file_pattern, case_sensitive)
        except Exception as e:
            print(f"⚠ ripgrep search error: {e}, falling back to Python")
            return self._search_python(query, max_results, file_pattern, case_sensitive)

    async def _get_context_lines(self, file_path: str, line_number: int, context_size: int = 2) -> List[str]:
        """Get context lines around a specific line number.

        Args:
            file_path: Relative file path
            line_number: Line number (1-indexed)
            context_size: Number of lines before and after

        Returns:
            List of context lines
        """
        try:
            full_path = self.repo_path / file_path

            if not full_path.exists():
                return []

            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()

            start = max(0, line_number - context_size - 1)
            end = min(len(lines), line_number + context_size)

            return [line.rstrip('\n') for line in lines[start:end]]

        except Exception:
            return []

    def _search_python(
        self,
        query: str,
        max_results: int,
        file_pattern: Optional[str],
        case_sensitive: bool,
    ) -> List[SearchResult]:
        """Fallback: Search using Python keyword matching.

        Args:
            query: Search query
            max_results: Maximum results to return
            file_pattern: Optional file pattern filter
            case_sensitive: Case-sensitive search

        Returns:
            List of SearchResult objects
        """
        # Tokenize query
        if case_sensitive:
            query_words = set(re.findall(r'\b\w+\b', query))
        else:
            query_words = set(re.findall(r'\b\w+\b', query.lower()))

        if not query_words:
            return []

        results = []

        for file_path, file_info in self.file_index.items():
            # Filter by pattern if provided
            if file_pattern and not self._match_pattern(file_path, file_pattern):
                continue

            # Calculate relevance score
            if case_sensitive:
                content = file_info["content"]
                file_words = set(re.findall(r'\b\w+\b', content))
            else:
                file_words = file_info["keywords"]

            matches = query_words & file_words
            score = len(matches) / len(query_words) if query_words else 0

            if score > 0:
                # Find matching lines
                content = file_info["content"]
                lines = content.split('\n')

                for i, line in enumerate(lines):
                    line_text = line if case_sensitive else line.lower()
                    query_text = query if case_sensitive else query.lower()

                    if any(word in line_text for word in (query_words if not case_sensitive else query_words)):
                        # Get context
                        context = lines[max(0, i-2):min(len(lines), i+3)]

                        results.append(SearchResult(
                            file_path=file_path,
                            line_number=i + 1,
                            content=line.strip(),
                            score=score,
                            context=context,
                        ))

        # Sort by score and limit
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:max_results]

    def find_symbol(self, symbol_name: str) -> List[Symbol]:
        """Find symbols (functions, classes) by name.

        Args:
            symbol_name: Name of symbol to find

        Returns:
            List of matching symbols
        """
        matches = []

        for file_path, symbols in self.symbol_index.items():
            for symbol in symbols:
                if symbol_name.lower() in symbol.name.lower():
                    matches.append(symbol)

        return matches

    def get_file_symbols(self, file_path: str) -> List[Symbol]:
        """Get all symbols in a file.

        Args:
            file_path: Path to file

        Returns:
            List of symbols in the file
        """
        return self.symbol_index.get(file_path, [])

    def read_file(self, file_path: str) -> str:
        """Read file contents.

        Args:
            file_path: Relative path to file

        Returns:
            File contents

        Raises:
            FileNotFoundError: If file doesn't exist
        """
        full_path = self.repo_path / file_path

        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        with open(full_path, "r", encoding="utf-8") as f:
            return f.read()

    async def list_files(self, pattern: str = "**/*") -> List[str]:
        """List files matching pattern.

        Uses ripgrep for fast file listing when available.

        Args:
            pattern: Glob pattern (e.g., "**/*.py")

        Returns:
            List of matching file paths
        """
        if self.has_ripgrep:
            return await self._list_files_pattern_ripgrep(pattern)
        else:
            return self._list_files_pattern_python(pattern)

    async def _list_files_pattern_ripgrep(self, pattern: str) -> List[str]:
        """List files matching pattern using ripgrep.

        Args:
            pattern: Glob pattern

        Returns:
            List of matching file paths
        """
        try:
            # Use rg --files with glob pattern
            process = await asyncio.create_subprocess_exec(
                "rg",
                "--files",
                "--glob", pattern,
                cwd=str(self.repo_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=10.0
            )

            if process.returncode == 0:
                files = stdout.decode("utf-8").strip().split("\n")
                return [f for f in files if f]
            else:
                return self._list_files_pattern_python(pattern)

        except Exception:
            return self._list_files_pattern_python(pattern)

    def _list_files_pattern_python(self, pattern: str) -> List[str]:
        """Fallback: List files matching pattern using Python.

        Args:
            pattern: Glob pattern

        Returns:
            List of matching file paths
        """
        matches = []

        for file_path in self.file_index.keys():
            if self._match_pattern(file_path, pattern):
                matches.append(file_path)

        return matches

    def get_stats(self) -> Dict[str, Any]:
        """Get index statistics.

        Returns:
            Dict with statistics
        """
        total_lines = sum(info["lines"] for info in self.file_index.values())
        total_symbols = sum(len(symbols) for symbols in self.symbol_index.values())

        return {
            "total_files": len(self.file_index),
            "total_lines": total_lines,
            "total_symbols": total_symbols,
            "languages": self._count_languages(),
            "using_ripgrep": self.has_ripgrep,
        }

    def _count_languages(self) -> Dict[str, int]:
        """Count files by language."""
        counts = {}

        for file_path in self.file_index.keys():
            ext = Path(file_path).suffix
            counts[ext] = counts.get(ext, 0) + 1

        return counts

    def _match_pattern(self, file_path: str, pattern: str) -> bool:
        """Check if file matches glob pattern.

        Args:
            file_path: File path to check
            pattern: Glob pattern

        Returns:
            True if matches
        """
        import fnmatch
        return fnmatch.fnmatch(file_path, pattern)

    async def search_repo(
        self,
        query: str,
        search_type: str = "all",  # "symbols", "strings", "all"
        max_results: int = 20,
    ) -> Dict[str, Any]:
        """Search for symbols or strings across all files.

        Args:
            query: Search query
            search_type: Type of search ("symbols", "strings", "all")
            max_results: Maximum results to return

        Returns:
            Dict with search results categorized by type
        """
        results = {
            "symbols": [],
            "code_matches": [],
            "total_results": 0,
        }

        # Search symbols if requested
        if search_type in ["symbols", "all"]:
            symbol_matches = self.find_symbol(query)
            results["symbols"] = [
                {
                    "name": s.name,
                    "type": s.type,
                    "file": s.file_path,
                    "line": s.line_number,
                    "signature": s.signature,
                }
                for s in symbol_matches[:max_results // 2]
            ]

        # Search code strings if requested
        if search_type in ["strings", "all"]:
            code_matches = await self.semantic_search(query=query, max_results=max_results // 2)
            results["code_matches"] = [
                {
                    "file": r.file_path,
                    "line": r.line_number,
                    "content": r.content,
                    "score": r.score,
                }
                for r in code_matches
            ]

        results["total_results"] = len(results["symbols"]) + len(results["code_matches"])
        return results

    def get_file_tree(
        self,
        max_depth: int = 3,
        include_extensions: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Provide the structure of the repository.

        Args:
            max_depth: Maximum directory depth to traverse
            include_extensions: Only include files with these extensions

        Returns:
            Tree structure of the repository
        """
        tree = {
            "name": self.repo_path.name,
            "type": "directory",
            "children": [],
        }

        def build_tree(path: Path, current_depth: int) -> Optional[Dict[str, Any]]:
            """Recursively build tree structure."""
            if current_depth > max_depth:
                return None

            node = {
                "name": path.name,
                "type": "directory" if path.is_dir() else "file",
            }

            if path.is_dir():
                children = []
                try:
                    for child in sorted(path.iterdir()):
                        # Skip hidden files and common ignore patterns
                        if child.name.startswith('.'):
                            continue
                        if child.name in {"__pycache__", "node_modules", "venv", ".venv"}:
                            continue

                        child_node = build_tree(child, current_depth + 1)
                        if child_node:
                            children.append(child_node)

                except PermissionError:
                    pass

                if children:
                    node["children"] = children
            else:
                # Add file info
                if include_extensions:
                    if path.suffix not in include_extensions:
                        return None

                # Get relative path
                try:
                    rel_path = str(path.relative_to(self.repo_path))
                    node["path"] = rel_path

                    # Add file stats if in index
                    if rel_path in self.file_index:
                        file_info = self.file_index[rel_path]
                        node["lines"] = file_info["lines"]
                        node["size"] = file_info["size"]
                except ValueError:
                    pass

            return node

        # Build tree starting from repo root
        tree["children"] = [
            build_tree(child, 1)
            for child in sorted(self.repo_path.iterdir())
            if not child.name.startswith('.')
            and child.name not in {"__pycache__", "node_modules", "venv", ".venv"}
        ]

        # Filter out None values
        tree["children"] = [c for c in tree["children"] if c]

        return tree

    async def read_relevant_context(
        self,
        task_description: str,
        max_files: int = 5,
    ) -> List[Dict[str, Any]]:
        """Find the top N most relevant files for a task using keyword frequency.

        Args:
            task_description: Description of the task
            max_files: Maximum number of files to return

        Returns:
            List of relevant files with their content summaries
        """
        # Extract keywords from task description
        task_words = set(re.findall(r'\b\w{3,}\b', task_description.lower()))

        # Remove common stop words
        stop_words = {
            "the", "and", "for", "are", "but", "not", "you", "all", "can",
            "has", "been", "have", "from", "this", "that", "with", "will",
            "your", "they", "about", "which", "their", "what", "when", "where",
        }
        task_words = task_words - stop_words

        if not task_words:
            return []

        # Score files by keyword frequency
        file_scores = []
        for file_path, file_info in self.file_index.items():
            keywords = file_info["keywords"]
            matches = task_words & keywords
            score = len(matches) / len(task_words) if task_words else 0

            if score > 0:
                file_scores.append((file_path, score, file_info))

        # Sort by score and get top N
        file_scores.sort(key=lambda x: x[1], reverse=True)
        top_files = file_scores[:max_files]

        # Build context summaries
        context = []
        for file_path, score, file_info in top_files:
            # Get symbol summary
            symbols = self.symbol_index.get(file_path, [])
            symbol_summary = []
            for sym in symbols[:5]:  # Top 5 symbols
                symbol_summary.append({
                    "name": sym.name,
                    "type": sym.type,
                    "line": sym.line_number,
                })

            context.append({
                "file_path": file_path,
                "relevance_score": score,
                "lines": file_info["lines"],
                "size": file_info["size"],
                "symbols": symbol_summary,
                "preview": file_info["content"][:500],  # First 500 chars
            })

        return context

    def export_tools_schema(self) -> List[Dict[str, Any]]:
        """Export MCP tools as OpenAI function schema.

        Returns:
            List of tool schemas
        """
        return [
            {
                "name": "semantic_search",
                "description": "Search the codebase for relevant code using keywords (powered by ripgrep)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query with keywords",
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results to return",
                            "default": 10,
                        },
                        "file_pattern": {
                            "type": "string",
                            "description": "Optional file pattern (e.g., '*.py')",
                        },
                        "case_sensitive": {
                            "type": "boolean",
                            "description": "Case-sensitive search",
                            "default": False,
                        },
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "find_symbol",
                "description": "Find functions, classes, or methods by name",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "symbol_name": {
                            "type": "string",
                            "description": "Name of function, class, or method to find",
                        },
                    },
                    "required": ["symbol_name"],
                },
            },
            {
                "name": "read_file",
                "description": "Read the contents of a file",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Relative path to the file",
                        },
                    },
                    "required": ["file_path"],
                },
            },
            {
                "name": "list_files",
                "description": "List files matching a pattern (powered by ripgrep)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {
                            "type": "string",
                            "description": "Glob pattern (e.g., '**/*.py')",
                            "default": "**/*",
                        },
                    },
                },
            },
            {
                "name": "search_repo",
                "description": "Search for symbols or strings across all files in the repository",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query (symbol name or code string)",
                        },
                        "search_type": {
                            "type": "string",
                            "enum": ["symbols", "strings", "all"],
                            "description": "Type of search to perform",
                            "default": "all",
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results to return",
                            "default": 20,
                        },
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "get_file_tree",
                "description": "Get the directory structure of the repository",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "max_depth": {
                            "type": "integer",
                            "description": "Maximum directory depth",
                            "default": 3,
                        },
                        "include_extensions": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Only include files with these extensions",
                        },
                    },
                },
            },
            {
                "name": "read_relevant_context",
                "description": "Find the most relevant files for a task using keyword matching",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "task_description": {
                            "type": "string",
                            "description": "Description of the task",
                        },
                        "max_files": {
                            "type": "integer",
                            "description": "Maximum number of files to return",
                            "default": 5,
                        },
                    },
                    "required": ["task_description"],
                },
            },
        ]


# Global instance
_mcp_host: Optional[MCPHost] = None


def get_mcp_host(repo_path: Optional[str] = None) -> MCPHost:
    """Get or create global MCP host instance.

    Args:
        repo_path: Path to repository (required on first call)

    Returns:
        MCPHost instance
    """
    global _mcp_host

    if _mcp_host is None:
        if repo_path is None:
            raise ValueError("repo_path required on first call")
        _mcp_host = MCPHost(repo_path)

    return _mcp_host
