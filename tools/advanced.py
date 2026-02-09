"""
Advanced Processing Tools
==========================
Tools for advanced ffmpeg operations: multi-pass encoding, HDR, deinterlace,
stabilization, noise reduction, and raw command execution.
"""

import json
import os
import tempfile
from typing import Optional


def register_advanced_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        run_command,
        validate_file_exists,
        validate_output_path,
    )

    @mcp.tool()
    def two_pass_encode(
        input_path: str,
        output_path: str,
        video_bitrate: str = "4M",
        video_codec: str = "libx264",
        audio_codec: str = "aac",
        audio_bitrate: str = "192k",
        preset: str = "slow",
    ) -> str:
        """
        Perform two-pass video encoding for optimal bitrate distribution.
        Results in better quality than single-pass at the same bitrate.

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            video_bitrate: Target video bitrate (e.g., "4M", "8000k")
            video_codec: Video codec
            audio_codec: Audio codec
            audio_bitrate: Audio bitrate
            preset: Encoding preset

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        # Pass 1
        passlog = os.path.join(tempfile.gettempdir(), "ffmpeg2pass")
        cmd1 = [
            ffmpeg, "-y", "-i", input_path,
            "-c:v", video_codec, "-preset", preset,
            "-b:v", video_bitrate,
            "-pass", "1", "-passlogfile", passlog,
            "-an", "-f", "null",
            "NUL" if os.name == "nt" else "/dev/null",
        ]

        result1 = run_command(cmd1, timeout=7200)
        if not result1["success"]:
            return json.dumps({"success": False, "error": f"Pass 1 failed: {result1['stderr']}"})

        # Pass 2
        cmd2 = [
            ffmpeg, "-y", "-i", input_path,
            "-c:v", video_codec, "-preset", preset,
            "-b:v", video_bitrate,
            "-pass", "2", "-passlogfile", passlog,
            "-c:a", audio_codec, "-b:a", audio_bitrate,
            output_path,
        ]

        result2 = run_command(cmd2, timeout=7200)

        # Clean up passlog files
        for ext in ["-0.log", "-0.log.mbtree", ".log", ".log.mbtree"]:
            log_file = passlog + ext
            if os.path.exists(log_file):
                os.remove(log_file)

        if result2["success"]:
            out_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            return json.dumps({
                "success": True,
                "output_path": output_path,
                "output_size_mb": round(out_size / (1024 * 1024), 2),
            })
        return json.dumps({"success": False, "error": f"Pass 2 failed: {result2['stderr']}"})

    @mcp.tool()
    def stabilize_video(
        input_path: str,
        output_path: str,
        shakiness: int = 5,
        accuracy: int = 15,
        smoothing: int = 10,
    ) -> str:
        """
        Stabilize shaky video using the vidstab filter (two-pass).

        Args:
            input_path: Path to the source video
            output_path: Path for the stabilized video
            shakiness: How shaky the input is (1-10, default: 5)
            accuracy: Detection accuracy (1-15, higher = slower but better, default: 15)
            smoothing: Number of frames for smoothing (larger = smoother but less responsive, default: 10)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        _tmp = tempfile.NamedTemporaryFile(suffix=".trf", delete=False)
        transforms_file = _tmp.name
        _tmp.close()  # Explicitly close so FFmpeg can write to the file (Windows file-locking)
        # Escape transform file path for FFmpeg filter (Windows-safe)
        from utils import escape_filter_path
        escaped_trf = escape_filter_path(transforms_file)

        try:
            # Pass 1: Detect motion
            cmd1 = [
                ffmpeg, "-y", "-i", input_path,
                "-vf", f"vidstabdetect=shakiness={shakiness}:accuracy={accuracy}:result={escaped_trf}",
                "-f", "null",
                "NUL" if os.name == "nt" else "/dev/null",
            ]
            result1 = run_command(cmd1, timeout=3600)
            if not result1["success"]:
                return json.dumps({"success": False, "error": f"Detection pass failed: {result1['stderr']}"})

            # Pass 2: Apply stabilization
            cmd2 = [
                ffmpeg, "-y", "-i", input_path,
                "-vf", f"vidstabtransform=input={escaped_trf}:smoothing={smoothing},unsharp=5:5:0.8:3:3:0.4",
                "-c:a", "copy",
                output_path,
            ]
            result2 = run_command(cmd2, timeout=3600)
        finally:
            if os.path.exists(transforms_file):
                os.remove(transforms_file)

        if result2["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result2["stderr"]})

    @mcp.tool()
    def denoise_video(
        input_path: str,
        output_path: str,
        method: str = "hqdn3d",
        strength: str = "medium",
    ) -> str:
        """
        Apply video noise reduction.

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            method: Denoise method ("hqdn3d" for fast, "nlmeans" for high quality)
            strength: Strength level ("light", "medium", "strong")

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if method == "hqdn3d":
            presets = {
                "light": "hqdn3d=2:1.5:3:2.5",
                "medium": "hqdn3d=4:3:6:4.5",
                "strong": "hqdn3d=8:6:12:9",
            }
        else:  # nlmeans
            presets = {
                "light": "nlmeans=s=3:p=7:r=9",
                "medium": "nlmeans=s=6:p=7:r=15",
                "strong": "nlmeans=s=10:p=7:r=21",
            }

        vf = presets.get(strength, presets["medium"])

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", vf,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=7200)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "method": method, "strength": strength})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def deinterlace_video(
        input_path: str,
        output_path: str,
        method: str = "yadif",
    ) -> str:
        """
        Deinterlace a video (convert interlaced to progressive).

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            method: Deinterlace method ("yadif" for fast, "bwdif" for better quality, "w3fdif" for high quality)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", method,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def change_framerate(
        input_path: str,
        output_path: str,
        fps: float = 30.0,
        method: str = "fps",
    ) -> str:
        """
        Change the frame rate of a video.

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            fps: Target frames per second
            method: Method ("fps" for simple, "minterpolate" for motion-interpolated smooth conversion)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if method == "minterpolate":
            vf = f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
        else:
            vf = f"fps={fps}"

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", vf,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=7200)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "fps": fps})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def compress_video(
        input_path: str,
        output_path: str,
        target_size_mb: Optional[float] = None,
        crf: int = 28,
        video_codec: str = "libx264",
        preset: str = "slow",
    ) -> str:
        """
        Compress a video to reduce file size. Either specify a target size or use CRF.

        Args:
            input_path: Path to the source video
            output_path: Path for the compressed video
            target_size_mb: Target file size in MB (calculates optimal bitrate). If None, uses CRF.
            crf: Constant Rate Factor (higher = smaller file, lower quality; 18-28 recommended)
            video_codec: Video codec (libx264, libx265, libvpx-vp9)
            preset: Encoding preset

        Returns:
            JSON string with result including compression ratio
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        original_size = os.path.getsize(input_path)

        if target_size_mb:
            # Calculate required bitrate
            from utils import probe_media
            meta = probe_media(input_path)
            duration = float(meta.get("format", {}).get("duration", 0))
            if duration <= 0:
                return json.dumps({"error": "Could not determine video duration"})

            target_bits = target_size_mb * 8 * 1024 * 1024
            audio_bitrate = 128000  # 128kbps for audio
            video_bitrate = int((target_bits / duration) - audio_bitrate)

            if video_bitrate <= 0:
                return json.dumps({"error": "Target size too small for this duration"})

            cmd = [
                ffmpeg, "-y", "-i", input_path,
                "-c:v", video_codec, "-preset", preset,
                "-b:v", str(video_bitrate),
                "-c:a", "aac", "-b:a", "128k",
                output_path,
            ]
        else:
            cmd = [
                ffmpeg, "-y", "-i", input_path,
                "-c:v", video_codec, "-preset", preset,
                "-crf", str(crf),
                "-c:a", "aac", "-b:a", "128k",
                output_path,
            ]

        result = run_command(cmd, timeout=7200)
        if result["success"]:
            new_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
            ratio = (1 - new_size / original_size) * 100 if original_size > 0 else 0
            return json.dumps({
                "success": True,
                "output_path": output_path,
                "original_size_mb": round(original_size / (1024 * 1024), 2),
                "compressed_size_mb": round(new_size / (1024 * 1024), 2),
                "compression_ratio": f"{ratio:.1f}%",
            })
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def add_metadata(
        input_path: str,
        output_path: str,
        title: Optional[str] = None,
        artist: Optional[str] = None,
        album: Optional[str] = None,
        year: Optional[str] = None,
        comment: Optional[str] = None,
        genre: Optional[str] = None,
        custom_metadata: Optional[str] = None,
    ) -> str:
        """
        Add or modify metadata tags in a media file.

        Args:
            input_path: Path to the source file
            output_path: Path for the output file
            title: Title metadata
            artist: Artist/author metadata
            album: Album metadata
            year: Year metadata
            comment: Comment metadata
            genre: Genre metadata
            custom_metadata: Custom metadata as "key1=value1;key2=value2" format

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y", "-i", input_path, "-c", "copy"]

        if title:
            cmd.extend(["-metadata", f"title={title}"])
        if artist:
            cmd.extend(["-metadata", f"artist={artist}"])
        if album:
            cmd.extend(["-metadata", f"album={album}"])
        if year:
            cmd.extend(["-metadata", f"date={year}"])
        if comment:
            cmd.extend(["-metadata", f"comment={comment}"])
        if genre:
            cmd.extend(["-metadata", f"genre={genre}"])
        if custom_metadata:
            for pair in custom_metadata.split(";"):
                if "=" in pair:
                    cmd.extend(["-metadata", pair.strip()])

        cmd.append(output_path)

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def remove_metadata(
        input_path: str,
        output_path: str,
    ) -> str:
        """
        Strip all metadata from a media file.

        Args:
            input_path: Path to the source file
            output_path: Path for the output file

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-map_metadata", "-1",
            "-c", "copy",
            output_path,
        ]

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def run_custom_ffmpeg(
        command: str,
        timeout: int = 3600,
    ) -> str:
        """
        Run a custom FFmpeg command for advanced use cases not covered by other tools.
        The 'ffmpeg' prefix is optional - it will be added automatically if not present.

        Args:
            command: Full FFmpeg command string (e.g., "-i input.mp4 -vf reverse output.mp4")
            timeout: Maximum execution time in seconds

        Returns:
            JSON string with command result
        """
        ffmpeg = get_ffmpeg_path()

        # Parse command string (posix=False on Windows to preserve backslash paths)
        import shlex
        parts = shlex.split(command, posix=(os.name != "nt"))

        # Remove 'ffmpeg' if user included it
        if parts and parts[0].lower() in ("ffmpeg", "ffmpeg.exe"):
            parts = parts[1:]

        cmd = [ffmpeg] + parts

        result = run_command(cmd, timeout=timeout)
        return json.dumps({
            "success": result["success"],
            "stdout": result["stdout"],
            "stderr": result["stderr"],
            "command": result["command"],
        }, indent=2)

    @mcp.tool()
    def get_ffmpeg_version() -> str:
        """
        Get FFmpeg version and build configuration info.

        Returns:
            JSON string with version info
        """
        ffmpeg = get_ffmpeg_path()
        result = run_command([ffmpeg, "-version"])

        if result["success"]:
            lines = result["stdout"].split("\n")
            version_line = lines[0] if lines else "unknown"
            return json.dumps({
                "version": version_line,
                "full_output": result["stdout"][:2000],
            })
        return json.dumps({"error": result["stderr"]})

    @mcp.tool()
    def list_supported_formats() -> str:
        """
        List all file formats (muxers/demuxers) supported by the installed FFmpeg.

        Returns:
            JSON string with supported formats
        """
        ffmpeg = get_ffmpeg_path()
        result = run_command([ffmpeg, "-formats"])

        if result["success"]:
            return json.dumps({"formats": result["stdout"][:5000]})
        return json.dumps({"error": result["stderr"]})

    @mcp.tool()
    def list_supported_codecs() -> str:
        """
        List all codecs (encoders/decoders) supported by the installed FFmpeg.

        Returns:
            JSON string with supported codecs
        """
        ffmpeg = get_ffmpeg_path()
        result = run_command([ffmpeg, "-codecs"])

        if result["success"]:
            return json.dumps({"codecs": result["stdout"][:8000]})
        return json.dumps({"error": result["stderr"]})

    @mcp.tool()
    def reverse_video(
        input_path: str,
        output_path: str,
        reverse_audio: bool = True,
    ) -> str:
        """
        Reverse a video (play backwards).

        Args:
            input_path: Path to the source video
            output_path: Path for the reversed video
            reverse_audio: Whether to also reverse the audio

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if reverse_audio:
            cmd = [
                ffmpeg, "-y", "-i", input_path,
                "-vf", "reverse",
                "-af", "areverse",
                output_path,
            ]
        else:
            cmd = [
                ffmpeg, "-y", "-i", input_path,
                "-vf", "reverse",
                "-an",
                output_path,
            ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def create_mosaic(
        input_paths: str,
        output_path: str,
        grid: str = "2x2",
    ) -> str:
        """
        Create a video mosaic/grid from multiple video files.

        Args:
            input_paths: Comma-separated list of video file paths
            output_path: Path for the output mosaic video
            grid: Grid layout (e.g., "2x2", "3x2", "2x3")

        Returns:
            JSON string with result
        """
        paths = [validate_file_exists(p.strip()) for p in input_paths.split(",")]
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cols, rows = map(int, grid.split("x"))
        expected = cols * rows

        if len(paths) < expected:
            return json.dumps({"error": f"Need {expected} videos for {grid} grid, got {len(paths)}"})

        cmd = [ffmpeg, "-y"]
        for p in paths[:expected]:
            cmd.extend(["-i", p])

        # Build xstack layout
        layout_parts = []
        for r in range(rows):
            for c in range(cols):
                idx = r * cols + c
                x = f"{c}*w0" if c > 0 else "0"
                y = f"{r}*h0" if r > 0 else "0"
                layout_parts.append(f"{x}_{y}")

        inputs = "".join(f"[{i}:v]" for i in range(expected))
        filter_complex = f"{inputs}xstack=inputs={expected}:layout={'|'.join(layout_parts)}[out]"

        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", "[out]",
            "-c:v", "libx264",
            output_path,
        ])

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "grid": grid})
        return json.dumps({"success": False, "error": result["stderr"]})
