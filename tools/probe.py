"""
Media Probe & Analysis Tools
=============================
Tools for inspecting and analyzing media files.
"""

import json
import os
from typing import Optional


def register_probe_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        get_ffprobe_path,
        run_command,
        probe_media,
        validate_file_exists,
        format_file_size,
        format_duration,
        escape_filter_path,
    )

    @mcp.tool()
    def get_media_info(file_path: str) -> str:
        """
        Get comprehensive media file information using ffprobe.

        Args:
            file_path: Absolute path to the media file

        Returns:
            Detailed JSON string of media metadata
        """
        file_path = validate_file_exists(file_path)
        metadata = probe_media(file_path)

        # Enrich with file size
        file_size = os.path.getsize(file_path)
        metadata["file_info"] = {
            "path": file_path,
            "size_bytes": file_size,
            "size_human": format_file_size(file_size),
        }

        return json.dumps(metadata, indent=2, ensure_ascii=False)

    @mcp.tool()
    def get_video_resolution(file_path: str) -> str:
        """
        Get video resolution (width x height) and aspect ratio.

        Args:
            file_path: Absolute path to the video file

        Returns:
            Resolution information as a JSON string
        """
        file_path = validate_file_exists(file_path)
        metadata = probe_media(file_path)

        for stream in metadata.get("streams", []):
            if stream.get("codec_type") == "video":
                width = stream.get("width", 0)
                height = stream.get("height", 0)
                dar = stream.get("display_aspect_ratio", "N/A")
                sar = stream.get("sample_aspect_ratio", "N/A")
                return json.dumps({
                    "width": width,
                    "height": height,
                    "resolution": f"{width}x{height}",
                    "display_aspect_ratio": dar,
                    "sample_aspect_ratio": sar,
                })

        return json.dumps({"error": "No video stream found"})

    @mcp.tool()
    def get_duration(file_path: str) -> str:
        """
        Get the duration of a media file.

        Args:
            file_path: Absolute path to the media file

        Returns:
            Duration info as JSON string
        """
        file_path = validate_file_exists(file_path)
        metadata = probe_media(file_path)

        duration_sec = float(metadata.get("format", {}).get("duration", 0))
        return json.dumps({
            "duration_seconds": duration_sec,
            "duration_formatted": format_duration(duration_sec),
        })

    @mcp.tool()
    def list_streams(file_path: str) -> str:
        """
        List all streams (video, audio, subtitle, data) in a media file.

        Args:
            file_path: Absolute path to the media file

        Returns:
            JSON array of stream summaries
        """
        file_path = validate_file_exists(file_path)
        metadata = probe_media(file_path)

        streams_info = []
        for i, stream in enumerate(metadata.get("streams", [])):
            info = {
                "index": stream.get("index", i),
                "type": stream.get("codec_type", "unknown"),
                "codec": stream.get("codec_name", "unknown"),
                "codec_long": stream.get("codec_long_name", ""),
            }
            if stream.get("codec_type") == "video":
                info.update({
                    "width": stream.get("width"),
                    "height": stream.get("height"),
                    "fps": stream.get("r_frame_rate"),
                    "pix_fmt": stream.get("pix_fmt"),
                })
            elif stream.get("codec_type") == "audio":
                info.update({
                    "sample_rate": stream.get("sample_rate"),
                    "channels": stream.get("channels"),
                    "channel_layout": stream.get("channel_layout"),
                })
            elif stream.get("codec_type") == "subtitle":
                info.update({
                    "language": stream.get("tags", {}).get("language", "unknown"),
                })
            streams_info.append(info)

        return json.dumps(streams_info, indent=2)

    @mcp.tool()
    def get_frame_count(file_path: str) -> str:
        """
        Get the total number of frames in a video.

        Args:
            file_path: Absolute path to the video file

        Returns:
            Frame count information
        """
        file_path = validate_file_exists(file_path)
        ffprobe = get_ffprobe_path()
        cmd = [
            ffprobe,
            "-v", "error",
            "-select_streams", "v:0",
            "-count_packets",
            "-show_entries", "stream=nb_read_packets",
            "-print_format", "json",
            file_path,
        ]
        result = run_command(cmd)
        if result["success"]:
            data = json.loads(result["stdout"])
            packets = data.get("streams", [{}])[0].get("nb_read_packets", "unknown")
            return json.dumps({"frame_count": packets})
        return json.dumps({"error": result["stderr"]})

    @mcp.tool()
    def detect_scene_changes(file_path: str, threshold: float = 0.3) -> str:
        """
        Detect scene changes/cuts in a video file.

        Args:
            file_path: Absolute path to the video file
            threshold: Scene change sensitivity (0.0-1.0, lower = more sensitive, default: 0.3)

        Returns:
            JSON array of timestamps where scene changes occur
        """
        file_path = validate_file_exists(file_path)
        ffprobe = get_ffprobe_path()
        # Escape file path for use inside lavfi movie= filter (Windows: \ -> /, : -> \:)
        escaped_path = escape_filter_path(file_path)
        cmd = [
            ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_frames",
            "-f", "lavfi",
            f"movie={escaped_path},select=gt(scene\\,{threshold})",
        ]
        result = run_command(cmd, timeout=300)
        if result["success"]:
            data = json.loads(result["stdout"])
            scenes = []
            for frame in data.get("frames", []):
                scenes.append({
                    "timestamp": float(frame.get("best_effort_timestamp_time", 0)),
                    "pts": frame.get("best_effort_timestamp"),
                })
            return json.dumps({"scene_changes": scenes, "count": len(scenes)}, indent=2)
        return json.dumps({"error": result["stderr"]})

    @mcp.tool()
    def get_keyframes(file_path: str) -> str:
        """
        List all keyframe timestamps in a video.

        Args:
            file_path: Absolute path to the video file

        Returns:
            JSON array of keyframe timestamps
        """
        file_path = validate_file_exists(file_path)
        ffprobe = get_ffprobe_path()
        cmd = [
            ffprobe,
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "packet=pts_time,flags",
            "-print_format", "json",
            file_path,
        ]
        result = run_command(cmd, timeout=120)
        if result["success"]:
            data = json.loads(result["stdout"])
            keyframes = []
            for pkt in data.get("packets", []):
                if "K" in pkt.get("flags", ""):
                    keyframes.append(float(pkt.get("pts_time", 0)))
            return json.dumps({
                "keyframes": keyframes,
                "count": len(keyframes),
            })
        return json.dumps({"error": result["stderr"]})
