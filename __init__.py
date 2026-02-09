"""
FFmpeg MCP Server - Advanced Video/Audio Processing
====================================================
Model Context Protocol server providing comprehensive FFmpeg tools
for video editing, audio processing, format conversion, and media analysis.
"""

from .server import mcp, main

__all__ = ["mcp", "main"]
__version__ = "1.0.0"
