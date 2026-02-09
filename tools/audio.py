"""
Audio Processing Tools
=======================
Tools for audio manipulation, mixing, and effects.
"""

import json
import os
from typing import Optional


def register_audio_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        run_command,
        validate_file_exists,
        validate_output_path,
    )

    @mcp.tool()
    def adjust_volume(
        input_path: str,
        output_path: str,
        volume: str = "1.5",
    ) -> str:
        """
        Adjust audio volume of a media file.

        Args:
            input_path: Path to the source file
            output_path: Path for the output file
            volume: Volume level - can be a factor (e.g., "2.0" for double),
                    dB value (e.g., "3dB" or "-5dB"), or percentage

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-af", f"volume={volume}",
            "-c:v", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=1800)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "volume": volume})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def normalize_audio(
        input_path: str,
        output_path: str,
        target_loudness: float = -16.0,
        loudness_range: float = 11.0,
        true_peak: float = -1.5,
    ) -> str:
        """
        Normalize audio loudness using EBU R128 standard (loudnorm filter).

        Args:
            input_path: Path to the source file
            output_path: Path for the output file
            target_loudness: Target integrated loudness in LUFS (default: -16.0)
            loudness_range: Loudness range target in LU (default: 11.0)
            true_peak: Maximum true peak in dBTP (default: -1.5)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        loudnorm = f"loudnorm=I={target_loudness}:LRA={loudness_range}:TP={true_peak}"

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-af", loudnorm,
            "-c:v", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=1800)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def mix_audio(
        video_path: str,
        audio_path: str,
        output_path: str,
        audio_delay: float = 0.0,
        mix_volume: str = "1.0",
        replace_audio: bool = False,
    ) -> str:
        """
        Mix/overlay an audio track onto a video, or replace the video's audio.

        Args:
            video_path: Path to the video file
            audio_path: Path to the audio file to overlay
            output_path: Path for the output file
            audio_delay: Delay in seconds before the audio starts
            mix_volume: Volume of the overlaid audio
            replace_audio: If True, replace original audio entirely; if False, mix together

        Returns:
            JSON string with result
        """
        video_path = validate_file_exists(video_path)
        audio_path = validate_file_exists(audio_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if replace_audio:
            cmd = [
                ffmpeg, "-y",
                "-i", video_path,
                "-i", audio_path,
                "-c:v", "copy",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-shortest",
                output_path,
            ]
        else:
            delay_filter = ""
            if audio_delay > 0:
                delay_ms = int(audio_delay * 1000)
                delay_filter = f"adelay={delay_ms}|{delay_ms},"

            cmd = [
                ffmpeg, "-y",
                "-i", video_path,
                "-i", audio_path,
                "-filter_complex",
                f"[1:a]{delay_filter}volume={mix_volume}[a1];[0:a][a1]amix=inputs=2:duration=first:dropout_transition=3[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy",
                output_path,
            ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def remove_audio(
        input_path: str,
        output_path: str,
    ) -> str:
        """
        Remove all audio tracks from a video file.

        Args:
            input_path: Path to the source video
            output_path: Path for the muted video

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y", "-i", input_path, "-an", "-c:v", "copy", output_path]

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def add_fade_audio(
        input_path: str,
        output_path: str,
        fade_in: float = 0.0,
        fade_out: float = 0.0,
    ) -> str:
        """
        Add audio fade-in and/or fade-out effects.

        Args:
            input_path: Path to the source file
            output_path: Path for the output file
            fade_in: Fade-in duration in seconds (0 = no fade-in)
            fade_out: Fade-out duration in seconds (0 = no fade-out)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        filters = []
        if fade_in > 0:
            filters.append(f"afade=t=in:st=0:d={fade_in}")
        if fade_out > 0:
            # We need duration for fade-out; get it via ffprobe
            from utils import probe_media
            meta = probe_media(input_path)
            dur = float(meta.get("format", {}).get("duration", 0))
            fade_start = dur - fade_out
            filters.append(f"afade=t=out:st={fade_start}:d={fade_out}")

        if not filters:
            return json.dumps({"error": "Specify at least fade_in or fade_out > 0"})

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-af", ",".join(filters),
            "-c:v", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=1800)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def generate_waveform(
        input_path: str,
        output_path: str,
        width: int = 1920,
        height: int = 200,
        color: str = "0x00FF00",
        bg_color: str = "0x000000",
    ) -> str:
        """
        Generate a waveform visualization image from an audio file.

        Args:
            input_path: Path to the audio/video file
            output_path: Path for the output image (.png)
            width: Image width in pixels
            height: Image height in pixels
            color: Waveform color in hex (e.g., "0x00FF00")
            bg_color: Background color in hex

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-filter_complex",
            f"showwavespic=s={width}x{height}:colors={color}",
            "-frames:v", "1",
            output_path,
        ]

        result = run_command(cmd, timeout=300)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def generate_spectrogram(
        input_path: str,
        output_path: str,
        width: int = 1920,
        height: int = 512,
    ) -> str:
        """
        Generate a spectrogram visualization image from an audio file.

        Args:
            input_path: Path to the audio/video file
            output_path: Path for the output image (.png)
            width: Image width in pixels
            height: Image height in pixels

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-lavfi", f"showspectrumpic=s={width}x{height}:mode=combined:color=intensity",
            "-frames:v", "1",
            output_path,
        ]

        result = run_command(cmd, timeout=300)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})
