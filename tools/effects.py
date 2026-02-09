"""
Video Effects & Filters Tools
==============================
Tools for applying visual filters, overlays, and effects.
"""

import json
import os
from typing import Optional


def register_effects_tools(mcp):
    from utils import (
        get_ffmpeg_path,
        run_command,
        validate_file_exists,
        validate_output_path,
        escape_filter_path,
        escape_filter_text,
    )

    @mcp.tool()
    def add_text_overlay(
        input_path: str,
        output_path: str,
        text: str,
        font_size: int = 48,
        font_color: str = "white",
        font_file: Optional[str] = None,
        x: str = "(w-text_w)/2",
        y: str = "(h-text_h)/2",
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        box: bool = True,
        box_color: str = "black@0.5",
        border_w: int = 0,
        shadow_x: int = 0,
        shadow_y: int = 0,
    ) -> str:
        """
        Add text overlay/watermark to a video. Windows-safe (handles path escaping).

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            text: Text to display
            font_size: Font size in pixels
            font_color: Font color (e.g., "white", "yellow", "#FF0000")
            font_file: Path to a .ttf font file. Optional.
                Windows: "C:/Windows/Fonts/arialbd.ttf"
                macOS:   "/Library/Fonts/Arial Bold.ttf"
                Linux:   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            x: Horizontal position expression (default: centered). Examples: "10" (left), "w-text_w-10" (right)
            y: Vertical position expression (default: centered). Examples: "10" (top), "h-text_h-10" (bottom)
            start_time: When to start showing text (seconds, None=from beginning)
            end_time: When to stop showing text (seconds, None=until end)
            box: Whether to add a background box behind text
            box_color: Background box color with transparency (e.g., "black@0.5")
            border_w: Text border/outline width (0 = no border)
            shadow_x: Shadow X offset (0 = no shadow)
            shadow_y: Shadow Y offset (0 = no shadow)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        # Escape text for FFmpeg filter (Windows-safe: no single quotes, escape : and ,)
        escaped_text = escape_filter_text(text)

        # Build drawtext filter - avoid single quotes, escape all special chars
        drawtext = f"drawtext=text={escaped_text}:fontsize={font_size}:fontcolor={font_color}:x={x}:y={y}"

        # Font file path (Windows-safe: C:\Windows\Fonts\x.ttf -> C\:/Windows/Fonts/x.ttf)
        if font_file:
            escaped_font = escape_filter_path(font_file)
            drawtext += f":fontfile={escaped_font}"

        if box:
            # Escape @ in box_color for filter parser
            safe_box_color = box_color.replace(":", "\\:")
            drawtext += f":box=1:boxcolor={safe_box_color}:boxborderw=10"

        if border_w > 0:
            drawtext += f":borderw={border_w}:bordercolor=black"

        if shadow_x != 0 or shadow_y != 0:
            drawtext += f":shadowx={shadow_x}:shadowy={shadow_y}:shadowcolor=black@0.6"

        if start_time is not None:
            if end_time is not None:
                # Use between() with escaped commas for Windows compatibility
                drawtext += f":enable=between(t\\,{start_time}\\,{end_time})"
            else:
                drawtext += f":enable=gte(t\\,{start_time})"
        elif end_time is not None:
            drawtext += f":enable=lte(t\\,{end_time})"

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", drawtext,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def add_image_overlay(
        input_path: str,
        overlay_path: str,
        output_path: str,
        x: str = "10",
        y: str = "10",
        opacity: float = 1.0,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> str:
        """
        Add an image overlay (watermark/logo) to a video.

        Args:
            input_path: Path to the source video
            overlay_path: Path to the overlay image (PNG with transparency recommended)
            output_path: Path for the output video
            x: Horizontal position (e.g., "10", "W-w-10" for right side, "(W-w)/2" for center)
            y: Vertical position (e.g., "10", "H-h-10" for bottom, "(H-h)/2" for center)
            opacity: Overlay opacity (0.0-1.0)
            start_time: When to start showing overlay (seconds)
            end_time: When to stop showing overlay (seconds)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        overlay_path = validate_file_exists(overlay_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        filter_parts = []
        if opacity < 1.0:
            filter_parts.append(f"[1:v]format=rgba,colorchannelmixer=aa={opacity}[ovr]")
            overlay_ref = "[ovr]"
        else:
            overlay_ref = "[1:v]"

        enable = ""
        if start_time is not None or end_time is not None:
            if start_time is not None and end_time is not None:
                # Use between() with properly escaped commas
                enable = f":enable=between(t\\,{start_time}\\,{end_time})"
            elif start_time is not None:
                enable = f":enable=gte(t\\,{start_time})"
            else:
                enable = f":enable=lte(t\\,{end_time})"

        filter_parts.append(f"[0:v]{overlay_ref}overlay={x}:{y}{enable}")
        filter_complex = ";".join(filter_parts)

        cmd = [
            ffmpeg, "-y",
            "-i", input_path,
            "-i", overlay_path,
            "-filter_complex", filter_complex,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def apply_video_filter(
        input_path: str,
        output_path: str,
        filter_name: str,
        filter_params: Optional[str] = None,
    ) -> str:
        """
        Apply a named FFmpeg video filter.

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            filter_name: FFmpeg filter name (e.g., "blur", "sharpen", "eq", "curves",
                         "hue", "colorbalance", "unsharp", "boxblur", "edgedetect",
                         "negate", "vignette", "noise", "deband", "deflicker")
            filter_params: Filter parameters string (e.g., for eq: "brightness=0.1:contrast=1.2")

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        vf = filter_name
        if filter_params:
            vf = f"{filter_name}={filter_params}"

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", vf,
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "filter": vf})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def add_fade(
        input_path: str,
        output_path: str,
        fade_in_duration: float = 0.0,
        fade_out_duration: float = 0.0,
    ) -> str:
        """
        Add video fade-in and/or fade-out effects.

        Args:
            input_path: Path to the source video
            output_path: Path for the output video
            fade_in_duration: Fade-in duration in seconds (0 = no fade-in)
            fade_out_duration: Fade-out duration in seconds (0 = no fade-out)

        Returns:
            JSON string with result
        """
        input_path = validate_file_exists(input_path)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        filters = []
        if fade_in_duration > 0:
            frames_in = int(fade_in_duration * 30)  # Approximate at 30fps
            filters.append(f"fade=t=in:st=0:d={fade_in_duration}")

        if fade_out_duration > 0:
            from utils import probe_media
            meta = probe_media(input_path)
            dur = float(meta.get("format", {}).get("duration", 0))
            fade_start = dur - fade_out_duration
            filters.append(f"fade=t=out:st={fade_start}:d={fade_out_duration}")

        if not filters:
            return json.dumps({"error": "Specify at least one fade duration > 0"})

        cmd = [
            ffmpeg, "-y", "-i", input_path,
            "-vf", ",".join(filters),
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def picture_in_picture(
        main_video: str,
        pip_video: str,
        output_path: str,
        pip_width: int = 320,
        pip_x: str = "W-w-10",
        pip_y: str = "10",
    ) -> str:
        """
        Create a picture-in-picture effect with two videos.

        Args:
            main_video: Path to the main (background) video
            pip_video: Path to the PiP (overlay) video
            output_path: Path for the output video
            pip_width: Width of the PiP video (height auto-calculated)
            pip_x: Horizontal position of PiP (default: top-right corner)
            pip_y: Vertical position of PiP (default: top-right corner)

        Returns:
            JSON string with result
        """
        main_video = validate_file_exists(main_video)
        pip_video = validate_file_exists(pip_video)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [
            ffmpeg, "-y",
            "-i", main_video,
            "-i", pip_video,
            "-filter_complex",
            f"[1:v]scale={pip_width}:-1[pip];[0:v][pip]overlay={pip_x}:{pip_y}",
            "-c:a", "copy",
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def side_by_side(
        left_video: str,
        right_video: str,
        output_path: str,
        orientation: str = "horizontal",
    ) -> str:
        """
        Place two videos side by side (horizontally or vertically).

        Args:
            left_video: Path to the first video (left/top)
            right_video: Path to the second video (right/bottom)
            output_path: Path for the output video
            orientation: "horizontal" (side by side) or "vertical" (stacked)

        Returns:
            JSON string with result
        """
        left_video = validate_file_exists(left_video)
        right_video = validate_file_exists(right_video)
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        if orientation == "vertical":
            stack = "vstack=inputs=2"
        else:
            stack = "hstack=inputs=2"

        cmd = [
            ffmpeg, "-y",
            "-i", left_video,
            "-i", right_video,
            "-filter_complex", stack,
            output_path,
        ]

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path})
        return json.dumps({"success": False, "error": result["stderr"]})

    @mcp.tool()
    def create_slideshow(
        image_paths: str,
        output_path: str,
        duration_per_image: float = 3.0,
        transition: str = "fade",
        transition_duration: float = 1.0,
        fps: int = 30,
    ) -> str:
        """
        Create a slideshow video from a list of images with transitions.

        Args:
            image_paths: Comma-separated list of image file paths
            output_path: Path for the output video
            duration_per_image: How long each image is shown (seconds)
            transition: Transition type (fade, wipeleft, wiperight, wipeup, wipedown, slideleft, slideright)
            transition_duration: Duration of transition between images (seconds)
            fps: Output video frame rate

        Returns:
            JSON string with result
        """
        paths = [validate_file_exists(p.strip()) for p in image_paths.split(",")]
        output_path = validate_output_path(output_path)
        ffmpeg = get_ffmpeg_path()

        cmd = [ffmpeg, "-y"]

        # Add each image as input with duration
        for p in paths:
            cmd.extend(["-loop", "1", "-t", str(duration_per_image), "-i", p])

        # Build xfade filter chain
        if len(paths) == 1:
            cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", output_path])
        else:
            filter_parts = []
            offset = duration_per_image - transition_duration

            if len(paths) == 2:
                filter_parts.append(
                    f"[0:v][1:v]xfade=transition={transition}:duration={transition_duration}:offset={offset}[out]"
                )
            else:
                # Chain multiple xfade filters
                prev = "[0:v]"
                for i in range(1, len(paths)):
                    current_offset = offset + (i - 1) * (duration_per_image - transition_duration)
                    if i < len(paths) - 1:
                        out_label = f"[v{i}]"
                    else:
                        out_label = "[out]"
                    filter_parts.append(
                        f"{prev}[{i}:v]xfade=transition={transition}:duration={transition_duration}:offset={current_offset}{out_label}"
                    )
                    prev = out_label if i < len(paths) - 1 else ""

            filter_complex = ";".join(filter_parts)
            cmd.extend([
                "-filter_complex", filter_complex,
                "-map", "[out]",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-r", str(fps),
                output_path,
            ])

        result = run_command(cmd, timeout=3600)
        if result["success"]:
            return json.dumps({"success": True, "output_path": output_path, "images_count": len(paths)})
        return json.dumps({"success": False, "error": result["stderr"]})
