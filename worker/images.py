"""Bounded image transforms without network or filesystem access."""

from io import BytesIO

from PIL import Image, ImageOps

MAX_BYTES = 10_000_000
MAX_PIXELS = 25_000_000
FORMATS = ("JPEG", "PNG", "WEBP")


class InvalidImage(ValueError):
    """The input cannot be processed by retrying unchanged."""


def _decode(data: bytes) -> tuple[Image.Image, str]:
    if not 0 < len(data) <= MAX_BYTES:
        raise InvalidImage("Expected a nonempty image up to 10 MB")
    try:
        with Image.open(BytesIO(data), formats=FORMATS) as source:
            if source.width * source.height > MAX_PIXELS:
                raise InvalidImage("Image exceeds 25 megapixels")
            if getattr(source, "is_animated", False):
                raise InvalidImage("Animated images are unsupported")
            fmt = source.format
            source.load()
            ImageOps.exif_transpose(source, in_place=True)
            alpha = source.has_transparency_data
            clean = source.convert("RGBA" if alpha else "RGB")
            clean.info.clear()
            return clean, fmt
    except InvalidImage:
        raise
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError) as exc:
        raise InvalidImage("Corrupt or unsupported image") from exc


def transform(data: bytes, custom: tuple[int, int] | None = None) -> dict[str, bytes]:
    """Return same-format thumbnail and optionally one independent custom fit."""
    boxes = {"thumbnail": (300, 300)}
    if custom is not None:
        if not isinstance(custom, tuple) or len(custom) != 2 or any(
            type(n) is not int or not 1 <= n <= 4096 for n in custom
        ):
            raise ValueError("Expected two integer dimensions between 1 and 4096")
        boxes["custom"] = custom

    source, fmt = _decode(data)
    results = {}
    with source:
        for name, bounds in boxes.items():
            with source.copy() as output, BytesIO() as buffer:
                output.thumbnail(bounds, Image.Resampling.LANCZOS)
                output.save(buffer, format=fmt)
                results[name] = buffer.getvalue()
    return results
