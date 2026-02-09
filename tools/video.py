"""
Video Editing Tools
====================
Tools for cutting, merging, resizing, and manipulating video.
"""

import json
import os
import tempfile
from typing import Optional


def register_video_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        run_command,
        validate_file_exists,
        validate_output_path,
    )

    @mcp.tool()
    def trim_video(
        input_path: str,
        output_path: str,
        start_time: str,
        end_time: Optional[str] = None,
        duration: Optional[str] = None,
    ) -> str:
        """
        Trim/cut a segment from a video file.

        Args:
            input_path: Path to the source video
            output_path: Path for the trimmed video
            start_time: Start time (e.g., "00:01:30" or "90")
            end_time: End time (e.g., "00:02:00" or "120"). Mutually exclusive with duration.
            duration: Duration of the segment (e.g., "00:00:30" or "30"). Mutually exclusive with end_time.

        Returns:
            JSON string with trim result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y", "-ss", start_time, "-i", input_path]

        if end_time:
            cmd.extend(["-to", end_time])
        elif duration:
            cmd.extend(["-t", duration])

        cmd.extend(["-c", "copy", "-avoid_negative_ts", "make_zero", output_path])

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "command": result["command"]})
        return json.dumps({"success": False, "error": result["stderr"], "command": result["command"]})

    @mcp.tool()
    def merge_videos(
        input_paths: str,
        output_path: str,
        method: str = "concat_demuxer",
    ) -> str:
        """
        Merge/concatenate multiple video files into one.

        Args:
            input_paths: Comma-separated list of input video file paths
            output_path: Path for the merged video
            method: Merge method ('concat_demuxer' for same codec files, 'concat_filter' for different codecs)

        Returns:
            JSON string with merge result
        """
        paths = [validate_file_exists(p.strip()) for p in input_paths.split(",")]
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if method == "concat_demuxer":
            # Create temporary concat file
            concat_file = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False)
            try:
                for p in paths:
                    safe_path = p.replace("\\", "/")  # FFmpeg concat demuxer treats \ as escape
                    concat_file.write(f"file '{safe_path}'\n")
                concat_file.close()

                cmd = [
                    ffmpeg, "-y",
                    "-f", "concat", "-safe", "0",
                    "-i", concat_file.name,
                    "-c", "copy",
                    output_path,
                ]
                result = run_command(cmd, timeout=3600)
            finally:
                os.unlink(concat_file.name)
        else:
            # concat filter (re-encodes but handles different codecs)
            cmd = [ffmpeg, "-y"]
            for p in paths:
                cmd.extend(["-i", p])

            filter_parts = []
            for i in range(len(paths)):
                filter_parts.append(f"[{i}:v:0][{i}:a:0]")
            filter_complex = "".join(filter_parts) + f"concat=n={len(paths)}:v=1:a=1[outv][outa]"

            cmd.extend([
                "-filter_complex", filter_complex,
                "-map", "[outv]", "-map", "[outa]",
                output_path,
            ])
            result = run_command(cmd, timeout=3600)

        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "files_merged": len(paths)})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def resize_video(
        input_path: str,
        output_path: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
        scale: Optional[str] = None,
    ) -> str:
        """
        Resize/scale a video to specific dimensions.

        Args:
            input_path: Path to the source video
            output_path: Path for the resized video
            width: Target width in pixels (use -1 for auto based on height)
            height: Target height in pixels (use -1 for auto based on width)
            scale: Preset scale string (e.g., "1920:1080", "1280:-1", "iw/2:ih/2")

        Returns:
            JSON string with resize result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if scale:
            scale_filter = f"scale={scale}"
        elif width and height:
            scale_filter = f"scale={width}:{height}"
        elif width:
            scale_filter = f"scale={width}:-2"
        elif height:
            scale_filter = f"scale=-2:{height}"
        else:
            return json.dumps({"error": "Specify width, height, or scale"})

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", scale_filter,
            "-c:a", "copy",
            output_path,
        ]
        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def change_speed(
        input_path: str,
        output_path: str,
        speed_factor: float = 2.0,
        adjust_audio: bool = True,
    ) -> str:
        """
        Change the playback speed of a video.

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            speed_factor: Speed multiplier (0.5 = half speed, 2.0 = double speed, etc.)
            adjust_audio: Whether to adjust audio speed/pitch to match

        Returns:
            JSON string with speed change result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        video_filter = f"setpts={1/speed_factor}*PTS"

        if adjust_audio:
            audio_filter = f"atempo={speed_factor}"
            # atempo only supports 0.5-2.0, chain filters for larger values
            if speed_factor > 2.0:
                chain = []
                remaining = speed_factor
                while remaining > 2.0:
                    chain.append("atempo=2.0")
                    remaining /= 2.0
                chain.append(f"atempo={remaining}")
                audio_filter = ",".join(chain)
            elif speed_factor < 0.5:
                chain = []
                remaining = speed_factor
                while remaining < 0.5:
                    chain.append("atempo=0.5")
                    remaining /= 0.5
                chain.append(f"atempo={remaining}")
                audio_filter = ",".join(chain)

            cmd = [
                ffmpeg, "-y", "-i", input_path,
                "-filter:v", video_filter,
                "-filter:a", audio_filter,
                output_path,
            ]
        else:
            cmd = [
                ffmpeg, "-y", "-i", input_path,
                "-filter:v", video_filter,
                "-an",
                output_path,
            ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "speed_factor": speed_factor})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def extract_frames(
        input_path: str,
        output_dir: str,
        fps: Optional[float] = None,
        start_time: Optional[str] = None,
        duration: Optional[str] = None,
        format: str = "png",
    ) -> str:
        """
        Extract frames from a video as image files.

        Args:
            input_path: Path to the source video
            output_dir: Directory to save extracted frames
            fps: Frames per second to extract (None = all frames)
            start_time: Start time for extraction
            duration: Duration to extract frames from
            format: Output image format (png, jpg, bmp)

        Returns:
            JSON string with extraction result
        """
        input_path = validate_file_exists(input_path)
        os.makedirs(output_dir, exist_ok=True)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y"]

        if start_time:
            cmd.extend(["-ss", start_time])
        if duration:
            cmd.extend(["-t", duration])

        cmd.extend(["-i", input_path])

        if fps:
            cmd.extend(["-vf", f"fps={fps}"])

        output_pattern = os.path.join(output_dir, f"frame_%06d.{format}")
        cmd.append(output_pattern)

        result = run_command(cmd, timeout=1800)
        if result["success"]:
            extracted = len([f for f in os.listdir(output_dir) if f.startswith("frame_")])
            return json.dumps({
                "success": True,
                "output_dir": output_dir,
                "frames_extracted": extracted,
            })
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def create_video_from_images(
        input_pattern: str,
        output_path: str,
        fps: int = 30,
        video_codec: str = "libx264",
        crf: int = 18,
    ) -> str:
        """
        Create a video from a sequence of images.

        Args:
            input_pattern: Glob pattern for input images (e.g., "/path/to/frames/frame_%06d.png")
            output_path: Path for the output video
            fps: Frames per second
            video_codec: Video codec to use
            crf: Quality factor (lower = better)

        Returns:
            JSON string with creation result
        """
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y",
            "-framerate", str(fps),
            "-i", input_pattern,
            "-c:v", video_codec,
            "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def rotate_video(
        input_path: str,
        output_path: str,
        angle: int = 90,
    ) -> str:
        """
        Rotate a video by a specified angle.

        Args:
            input_path: Path to the source video
            output_path: Path for the rotated video
            angle: Rotation angle in degrees (90, 180, 270, or arbitrary)

        Returns:
            JSON string with rotation result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if angle == 90:
            vf = "transpose=1"
        elif angle == 180:
            vf = "transpose=1,transpose=1"
        elif angle == 270:
            vf = "transpose=2"
        else:
            radians = angle * 3.14159265 / 180
            vf = f"rotate={radians}"

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", vf,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "angle": angle})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def crop_video(
        input_path: str,
        output_path: str,
        width: int = 640,
        height: int = 480,
        x: int = 0,
        y: int = 0,
    ) -> str:
        """
        Crop a region from a video.

        Args:
            input_path: Path to the source video
            output_path: Path for the cropped video
            width: Crop region width
            height: Crop region height
            x: Horizontal offset from the left
            y: Vertical offset from the top

        Returns:
            JSON string with crop result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", f"crop={width}:{height}:{x}:{y}",
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def add_thumbnail(
        video_path: str,
        thumbnail_path: str,
        output_path: str,
    ) -> str:
        """
        Add a thumbnail/poster image to a video file (MP4).

        Args:
            video_path: Path to the video file
            thumbnail_path: Path to the thumbnail image
            output_path: Path for the output video

        Returns:
            JSON string with result
        """
        video_path = validate_file_exists(video_path)
        thumbnail_path = validate_file_exists(thumbnail_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y",
            "-i", video_path,
            "-i", thumbnail_path,
            "-map", "0", "-map", "1",
            "-c", "copy",
            "-disposition:v:1", "attached_pic",
            output_path,
        ]

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def generate_thumbnail(
        input_path: str,
        output_path: str,
        time: str = "00:00:01",
    ) -> str:
        """
        Extract a single frame as a thumbnail image from a video.

        Args:
            input_path: Path to the video file
            output_path: Path for the output image (.jpg, .png)
            time: Timestamp to extract the frame from

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y",
            "-ss", time,
            "-i", input_path,
            "-vframes", "1",
            "-q:v", "2",
            output_path,
        ]

        result = run_command(cmd)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})
