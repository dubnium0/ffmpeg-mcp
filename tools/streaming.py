"""
Streaming & Recording Tools
=============================
Tools for live streaming, screen recording, and HLS/DASH generation.
"""

import json
import os
import re
from typing import Optional


def _parse_bufsize(bitrate_str: str) -> str:
    """Parse a bitrate string like '2500k' or '2.5M' and return 2x bufsize as string."""
    m = re.match(r"([\d.]+)\s*([kKmM])?", bitrate_str)
    if not m:
        return bitrate_str  # fallback: let FFmpeg handle it
    val = float(m.group(1))
    unit = (m.group(2) or "").upper()
    if unit == "K":
        return str(int(val * 1000 * 2))
    elif unit == "M":
        return str(int(val * 1_000_000 * 2))
    return str(int(val * 2))


def register_streaming_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        run_command,
        validate_file_exists,
        validate_output_path,
    )

    @mcp.tool()
    def create_hls_stream(
        input_path: str,
        output_dir: str,
        segment_duration: int = 10,
        video_codec: str = "libx264",
        audio_codec: str = "aac",
        preset: str = "fast",
        crf: int = 23,
    ) -> str:
        """
        Create HLS (HTTP Live Streaming) segments from a video file.

        Args:
            input_path: Path to the source video
            output_dir: Directory for HLS output (playlist.m3u8 + segments)
            segment_duration: Duration of each segment in seconds
            video_codec: Video codec
            audio_codec: Audio codec
            preset: Encoding preset
            crf: Quality factor

        Returns:
            JSON string with result including playlist path
        """
        input_path = validate_file_exists(input_path)
        os.makedirs(output_dir, exist_ok=True)
        ffmpeg = get_ffmpeg_path()

        playlist_path = os.path.join(output_dir, "playlist.m3u8")
        segment_pattern = os.path.join(output_dir, "segment_%03d.ts")

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-c:v", video_codec, "-preset", preset, "-crf", str(crf),
            "-c:a", audio_codec, "-b:a", "128k",
            "-hls_time", str(segment_duration),
            "-hls_list_size", "0",
            "-hls_segment_filename", segment_pattern,
            "-f", "hls",
            playlist_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            segments = [f for f in os.listdir(output_dir) if f.endswith(".ts")]
            return json.dumps({
                "success": True,
                "playlist": playlist_path,
                "output_dir": output_dir,
                "segments_count": len(segments),
            })
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def create_dash_stream(
        input_path: str,
        output_dir: str,
        segment_duration: int = 10,
        video_codec: str = "libx264",
        audio_codec: str = "aac",
    ) -> str:
        """
        Create DASH (Dynamic Adaptive Streaming over HTTP) segments from a video.

        Args:
            input_path: Path to the source video
            output_dir: Directory for DASH output (manifest.mpd + segments)
            segment_duration: Duration of each segment in seconds
            video_codec: Video codec
            audio_codec: Audio codec

        Returns:
            JSON string with result including manifest path
        """
        input_path = validate_file_exists(input_path)
        os.makedirs(output_dir, exist_ok=True)
        ffmpeg = get_ffmpeg_path()

        manifest_path = os.path.join(output_dir, "manifest.mpd")

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-c:v", video_codec, "-c:a", audio_codec,
            "-seg_duration", str(segment_duration),
            "-use_template", "1",
            "-use_timeline", "1",
            "-init_seg_name", "init_$RepresentationID$.m4s",
            "-media_seg_name", "chunk_$RepresentationID$_$Number%05d$.m4s",
            "-f", "dash",
            manifest_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({
                "success": True,
                "manifest": manifest_path,
                "output_dir": output_dir,
            })
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def create_adaptive_hls(
        input_path: str,
        output_dir: str,
        renditions: str = "1080p,720p,480p",
    ) -> str:
        """
        Create multi-bitrate adaptive HLS stream with multiple quality levels.

        Args:
            input_path: Path to the source video
            output_dir: Directory for HLS output
            renditions: Comma-separated list of quality levels (e.g., "1080p,720p,480p,360p")

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        os.makedirs(output_dir, exist_ok=True)
        ffmpeg = get_ffmpeg_path()

        quality_presets = {
            "1080p": {"width": 1920, "height": 1080, "bitrate": "5M", "audio_br": "192k"},
            "720p":  {"width": 1280, "height": 720,  "bitrate": "2.5M", "audio_br": "128k"},
            "480p":  {"width": 854,  "height": 480,  "bitrate": "1M", "audio_br": "96k"},
            "360p":  {"width": 640,  "height": 360,  "bitrate": "500k", "audio_br": "64k"},
            "240p":  {"width": 426,  "height": 240,  "bitrate": "250k", "audio_br": "48k"},
        }

        requested = [r.strip() for r in renditions.split(",")]
        cmd = [ffmpeg, "-y", "-i", input_path]

        filter_parts = []
        maps_and_codecs = []

        for i, rend in enumerate(requested):
            if rend not in quality_presets:
                continue
            q = quality_presets[rend]
            filter_parts.append(f"[0:v]scale={q['width']}:{q['height']}[v{i}]")
            maps_and_codecs.extend([
                "-map", f"[v{i}]", "-map", "0:a",
                f"-c:v:{i}", "libx264", f"-b:v:{i}", q["bitrate"],
                f"-c:a:{i}", "aac", f"-b:a:{i}", q["audio_br"],
            ])

        if not filter_parts:
            return json.dumps({"error": "No valid renditions specified"})

        master_playlist = os.path.join(output_dir, "master.m3u8")

        cmd.extend(["-filter_complex", ";".join(filter_parts)])
        cmd.extend(maps_and_codecs)
        cmd.extend([
            "-f", "hls",
            "-hls_time", "10",
            "-hls_list_size", "0",
            "-master_pl_name", "master.m3u8",
            "-hls_segment_filename", os.path.join(output_dir, "stream_%v_%03d.ts"),
            "-var_stream_map", " ".join(f"v:{i},a:{i}" for i in range(len(filter_parts))),
            os.path.join(output_dir, "stream_%v.m3u8"),
        ])

        result = run_command(cmd, timeout=7200)
        if result["success"]:
            return json.dumps({
                "success": True,
                "master_playlist": master_playlist,
                "renditions": requested,
                "output_dir": output_dir,
            })
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def stream_to_rtmp(
        input_path: str,
        rtmp_url: str,
        stream_key: str = "",
        video_codec: str = "libx264",
        preset: str = "veryfast",
        video_bitrate: str = "2500k",
        audio_bitrate: str = "128k",
    ) -> str:
        """
        Stream a video file to an RTMP server (e.g., YouTube Live, Twitch).

        Args:
            input_path: Path to the source video
            rtmp_url: RTMP server URL (e.g., "rtmp://a.rtmp.youtube.com/live2")
            stream_key: Stream key (appended to URL)
            video_codec: Video codec
            preset: Encoding preset (veryfast recommended for streaming)
            video_bitrate: Video bitrate
            audio_bitrate: Audio bitrate

        Returns:
            JSON string with the command used (streaming runs in foreground)
        """
        input_path = validate_file_exists(input_path)
        ffmpeg = get_ffmpeg_path()

        full_url = f"{rtmp_url}/{stream_key}" if stream_key else rtmp_url

        cmd = [
            ffmpeg, "-re",
            "-i", input_path,
            "-c:v", video_codec, "-preset", preset,
            "-b:v", video_bitrate, "-maxrate", video_bitrate,
            "-bufsize", _parse_bufsize(video_bitrate),
            "-c:a", "aac", "-b:a", audio_bitrate,
            "-f", "flv",
            full_url,
        ]

        result = run_command(cmd, timeout=86400)  # 24-hour timeout for streams
        return json.dumps({
            "success": result["success"],
            "command": result["command"],
            "message": "Stream ended" if result["success"] else result["stderr"],
        })
