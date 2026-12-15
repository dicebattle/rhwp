"""Build synthetic HWPX inputs with the rhwp CLI and Pillow."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from PIL import Image, ImageDraw


def write_archive(source, destination, replacements):
    with ZipFile(source) as input_zip, ZipFile(destination, "w") as output_zip:
        for name in input_zip.namelist():
            if name.startswith("Preview/"):
                continue
            data = replacements[name] if name in replacements else input_zip.read(name)
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_STORED if name == "mimetype" else ZIP_DEFLATED
            output_zip.writestr(entry, data)


def metadata(blank):
    with ZipFile(blank) as archive:
        manifest = archive.read("Contents/content.hpf").decode()
    replacement = '<opf:metadata><opf:title>Synthetic PDF export fixture</opf:title><opf:language>ko</opf:language></opf:metadata>'
    return re.sub(r"<opf:metadata>.*?</opf:metadata>", replacement, manifest, flags=re.DOTALL)


def text_document(blank, output, pages, lines, kind):
    with ZipFile(blank) as archive:
        section = archive.read("Contents/section0.xml").decode()
    start = section.index("<hp:p ")
    stop = section.index("</hs:sec>")
    first = section[start:stop]
    subsequent = re.sub(r"<hp:run .*?</hp:run>", "", first, count=1, flags=re.DOTALL)
    paragraphs = []
    for index in range(pages * lines):
        page, line = divmod(index, lines)
        paragraph = first if index == 0 else subsequent
        if index and not line:
            paragraph = paragraph.replace('pageBreak="0"', 'pageBreak="1"', 1)
        paragraph = re.sub(r'(<hp:p id=")\d+', lambda match: match[1] + str(10000 + index), paragraph, count=1)
        paragraph = paragraph.replace('vertpos="0"', f'vertpos="{1600 * line}"')
        content = {
            "long": f"합성 문단 Alpha {page + 1:04d}-{line + 1:02d} 출력 비교",
            "font": f"한글 가나다라 漢字 Alpha β 0123456789 {page + 1:03d}-{line + 1:02d}",
            "images": f"합성 그림 페이지 Synthetic image page {page + 1:02d}",
        }[kind]
        paragraphs.append(paragraph.replace("<hp:t/>", f"<hp:t>{content}</hp:t>"))
    write_archive(blank, output, {
        "Contents/section0.xml": (section[:start] + "".join(paragraphs) + section[stop:]).encode(),
        "Contents/content.hpf": metadata(blank).encode(),
    })


def run(exe, *args):
    subprocess.run([exe, *map(str, args)], check=True, stdout=subprocess.DEVNULL)


def image_document(exe, blank, output):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "source.hwpx"
        target = root / "next.hwpx"
        text_document(blank, source, 24, 1, "images")
        jpeg = Image.new("RGB", (640, 400), "#f2bd5a")
        draw = ImageDraw.Draw(jpeg)
        for x in range(0, 640, 8):
            draw.rectangle((x, 30, x + 3, 369), fill=(x % 256, 60, 135))
        jpeg.save(root / "bands.jpg", quality=90)
        png = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        draw = ImageDraw.Draw(png)
        for offset in range(0, 240, 5):
            draw.ellipse((offset, offset, 511 - offset, 511 - offset), fill=(22, 127, 220, offset + 16))
        png.save(root / "rings.png")
        for page in range(24):
            # Leave text-only pages between groups of image pages.
            if page % 6 == 2:
                continue
            for picture, x in (("bands.jpg", 11000), ("rings.png", 30000)):
                run(exe, "edit", "insert-image", source, "--image", root / picture, "--page", page,
                    "--x", x, "--y", 20000, "--width", 15000, "--height", 15000, "-o", target)
                target.replace(source)
        run(exe, "edit", "add-bookmark", source, "--name", "Synthetic start", "-o", target)
        write_archive(target, output, {"Contents/content.hpf": metadata(target).encode()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rhwp", help="Path to the pinned native rhwp executable")
    parser.add_argument("blank", type=Path, help="Repository blank_hwpx.hwpx")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    text_document(args.blank, args.output / "synthetic-long-text.hwpx", 384, 24, "long")
    text_document(args.blank, args.output / "synthetic-font-runs.hwpx", 96, 24, "font")
    image_document(args.rhwp, args.blank, args.output / "synthetic-repeated-images.hwpx")


if __name__ == "__main__":
    main()
