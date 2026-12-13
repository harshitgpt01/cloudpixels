"""Validate registration metadata before allocating a job."""

TYPES = {"image/jpeg", "image/png", "image/webp"}


def registration(data):
    if not isinstance(data, dict) or set(data) - {"filename", "contentType", "size", "width", "height"}:
        raise ValueError("Invalid request fields")
    name, content_type, size = data.get("filename"), data.get("contentType"), data.get("size")
    if not isinstance(name, str) or not name.strip() or len(name) > 255 or any(ord(c) < 32 for c in name):
        raise ValueError("Invalid filename")
    if content_type not in TYPES or type(size) is not int or not 1 <= size <= 10_000_000:
        raise ValueError("Expected a JPEG, PNG or WebP up to 10 MB")
    dims = [data.get("width"), data.get("height")]
    if any(v is not None for v in dims) and any(type(v) is not int or not 1 <= v <= 4096 for v in dims):
        raise ValueError("Provide both dimensions between 1 and 4096")
    return name, content_type, size, dims if dims[0] is not None else None
