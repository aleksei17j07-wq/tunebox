"""Системный ffmpeg, а если его нет (обычно на Windows), то из пакета imageio-ffmpeg."""

import shutil


def ffmpeg_path() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()
