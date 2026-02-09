"""
Utility helpers for the FFmpeg MCP Server.
"""

import subprocess
import shutil
import json
import os
import re
from typing import Optional


def get_ffmpeg_path() -> str:
    """Return the path to the ffmpeg binary, or raise if not found."""
    path = shutil.which("ffmpeg")
    if path is None:
        raise RuntimeError(
            "ffmpeg not found on PATH. Please install ffmpeg: https://ffmpeg.org/download.html"
        )
    return path


def get_ffprobe_path() -> str:
    """Return the path to the ffprobe binary, or raise if not found."""
    path = shutil.which("ffprobe")
    if path is None:
        raise RuntimeError(
            "ffprobe not found on PATH. Please install ffmpeg (includes ffprobe): https://ffmpeg.org/download.html"
        )
    return path


def run_command(cmd: list[str], timeout: int = 600) -> dict:
    """
    Run a shell command and return structured result.
    
    Args:
        cmd: Command and arguments as list
        timeout: Maximum execution time in seconds (default: 600)
    
    Returns:
        dict with keys: success, stdout, stderr, returncode, command
    """
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "returncode": result.returncode,
            "command": subprocess.list2cmdline(cmd),
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "stdout": "",
            "stderr": f"Command timed out after {timeout} seconds",
            "returncode": -1,
            "command": subprocess.list2cmdline(cmd),
        }
    except Exception as e:
        return {
            "success": False,
            "stdout": "",
            "stderr": str(e),
            "returncode": -1,
            "command": subprocess.list2cmdline(cmd),
        }


def probe_media(file_path: str) -> dict:
    """
    Run ffprobe on a file and return parsed JSON metadata.
    
    Args:
        file_path: Path to the media file
        
    Returns:
        Parsed JSON metadata from ffprobe
    """
    ffprobe = get_ffprobe_path()
    cmd = [
        ffprobe,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        file_path,
    ]
    result = run_command(cmd)
    if result["success"]:
        return json.loads(result["stdout"])
    raise RuntimeError(f"ffprobe failed: {result['stderr']}")


def validate_file_exists(file_path: str) -> str:
    """Validate that a file exists and return its absolute path."""
    abs_path = os.path.abspath(file_path)
    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"File not found: {abs_path}")
    return abs_path


def validate_output_path(output_path: str) -> str:
    """Validate and prepare output path (create parent directory if needed)."""
    abs_path = os.path.abspath(output_path)
    parent_dir = os.path.dirname(abs_path)
    if parent_dir and not os.path.exists(parent_dir):
        os.makedirs(parent_dir, exist_ok=True)
    return abs_path


def format_duration(seconds: float) -> str:
    """Convert seconds to HH:MM:SS.ms format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"


def parse_time_to_seconds(time_str: str) -> float:
    """
    Parse a time string to seconds.
    Supports: HH:MM:SS, HH:MM:SS.ms, MM:SS, SS, or raw seconds.
    """
    time_str = time_str.strip()
    
    # Raw number (seconds)
    try:
        return float(time_str)
    except ValueError:
        pass
    
    # HH:MM:SS or HH:MM:SS.ms
    match = re.match(r"(\d+):(\d+):(\d+\.?\d*)", time_str)
    if match:
        h, m, s = match.groups()
        return int(h) * 3600 + int(m) * 60 + float(s)
    
    # MM:SS or MM:SS.ms
    match = re.match(r"(\d+):(\d+\.?\d*)", time_str)
    if match:
        m, s = match.groups()
        return int(m) * 60 + float(s)
    
    raise ValueError(f"Cannot parse time string: {time_str}")


def format_file_size(size_bytes: int) -> str:
    """Format bytes into human-readable size."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.2f} PB"


def escape_filter_path(file_path: str) -> str:
    r"""
    Escape a file path for use INSIDE an FFmpeg filter string.

    FFmpeg filter parser treats these as special:
      - `:` is a key-value separator  → escape to `\:`
      - `\` (backslash) is escape char → convert to `/`
      - `'` used for quoting           → remove wrapping quotes

    Example:
      C:\Users\test\video.mp4  →  C\:/Users/test/video.mp4
    """
    # Convert backslashes to forward slashes first
    p = file_path.replace("\\", "/")
    # Escape colons (e.g., C: → C\:)
    p = p.replace(":", "\\:")
    return p


def escape_filter_text(text: str) -> str:
    r"""
    Escape text for use inside an FFmpeg drawtext filter value.

    Special characters in FFmpeg filter option values:
      - `:` separator  → `\:`
      - `'` quoting    → `\'`  (or avoid quotes entirely)
      - `\` escape    → `\\`
      - `;` filter sep → `\;`
    """
    t = text.replace("\\", "\\\\")
    t = t.replace(":", "\\:")
    t = t.replace("'", "\\'")
    t = t.replace(";", "\\;")
    return t
