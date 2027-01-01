from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
BUILD = ROOT / "build"


def main() -> None:
    STATIC.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    size = 1024
    image = Image.new("RGBA", (size, size), (10, 13, 18, 255))
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    font_path = Path(r"C:\Windows\Fonts\arialbd.ttf")
    if not font_path.is_file():
        font_path = Path(r"C:\Windows\Fonts\DejaVuSans-Bold.ttf")
    font = ImageFont.truetype(str(font_path), 760)
    box = draw.textbbox((0, 0), "S", font=font)
    x = (size - (box[2] - box[0])) / 2 - box[0]
    y = (size - (box[3] - box[1])) / 2 - box[1]
    draw.text((x, y), "S", font=font, fill=255)

    gradient = Image.new("RGBA", (size, size))
    pixels = gradient.load()
    stops = [
        (0.0, (94, 234, 212)),
        (0.35, (56, 189, 248)),
        (0.68, (167, 139, 250)),
        (1.0, (244, 114, 182)),
    ]
    for py in range(size):
        for px in range(size):
            position = (px / size * 0.55 + py / size * 0.45)
            for index in range(len(stops) - 1):
                start_pos, start_color = stops[index]
                end_pos, end_color = stops[index + 1]
                if start_pos <= position <= end_pos:
                    ratio = (position - start_pos) / (end_pos - start_pos)
                    color = tuple(
                        round(start_color[channel] * (1 - ratio) + end_color[channel] * ratio)
                        for channel in range(3)
                    )
                    pixels[px, py] = (*color, 255)
                    break
    image.alpha_composite(Image.composite(gradient, Image.new("RGBA", (size, size)), mask))
    image.save(STATIC / "logo.png")
    image.save(BUILD / "icon.png")
    image.save(
        BUILD / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("Generated app/static/logo.png and build/icon.ico")


if __name__ == "__main__":
    main()
