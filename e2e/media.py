import os
import subprocess
from datetime import datetime
from functools import cache
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

XMP = (
    '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
    '<rdf:Description xmlns:GCamera="http://ns.google.com/photos/1.0/camera/" GCamera:MicroVideo="1" '
    'GCamera:MicroVideoVersion="1" GCamera:MicroVideoOffset="{}"/></rdf:RDF></x:xmpmeta>'
)


def exif(taken: datetime) -> Image.Exif:
    tags = Image.Exif()
    tags[0x0132] = tags.get_ifd(0x8769)[0x9003] = f"{taken:%Y:%m:%d %H:%M:%S}"
    return tags


def photo(taken: datetime, size: int = 0, **options) -> bytes:
    file = BytesIO()
    Image.effect_noise((320, 240), 60).convert("RGB").save(file, "JPEG", exif=exif(taken), **options)
    return file.getvalue() + os.urandom(max(16, size - file.tell()))


def png() -> bytes:
    file = BytesIO()
    Image.effect_noise((320, 240), 60).save(file, "PNG")
    return file.getvalue() + os.urandom(16)


@cache
def base_video(suffix: str) -> bytes:
    with TemporaryDirectory() as folder:
        path = Path(folder) / f"video{suffix}"
        source = ["-f", "lavfi", "-i", "testsrc2=duration=1:size=320x240:rate=15"]
        subprocess.run(["ffmpeg", "-loglevel", "error", *source, "-pix_fmt", "yuv420p", path], check=True)
        return path.read_bytes()


def video(suffix: str = ".mp4", size: int = 16) -> bytes:
    # unique free box
    tail = os.urandom(size)
    return base_video(suffix) + (8 + len(tail)).to_bytes(4) + b"free" + tail


def motion_photo(taken: datetime) -> bytes:
    clip = video()
    return photo(taken, xmp=XMP.format(len(clip)).encode()) + clip
