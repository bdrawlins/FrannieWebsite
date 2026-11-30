#!/usr/bin/env python3
"""Prepare site photos for the web.

Each JPEG in assets/ becomes a full copy no longer than FULL_LONG_EDGE (the
lightbox and page `src`) plus a thumbnail in assets/thumbs/ whose short edge is
THUMB_SHORT_EDGE (the grids pick it through `srcset`). Camera metadata,
including any location, is dropped and EXIF rotation is applied to the pixels.

Run after adding or replacing a photo:

    make images

Already-optimized photos are left alone, so rerunning does not degrade them.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
THUMBS = ASSETS / "thumbs"
FULL_LONG_EDGE = 1600
THUMB_SHORT_EDGE = 640
FULL_QUALITY = 82
THUMB_QUALITY = 78
# A full copy larger than this is re-encoded even when its size is fine.
REENCODE_ABOVE_BYTES = 450_000
EXIF_ORIENTATION = 0x0112


def save(image: Image.Image, path: Path, quality: int) -> None:
    image.save(path, "JPEG", quality=quality, optimize=True, progressive=True)


def main() -> int:
    THUMBS.mkdir(exist_ok=True)
    for path in sorted(ASSETS.iterdir()):
        if path.suffix.lower() not in {".jpg", ".jpeg"}:
            continue

        before = path.stat().st_size
        with Image.open(path) as source:
            rotated = source.getexif().get(EXIF_ORIENTATION, 1) != 1
            has_metadata = bool(source.getexif())
            image = ImageOps.exif_transpose(source).convert("RGB")

        rewrite = (
            max(image.size) > FULL_LONG_EDGE
            or before > REENCODE_ABOVE_BYTES
            or rotated
            or has_metadata
        )
        if rewrite:
            image.thumbnail((FULL_LONG_EDGE, FULL_LONG_EDGE), Image.Resampling.LANCZOS)
            save(image, path, FULL_QUALITY)

        thumb_path = THUMBS / path.name
        if rewrite or not thumb_path.exists() or thumb_path.stat().st_mtime < path.stat().st_mtime:
            scale = min(1.0, THUMB_SHORT_EDGE / min(image.size))
            thumb = image.resize(
                (round(image.width * scale), round(image.height * scale)),
                Image.Resampling.LANCZOS,
            )
            save(thumb, thumb_path, THUMB_QUALITY)

        with Image.open(thumb_path) as thumb:
            thumb_size = thumb.size
        print(
            f"{path.name}: {image.width}x{image.height} {path.stat().st_size // 1024} KB"
            f"{' (was ' + str(before // 1024) + ' KB)' if rewrite else ''}; "
            f"thumb {thumb_size[0]}x{thumb_size[1]} {thumb_path.stat().st_size // 1024} KB"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
