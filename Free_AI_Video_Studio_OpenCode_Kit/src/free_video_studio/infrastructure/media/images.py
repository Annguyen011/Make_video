"""Image validation and normalization (baseline §13).

Accepts static JPG/PNG/WebP only, verifies magic bytes through Pillow,
rejects corrupt/oversized/decompression-bomb/animated files, applies EXIF
orientation, flattens transparency, strips metadata and returns a clean RGB
PNG. The user's original file is never modified.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from ...domain.errors import ErrorCode, StudioError, err

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass(frozen=True)
class NormalizedImage:
    data: bytes
    width: int
    height: int
    original_format: str

    @property
    def mime(self) -> str:
        return "image/png"


def normalize_image_bytes(
    raw: bytes,
    *,
    max_mib: int = 25,
    max_pixels: int = 40_000_000,
    background: tuple[int, int, int] = (24, 24, 28),
) -> NormalizedImage:
    if not raw:
        raise err(ErrorCode.IMAGE_INVALID, "Tệp ảnh rỗng.")
    if len(raw) > max_mib * 1024 * 1024:
        raise err(
            ErrorCode.IMAGE_INVALID,
            f"Ảnh vượt quá {max_mib} MiB.",
            "Chọn ảnh nhỏ hơn hoặc nén trước.",
        )
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = probe.format or ""
            if fmt not in ALLOWED_FORMATS:
                raise err(
                    ErrorCode.IMAGE_INVALID,
                    f"Định dạng ảnh không hỗ trợ: {fmt or 'không rõ'}. Chỉ nhận JPG/PNG/WebP tĩnh.",
                )
            width, height = probe.size
            if width * height > max_pixels:
                raise err(
                    ErrorCode.IMAGE_INVALID,
                    f"Ảnh quá lớn ({width}x{height} > {max_pixels} pixels).",
                    "Giảm kích thước ảnh.",
                )
            if getattr(probe, "n_frames", 1) > 1 or getattr(probe, "is_animated", False):
                raise err(
                    ErrorCode.IMAGE_INVALID,
                    "Ảnh động (animated) không được hỗ trợ.",
                    "Chọn một khung hình tĩnh.",
                )
            probe.verify()
        # Reopen after verify: Pillow requires a fresh handle to load pixels.
        with Image.open(io.BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
                canvas = Image.new("RGB", img.size, background)
                canvas.paste(img, mask=img.getchannel("A"))
                img = canvas
            else:
                img = img.convert("RGB")
            out = io.BytesIO()
            img.save(out, format="PNG", optimize=True)
            return NormalizedImage(
                data=out.getvalue(),
                width=img.width,
                height=img.height,
                original_format=fmt,
            )
    except UnidentifiedImageError as exc:
        raise err(ErrorCode.IMAGE_INVALID, "Tệp không phải ảnh hợp lệ.") from exc
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise err(ErrorCode.IMAGE_INVALID, f"Ảnh hỏng hoặc không đọc được: {exc}") from exc


def normalize_image_file(
    path: Path | str,
    *,
    max_mib: int = 25,
    max_pixels: int = 40_000_000,
) -> NormalizedImage:
    path = Path(path)
    if not path.is_file():
        raise err(ErrorCode.FILE_MISSING, f"Không tìm thấy ảnh: {path.name}")
    if path.is_symlink():
        raise err(ErrorCode.PATH_UNSAFE, "Không nhập ảnh qua symlink.")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise StudioError(ErrorCode.PERMISSION_DENIED, f"Không đọc được ảnh: {exc}") from exc
    return normalize_image_bytes(raw, max_mib=max_mib, max_pixels=max_pixels)


def fit_contain(width: int, height: int, canvas_w: int, canvas_h: int) -> tuple[int, int, int, int]:
    """Return (x, y, w, h) for a padded fit inside the canvas."""
    if width <= 0 or height <= 0:
        raise err(ErrorCode.IMAGE_INVALID, "Kích thước ảnh không hợp lệ.")
    scale = min(canvas_w / width, canvas_h / height)
    w = max(2, int(round(width * scale)))
    h = max(2, int(round(height * scale)))
    return (canvas_w - w) // 2, (canvas_h - h) // 2, w, h


def fit_cover(width: int, height: int, canvas_w: int, canvas_h: int) -> tuple[int, int, int, int]:
    """Return source crop box (x, y, w, h) filling the canvas without distortion."""
    if width <= 0 or height <= 0:
        raise err(ErrorCode.IMAGE_INVALID, "Kích thước ảnh không hợp lệ.")
    scale = max(canvas_w / width, canvas_h / height)
    crop_w = min(width, int(round(canvas_w / scale)))
    crop_h = min(height, int(round(canvas_h / scale)))
    return (width - crop_w) // 2, (height - crop_h) // 2, crop_w, crop_h
