"""Encode the demo frames into an MP4 (1920x1080, 15 fps, H.264).

usage: python encode.py <frames_dir> <output.mp4>
"""
import subprocess
import sys

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    FFMPEG = "ffmpeg"

frames, out = sys.argv[1], sys.argv[2]
subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-framerate", "15",
                "-i", f"{frames}/f%05d.png",
                "-vf", "scale=1920:1080:flags=lanczos",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                "-preset", "slow", "-movflags", "+faststart", out],
               check=True)
print("written", out)
