"""
Claude Code Subprocess Client

Uses the Claude Code CLI as a subprocess to execute AI tasks.
This allows using your existing Claude Code authentication without API keys.
"""

import asyncio
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any, List
import os


class ClaudeCodeClient:
    """Client for running Claude Code as a subprocess."""

    def __init__(self, use_router: bool = False):
        """
        Initialize Claude Code client.

        Args:
            use_router: Use claude-code-router instead of direct claude-code
        """
        self.use_router = use_router
        self.base_command = self._get_base_command()
        self._check_authentication()

    def _get_base_command(self) -> List[str]:
        """Get the base command to run Claude Code."""
        # Use the installed claude command directly
        return ["claude"]

    def _check_authentication(self):
        """Check if Claude Code is authenticated."""
        auth_file = Path.home() / ".claude.json"
        if not auth_file.exists():
            raise RuntimeError(
                "Claude Code not authenticated!\n"
                "Please run: npx @anthropic-ai/claude-code login"
            )

    async def execute(
        self,
        prompt: str,
        context: Optional[str] = None,
        timeout: int = 1800,  # Increased to 30 minutes
        working_directory: Optional[str] = None,
        **kwargs
    ) -> str:
        """
        Execute a prompt with Claude Code.

        Args:
            prompt: The prompt to send to Claude Code
            context: Optional context/background information
            timeout: Timeout in seconds (default: 1800 = 30 minutes)
            working_directory: Directory to execute in (default: current directory).
                              For worktree execution, pass the worktree path.
            **kwargs: Additional arguments (ignored for compatibility)

        Returns:
            Claude Code's response as a string

        Raises:
            RuntimeError: If Claude Code execution fails
            asyncio.TimeoutError: If execution times out
        """
        # Combine prompt and context
        full_prompt = prompt
        if context:
            full_prompt = f"{context}\n\n{prompt}"

        # Determine working directory
        cwd = working_directory or os.getcwd()

        try:
            # Build command - use stdin for prompt to avoid escaping issues
            command = self.base_command + [
                "--print",  # Non-interactive mode
                "--dangerously-skip-permissions",
            ]

            # Add working directory to allowed paths
            command.extend(["--add-dir", cwd])

            # For worktrees, also add the main repo (worktrees reference main .git)
            if working_directory and ".aether-worktrees" in working_directory:
                # Extract main repo path from worktree path
                main_repo = working_directory.split(".aether-worktrees")[0].rstrip("/")
                if main_repo != cwd:
                    command.extend(["--add-dir", main_repo])

            print("=" * 80)
            print(f"🤖 STARTING Claude Code Execution")
            print("=" * 80)
            print(f"📍 Working Directory: {cwd}")
            if working_directory:
                print(f"   (Worktree execution enabled)")
            print(f"🔧 Command: {' '.join(command)}")
            print(f"📝 Prompt Length: {len(full_prompt)} characters")
            print(f"⏱️  Timeout: {timeout} seconds ({timeout//60} minutes)")
            print(f"📋 First 200 chars of prompt:")
            print(f"   {full_prompt[:200]}...")
            print("=" * 80)

            # Run Claude Code with prompt via stdin
            process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd  # Execute in the specified directory
            )

            print(f"🚀 Process started (PID: {process.pid})")
            print(f"⏳ Sending prompt and streaming output...\n")

            # Send prompt to stdin
            if process.stdin:
                process.stdin.write(full_prompt.encode('utf-8'))
                await process.stdin.drain()
                process.stdin.close()

            # Stream output in real-time
            stdout_lines = []
            stderr_lines = []
            start_time = asyncio.get_event_loop().time()

            async def read_stream(stream, prefix, lines_list):
                """Read from stream and print in real-time."""
                try:
                    while True:
                        line = await stream.readline()
                        if not line:
                            break
                        line_text = line.decode('utf-8', errors='ignore').rstrip()
                        if line_text:
                            print(f"{prefix}{line_text}")
                            lines_list.append(line_text)
                except Exception as e:
                    print(f"⚠️  Error reading {prefix}: {e}")

            # Create tasks for reading stdout and stderr
            try:
                read_tasks = []
                if process.stdout:
                    read_tasks.append(read_stream(process.stdout, "📤 ", stdout_lines))
                if process.stderr:
                    read_tasks.append(read_stream(process.stderr, "⚠️  ", stderr_lines))

                # Wait for process to complete with timeout
                if read_tasks:
                    await asyncio.wait_for(
                        asyncio.gather(process.wait(), *read_tasks),
                        timeout=timeout
                    )
                else:
                    await asyncio.wait_for(process.wait(), timeout=timeout)

                elapsed = asyncio.get_event_loop().time() - start_time
                print(f"\n⏱️  Execution took {elapsed:.1f} seconds ({elapsed/60:.1f} minutes)")
            except asyncio.TimeoutError:
                elapsed = asyncio.get_event_loop().time() - start_time
                print(f"\n⏱️  TIMEOUT after {elapsed:.1f} seconds")
                process.kill()
                raise asyncio.TimeoutError(
                    f"Claude Code execution timed out after {timeout} seconds ({timeout/60} minutes)"
                )

            # Combine output
            stdout = '\n'.join(stdout_lines)
            stderr = '\n'.join(stderr_lines)

            # Check return code
            if process.returncode != 0:
                print("=" * 80)
                print(f"❌ Claude Code FAILED (exit code {process.returncode})")
                print("=" * 80)
                if stderr:
                    print(f"📤 Stderr Summary ({len(stderr)} chars):")
                    print(stderr[:1000])
                    print("=" * 80)
                raise RuntimeError(
                    f"Claude Code execution failed (exit code {process.returncode}):\nStderr: {stderr}\nStdout: {stdout[:500]}"
                )

            # Return output
            print("=" * 80)
            print(f"✅ Claude Code COMPLETED Successfully")
            print("=" * 80)
            print(f"📤 Total Output: {len(stdout)} characters")
            print("=" * 80)
            return stdout.strip()

        except Exception as e:
            print("=" * 80)
            print(f"❌ EXCEPTION in Claude Code execution")
            print("=" * 80)
            print(f"Error Type: {type(e).__name__}")
            print(f"Error Message: {e}")
            print("=" * 80)
            raise

    def _parse_stream_json_output(self, output: str) -> str:
        """
        Parse Claude Code stream-json output format.

        Claude Code with --output-format=stream-json outputs newline-delimited JSON.
        Each line is a JSON object representing a message or event.
        """
        messages = []
        content_blocks = []

        for line in output.strip().split('\n'):
            if not line.strip():
                continue

            try:
                data = json.loads(line)

                # Extract content from different message types
                if isinstance(data, dict):
                    # Look for content in message
                    if 'content' in data:
                        content = data['content']
                        if isinstance(content, str):
                            content_blocks.append(content)
                        elif isinstance(content, list):
                            # Content blocks array
                            for block in content:
                                if isinstance(block, dict) and 'text' in block:
                                    content_blocks.append(block['text'])
                                elif isinstance(block, str):
                                    content_blocks.append(block)

                    # Look for text field
                    if 'text' in data:
                        content_blocks.append(data['text'])

                    # Store whole message for debugging
                    messages.append(data)

            except json.JSONDecodeError:
                # Not JSON, might be plain text - keep it
                if line.strip():
                    content_blocks.append(line.strip())

        # If we extracted content blocks, return them
        if content_blocks:
            return '\n'.join(content_blocks)

        # Fallback: try to extract from last complete message
        for msg in reversed(messages):
            if isinstance(msg, dict):
                for key in ['response', 'content', 'result', 'output', 'text', 'message']:
                    if key in msg:
                        value = msg[key]
                        if isinstance(value, str):
                            return value
                        return json.dumps(value, indent=2)

        # Last resort: return raw output
        return output.strip() if output.strip() else "No output received"

    def _parse_output(self, output: str) -> str:
        """
        Parse Claude Code output.

        Claude Code output format varies, so we try multiple approaches:
        1. Try to parse as JSON
        2. Extract from markdown code blocks
        3. Return raw output
        """
        # Try JSON parsing first
        try:
            data = json.loads(output)
            if isinstance(data, dict):
                # Look for common response keys
                for key in ['response', 'content', 'result', 'output', 'text']:
                    if key in data:
                        return str(data[key])
                # Return whole dict as string if no known key
                return json.dumps(data, indent=2)
        except json.JSONDecodeError:
            pass

        # Try to extract from markdown code blocks
        if "```" in output:
            # Extract content between first ``` block
            parts = output.split("```")
            if len(parts) >= 3:
                # Get the content of first code block
                code_block = parts[1]
                # Remove language identifier if present
                lines = code_block.split('\n')
                if lines[0].strip() in ['python', 'json', 'javascript', 'typescript']:
                    return '\n'.join(lines[1:])
                return code_block

        # Return raw output
        return output.strip()

    async def chat(
        self,
        messages: List[Dict[str, str]],
        timeout: int = 300,
        **kwargs
    ) -> str:
        """
        Execute a chat-style conversation.

        Args:
            messages: List of message dicts with 'role' and 'content'
            timeout: Timeout in seconds
            **kwargs: Additional arguments (ignored)

        Returns:
            Claude Code's response
        """
        # Convert messages to prompt format
        prompt_parts = []
        for msg in messages:
            role = msg.get('role', 'user')
            content = msg.get('content', '')

            if role == 'system':
                prompt_parts.append(f"System: {content}")
            elif role == 'user':
                prompt_parts.append(f"User: {content}")
            elif role == 'assistant':
                prompt_parts.append(f"Assistant: {content}")

        full_prompt = '\n\n'.join(prompt_parts)
        return await self.execute(full_prompt, timeout=timeout)

    def get_availability(self) -> Dict[str, Any]:
        """
        Check if Claude Code is available and authenticated.

        Returns:
            Dict with availability status
        """
        auth_file = Path.home() / ".claude.json"

        return {
            "available": auth_file.exists(),
            "authenticated": auth_file.exists(),
            "auth_file": str(auth_file),
            "command": " ".join(self.base_command)
        }


