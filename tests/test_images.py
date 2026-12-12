from io import BytesIO

import pytest
from PIL import Image

from worker.images import InvalidImage, transform


def fixture(size=(16, 10), fmt="PNG", **options):
    with Image.new("RGB", size, "blue") as im, BytesIO() as buffer:
        im.save(buffer, fmt, **options)
        return buffer.getvalue()


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
@pytest.mark.parametrize("size,target", [
    ((1920, 1080), (300, 169)), ((1080, 1920), (169, 300)),
    ((2, 3), (2, 3)), ((5000, 1), (300, 1)),
])
def test_fit(fmt, size, target):
    result = transform(fixture(size, fmt))
    assert list(result) == ["thumbnail"]
    with Image.open(BytesIO(result["thumbnail"])) as out:
        out.load()
        assert (out.size, out.format) == (target, fmt)


def test_exif_and_independent_custom():
    tags = Image.Exif()
    tags[274] = 6
    tags[34853] = {1: "N"}
    data = fixture((1000, 500), "JPEG", exif=tags)
    assert 34853 in Image.open(BytesIO(data)).getexif()
    outputs = transform(data, (4096, 800))
    for key, size in [("thumbnail", (150, 300)), ("custom", (400, 800))]:
        with Image.open(BytesIO(outputs[key])) as out:
            out.load()
            assert out.size == size
            assert not out.getexif()


def test_alpha():
    with Image.new("RGBA", (500, 500), (0, 0, 0, 77)) as im, BytesIO() as buf:
        im.save(buf, "PNG")
        result = transform(buf.getvalue(), (1, 1))
    with Image.open(BytesIO(result["custom"])) as out:
        assert out.size == (1, 1)
        assert out.getpixel((0, 0))[3] == 77


@pytest.mark.parametrize("box", [(True, 1), (1, 0), (-1, 2), (1, 4097),
                                 (1.0, 2), ("2", 3), (1,), (1, 2, 3), 3])
def test_bad_box(box):
    with pytest.raises(ValueError, match="dimensions"):
        transform(fixture(), box)


@pytest.mark.parametrize("data", [b"", b"bad", fixture(fmt="GIF"),
                                  fixture((500, 500))[:100], fixture(fmt="JPEG")[:80]])
def test_reject(data):
    with pytest.raises(InvalidImage):
        transform(data)


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_animation(fmt):
    with Image.new("RGB", (16, 10), "red") as second:
        data = fixture(fmt=fmt, save_all=True, append_images=[second], duration=100)
    with pytest.raises(InvalidImage, match="Animated"):
        transform(data)


def test_byte_limit():
    data = fixture().ljust(10_000_000, b" ")
    assert transform(data)
    with pytest.raises(InvalidImage, match="10 MB"):
        transform(data + b"x")


def test_pixel_limit():
    assert transform(fixture((5000, 5000)))
    with pytest.raises(InvalidImage, match="megapixels"):
        transform(fixture((5000, 5001)))


def test_maximum_transparent_resize():
    with Image.new("RGBA", (5000, 5000), (10, 20, 30, 77)) as image, BytesIO() as buf:
        image.save(buf, "PNG")
        data = buf.getvalue()
    outputs = transform(data, (4096, 4096))
    for name, side in [("thumbnail", 300), ("custom", 4096)]:
        with Image.open(BytesIO(outputs[name])) as out:
            assert out.size == (side, side)
            assert out.getpixel((0, 0))[3] == 77
