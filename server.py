"""
FFmpeg MCP Server
==================
Advanced Model Context Protocol server for video/audio processing with FFmpeg.

Provides 40+ tools across 8 categories:
  - Media Analysis & Probing
  - Format Conversion
  - Video Editing
  - Audio Processing
  - Visual Effects & Filters
  - Subtitle Management
  - Streaming (HLS/DASH/RTMP)
  - Advanced Processing

Usage:
    python server.py                  # Run the MCP server (stdio transport)
    fastmcp dev server.py             # Run with MCP Inspector for development
    fastmcp install server.py         # Install into Claude Desktop
"""

import sys
import os

# Ensure the project root is on sys.path so tools/ can import utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastmcp import FastMCP
from tools import register_all_tools

# Initialize MCP server
mcp = FastMCP(
    "ffmpeg-mcp",
    instructions="""
    FFmpeg MCP Server - Advanced Video & Audio Processing

    This server provides comprehensive media processing capabilities through FFmpeg.

    Available tool categories:
    1. **Probe & Analysis**: get_media_info, get_video_resolution, get_duration, list_streams, get_frame_count, detect_scene_changes, get_keyframes
    2. **Conversion**: convert_video, convert_audio, convert_to_gif, batch_convert, extract_audio
    3. **Video Editing**: trim_video, merge_videos, resize_video, change_speed, extract_frames, create_video_from_images, rotate_video, crop_video, add_thumbnail, generate_thumbnail
    4. **Audio**: adjust_volume, normalize_audio, mix_audio, remove_audio, add_fade_audio, generate_waveform, generate_spectrogram
    5. **Effects**: add_text_overlay, add_image_overlay, apply_video_filter, add_fade, picture_in_picture, side_by_side, create_slideshow
    6. **Subtitles**: extract_subtitles, burn_subtitles, add_subtitle_track
    7. **Streaming**: create_hls_stream, create_dash_stream, create_adaptive_hls, stream_to_rtmp
    8. **Advanced**: two_pass_encode, stabilize_video, denoise_video, deinterlace_video, change_framerate, compress_video, add_metadata, remove_metadata, run_custom_ffmpeg, get_ffmpeg_version, list_supported_formats, list_supported_codecs, reverse_video, create_mosaic

    Tips:
    - Always use absolute file paths
    - Use get_media_info first to inspect files before processing
    - For best quality, use two_pass_encode or CRF-based encoding
    - For streaming, create_adaptive_hls generates multi-bitrate HLS
    - Use run_custom_ffmpeg for any advanced operation not covered by specific tools
    """,
)

# Register all tool groups
register_all_tools(mcp)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