# Compatibility wrapper to match langchain interface
class ClaudeCodeLLM:
    """Wrapper to make ClaudeCodeClient compatible with LangChain-style usage."""

    def __init__(self, **kwargs):
        self.client = ClaudeCodeClient(**kwargs)
        self.model_name = "claude-code-subprocess"

    async def ainvoke(self, messages, **kwargs):
        """Async invoke compatible with LangChain ChatAnthropic interface."""
        if isinstance(messages, list):
            # Chat messages format
            response = await self.client.chat(
                [{"role": m.type, "content": m.content} for m in messages],
                **kwargs
            )
        else:
            # Single string prompt
            response = await self.client.execute(str(messages), **kwargs)

        # Return in format similar to LangChain response
        return type('Response', (), {
            'content': response,
            'response_metadata': {'model': 'claude-code-subprocess'}
        })()

    def invoke(self, messages, **kwargs):
        """Sync invoke (runs async in background)."""
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(self.ainvoke(messages, **kwargs))
        finally:
            loop.close()


def check_claude_code_available() -> bool:
    """Quick check if Claude Code is available and authenticated."""
    auth_file = Path.home() / ".claude.json"
    return auth_file.exists()


def get_claude_code_info() -> str:
    """Get information about Claude Code installation."""
    auth_file = Path.home() / ".claude.json"

    if auth_file.exists():
        return f"""
✅ Claude Code is authenticated
   Auth file: {auth_file}
   Command: npx @anthropic-ai/claude-code

   Ready to use!
"""
    else:
        return f"""
❌ Claude Code is NOT authenticated

   To authenticate, run:
   npx @anthropic-ai/claude-code login

   Then follow the prompts to login with your Claude account.
"""


if __name__ == "__main__":
    # Quick test
    import asyncio

    async def test():
        print(get_claude_code_info())

        if check_claude_code_available():
            print("\nTesting Claude Code client...")
            client = ClaudeCodeClient()

            response = await client.execute(
                "Say 'Hello from Claude Code subprocess!' in exactly those words."
            )
            print(f"\n✅ Response: {response}")

    asyncio.run(test())
