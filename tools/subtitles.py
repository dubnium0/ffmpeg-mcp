"""
Subtitle Tools
===============
Tools for working with subtitles and captions.
"""

import json
import os
from typing import Optional


def register_subtitle_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        run_command,
        validate_file_exists,
        validate_output_path,
        escape_filter_path,
    )

    @mcp.tool()
    def extract_subtitles(
        input_path: str,
        output_path: str,
        stream_index: int = 0,
        format: str = "srt",
    ) -> str:
        """
        Extract subtitles from a video file.

        Args:
            input_path: Path to the video file containing subtitles
            output_path: Path for the output subtitle file
            stream_index: Subtitle stream index to extract (default: 0 = first)
            format: Output format (srt, ass, vtt, etc.)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-map", f"0:s:{stream_index}",
            output_path,
        ]

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def burn_subtitles(
        input_path: str,
        subtitle_path: str,
        output_path: str,
        font_size: Optional[int] = None,
        font_name: Optional[str] = None,
        primary_color: Optional[str] = None,
        margin_v: Optional[int] = None,
    ) -> str:
        """
        Burn/hardcode subtitles into a video (permanently embedded).

        Args:
            input_path: Path to the source video
            subtitle_path: Path to the subtitle file (.srt, .ass, .vtt)
            output_path: Path for the output video
            font_size: Override font size
            font_name: Override font name
            primary_color: Override primary color (e.g., "&HFFFFFF" for white in ASS format)
            margin_v: Vertical margin from bottom

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        subtitle_path = validate_file_exists(subtitle_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        # Escape path for FFmpeg filter (Windows: \ -> /, : -> \:)
        escaped_sub = escape_filter_path(subtitle_path)

        style_overrides = []
        if font_size:
            style_overrides.append(f"FontSize={font_size}")
        if font_name:
            style_overrides.append(f"FontName={font_name}")
        if primary_color:
            style_overrides.append(f"PrimaryColour={primary_color}")
        if margin_v:
            style_overrides.append(f"MarginV={margin_v}")

        # No single quotes - use unquoted form for Windows compatibility
        subtitles_filter = f"subtitles={escaped_sub}"
        if style_overrides:
            # Escape commas in force_style value
            style_str = ",".join(style_overrides).replace(",", "\\,")
            subtitles_filter += f":force_style={style_str}"

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", subtitles_filter,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def add_subtitle_track(
        video_path: str,
        subtitle_path: str,
        output_path: str,
        language: str = "eng",
        title: str = "English",
        default: bool = True,
    ) -> str:
        """
        Add a subtitle track to a video as a soft subtitle (selectable by player).

        Args:
            video_path: Path to the video file
            subtitle_path: Path to the subtitle file (.srt, .ass, .vtt)
            output_path: Path for the output video (.mkv recommended for best subtitle support)
            language: Language code (e.g., "eng", "tur", "fra")
            title: Human-readable title for the subtitle track
            default: Whether this should be the default subtitle track

        Returns:
            JSON string with result
        """
        video_path = validate_file_exists(video_path)
        subtitle_path = validate_file_exists(subtitle_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y",
            "-i", video_path,
            "-i", subtitle_path,
            "-c:v", "copy", "-c:a", "copy",
            "-c:s", "srt",
            "-map", "0:v", "-map", "0:a", "-map", "1:0",
            f"-metadata:s:s:0", f"language={language}",
            f"-metadata:s:s:0", f"title={title}",
        ]

        if default:
            cmd.extend(["-disposition:s:0", "default"])

        cmd.append(output_path)

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})
