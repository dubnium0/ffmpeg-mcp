"""
FFmpeg MCP Tools Package
"""

from .probe import register_probe_tools
from .convert import register_convert_tools
from .video import register_video_tools
from .audio import register_audio_tools
from .effects import register_effects_tools
from .subtitles import register_subtitle_tools
from .streaming import register_streaming_tools
from .advanced import register_advanced_tools


def register_all_tools(mcp):
    """Register all tool groups with the MCP server."""
    register_probe_tools(mcp)
    register_convert_tools(mcp)
    register_video_tools(mcp)
    register_audio_tools(mcp)
    register_effects_tools(mcp)
    register_subtitle_tools(mcp)
    register_streaming_tools(mcp)
    register_advanced_tools(mcp)
