"""
Format Conversion Tools
========================
Tools for converting between media formats.
"""

import json
import os
from typing import Optional


def register_convert_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        run_command,
        validate_file_exists,
        validate_output_path,
    )

    @mcp.tool()
    def convert_video(
        input_path: str,
        output_path: str,
        video_codec: str = "libx264",
        audio_codec: str = "aac",
        video_bitrate: Optional[str] = None,
        audio_bitrate: Optional[str] = None,
        preset: str = "medium",
        crf: Optional[int] = None,
        extra_args: Optional[str] = None,
    ) -> str:
        """
        Convert a video file to another format with full codec control.

        Args:
            input_path: Path to the source video file
            output_path: Path for the output file (format determined by extension)
            video_codec: Video codec (libx264, libx265, libvpx-vp9, av1, copy, etc.)
            audio_codec: Audio codec (aac, libmp3lame, libopus, copy, etc.)
            video_bitrate: Video bitrate (e.g., "2M", "5000k"). If None, uses CRF.
            audio_bitrate: Audio bitrate (e.g., "192k", "320k")
            preset: Encoding preset (ultrafast, superfast, veryfast, faster, fast, medium, slow, slower, veryslow)
            crf: Constant Rate Factor quality (0-51 for x264, 0-63 for x265; lower = better quality)
            extra_args: Additional FFmpeg arguments as a space-separated string

        Returns:
            JSON string with conversion result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y", "-i", input_path]

        # Video codec
        cmd.extend(["-c:v", video_codec])
        if video_codec not in ("copy",):
            cmd.extend(["-preset", preset])
            if crf is not None:
                cmd.extend(["-crf", str(crf)])
            elif video_bitrate:
                cmd.extend(["-b:v", video_bitrate])

        # Audio codec
        cmd.extend(["-c:a", audio_codec])
        if audio_bitrate and audio_codec != "copy":
            cmd.extend(["-b:a", audio_bitrate])

        # Extra arguments (use shlex to handle quoted paths with spaces)
        if extra_args:
            import shlex
            cmd.extend(shlex.split(extra_args, posix=(os.name != "nt")))

        cmd.append(output_path)

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            out_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            return json.dumps({
                "success": True,
                "output_path": output_path,
                "output_size_mb": round(out_size / (1024 * 1024), 2),
                "command": result["command"],
            })
        return json.dumps({"success": False, "error": result["stderr"], "command": result["command"]})

    @mcp.tool()
    def convert_audio(
        input_path: str,
        output_path: str,
        audio_codec: str = "aac",
        bitrate: str = "192k",
        sample_rate: Optional[int] = None,
        channels: Optional[int] = None,
    ) -> str:
        """
        Convert an audio file to another format.

        Args:
            input_path: Path to the source audio file
            output_path: Path for the output file (format determined by extension: .mp3, .aac, .wav, .flac, .ogg, etc.)
            audio_codec: Audio codec (aac, libmp3lame, libopus, flac, pcm_s16le, etc.)
            bitrate: Audio bitrate (e.g., "128k", "192k", "320k")
            sample_rate: Sample rate in Hz (e.g., 44100, 48000)
            channels: Number of audio channels (1=mono, 2=stereo)

        Returns:
            JSON string with conversion result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y", "-i", input_path, "-vn"]
        cmd.extend(["-c:a", audio_codec])
        cmd.extend(["-b:a", bitrate])

        if sample_rate:
            cmd.extend(["-ar", str(sample_rate)])
        if channels:
            cmd.extend(["-ac", str(channels)])

        cmd.append(output_path)

        result = run_command(cmd, timeout=1800)
        if result["success"]:
            out_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            return json.dumps({
                "success": True,
                "output_path": output_path,
                "output_size_mb": round(out_size / (1024 * 1024), 2),
                "command": result["command"],
            })
        return json.dumps({"success": False, "error": result["stderr"], "command": result["command"]})

    @mcp.tool()
    def convert_to_gif(
        input_path: str,
        output_path: str,
        start_time: Optional[str] = None,
        duration: Optional[str] = None,
        width: int = 480,
        fps: int = 15,
    ) -> str:
        """
        Convert a video (or part of it) to an animated GIF.

        Args:
            input_path: Path to the source video file
            output_path: Path for the output GIF file
            start_time: Start time (e.g., "00:00:05" or "5.0")
            duration: Duration to convert (e.g., "00:00:10" or "10.0")
            width: Output width in pixels (height auto-calculated)
            fps: Frames per second for the GIF

        Returns:
            JSON string with conversion result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        # Two-pass GIF for better quality (use system temp dir for palette)
        import tempfile as _tmpmod
        palette_path = os.path.join(_tmpmod.gettempdir(), os.path.basename(output_path) + "_palette.png")

        # Build input args
        input_args = []
        if start_time:
            input_args.extend(["-ss", start_time])
        if duration:
            input_args.extend(["-t", duration])

        filters = f"fps={fps},scale={width}:-1:flags=lanczos"

        # Pass 1: Generate palette
        cmd1 = [ffmpeg, "-y"] + input_args + [
            "-i", input_path,
            "-vf", f"{filters},palettegen=stats_mode=diff",
            palette_path,
        ]
        result1 = run_command(cmd1)
        if not result1["success"]:
            return json.dumps({"success": False, "error": f"Palette generation failed: {result1['stderr']}"})

        # Pass 2: Generate GIF using palette
        cmd2 = [ffmpeg, "-y"] + input_args + [
            "-i", input_path,
            "-i", palette_path,
            "-lavfi", f"{filters} [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
            output_path,
        ]
        result2 = run_command(cmd2)

        # Clean up palette
        if os.path.exists(palette_path):
            os.remove(palette_path)

        if result2["success"]:
            out_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            return json.dumps({
                "success": True,
                "output_path": output_path,
                "output_size_mb": round(out_size / (1024 * 1024), 2),
            })
        return json.dumps({"success": False, "error": result2["stderr"]})

    @mcp.tool()
    def batch_convert(
        input_dir: str,
        output_dir: str,
        input_extension: str,
        output_extension: str,
        video_codec: str = "libx264",
        audio_codec: str = "aac",
        crf: int = 23,
    ) -> str:
        """
        Batch convert all media files in a directory from one format to another.

        Args:
            input_dir: Directory containing source files
            output_dir: Directory for converted files
            input_extension: Source file extension (e.g., "avi", "mov")
            output_extension: Target file extension (e.g., "mp4", "mkv")
            video_codec: Video codec to use
            audio_codec: Audio codec to use
            crf: Quality factor

        Returns:
            JSON summary of batch conversion results
        """
        if not os.path.isdir(input_dir):
            return json.dumps({"error": f"Input directory not found: {input_dir}"})

        os.makedirs(output_dir, exist_ok=True)
        ffmpeg = get_ffmpeg_path()

        input_ext = input_extension.lstrip(".")
        output_ext = output_extension.lstrip(".")

        files = [f for f in os.listdir(input_dir) if f.lower().endswith(f".{input_ext}")]
        results = {"total": len(files), "success": 0, "failed": 0, "details": []}

        for f in files:
            in_path = os.path.join(input_dir, f)
            out_name = os.path.splitext(f)[0] + f".{output_ext}"
            out_path = os.path.join(output_dir, out_name)

            cmd = [
                ffmpeg, "-y", "-i", in_path,
                "-c:v", video_codec, "-crf", str(crf),
                "-c:a", audio_codec,
                out_path,
            ]
            r = run_command(cmd, timeout=3600)
            if r["success"]:
                results["success"] += 1
                results["details"].append({"file": f, "status": "success", "output": out_path})
            else:
                results["failed"] += 1
                results["details"].append({"file": f, "status": "failed", "error": r["stderr"]})

        return json.dumps(results, indent=2)

    @mcp.tool()
    def extract_audio(
        input_path: str,
        output_path: str,
        audio_codec: str = "copy",
    ) -> str:
        """
        Extract audio track from a video file.

        Args:
            input_path: Path to the source video file
            output_path: Path for the extracted audio file (.mp3, .aac, .wav, .flac, etc.)
            audio_codec: Audio codec (use "copy" for lossless extraction, or specify codec)

        Returns:
            JSON string with extraction result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y", "-i", input_path, "-vn", "-c:a", audio_codec, output_path]
        result = run_command(cmd)

        if result["success"]:
            out_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            return json.dumps({
                "success": True,
                "output_path": output_path,
                "output_size_mb": round(out_size / (1024 * 1024), 2),
            })
        return json.dumps({"success": False, "error": result["stderr"]})
