"""Build Clipper icons from the scissors artwork."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "assets" / "clipper-scissors.png"
EXT_ICONS = ROOT / "extension" / "icons"
ICO_PATH = ROOT / "clipper.ico"
UI_ICON = ROOT / "ui" / "public" / "clipper-icon.png"
SIZES = (16, 32, 48, 128)
ICO_SIZES = (16, 32, 48, 64, 128, 256)


def content_box(image: Image.Image) -> tuple[int, int, int, int]:
    box = image.getchannel("A").getbbox()
    if box is None:
        raise RuntimeError("The scissors artwork has no visible pixels.")
    return box


def square_master(image: Image.Image) -> Image.Image:
    cropped = image.crop(content_box(image))
    width, height = cropped.size
    pad = max(8, int(max(width, height) * 0.14))
    side = max(width, height) + pad * 2
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(cropped, ((side - width) // 2, (side - height) // 2), cropped)
    return canvas


def boost_alpha(image: Image.Image) -> Image.Image:
    red, green, blue, alpha = image.split()
    peak = max(alpha.getextrema()[1], 1)
    alpha = alpha.point(lambda value: min(255, int(value * 255 / peak)))
    return Image.merge("RGBA", (red, green, blue, alpha))


def recolor(image: Image.Image, color: tuple[int, int, int]) -> Image.Image:
    tinted = Image.new("RGBA", image.size, color + (255,))
    tinted.putalpha(image.getchannel("A"))
    return tinted


def with_outline(image: Image.Image, color: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    alpha = image.getchannel("A")
    grown = alpha.filter(ImageFilter.MaxFilter(9))
    outline = Image.new("RGBA", image.size, color + (255,))
    outline.putalpha(grown)
    canvas = Image.new("RGBA", image.size, (0, 0, 0, 0))
    canvas.alpha_composite(outline)
    canvas.alpha_composite(image)
    return canvas


def resize(image: Image.Image, size: int) -> Image.Image:
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    source = boost_alpha(square_master(Image.open(SOURCE).convert("RGBA")))
    dark = recolor(source, (0, 0, 0))
    light = recolor(source, (255, 255, 255))
    desktop = with_outline(dark)
    EXT_ICONS.mkdir(parents=True, exist_ok=True)
    UI_ICON.parent.mkdir(parents=True, exist_ok=True)
    for size in SIZES:
        resize(dark, size).save(EXT_ICONS / f"{size}.png")
        resize(light, size).save(EXT_ICONS / f"{size}-light.png")
    resize(desktop, 256).save(UI_ICON)
    ico_images = [resize(desktop, size) for size in ICO_SIZES]
    ico_images[-1].save(ICO_PATH, sizes=[(size, size) for size in ICO_SIZES], append_images=ico_images[:-1])
    print(f"Wrote extension icons, {ICO_PATH.name}, and {UI_ICON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
