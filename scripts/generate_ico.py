"""
Generate Windows multi-resolution .ico icon from goblin_mascot.svg.
Renders SVG at 512x512 using PySide6 QSvgRenderer, and generates
a standard Windows icon with layers: 16x16, 24x24, 32x32, 48x48, 64x64, 128x128, 256x256.
"""

from io import BytesIO
from pathlib import Path
import sys

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def generate_ico() -> None:
    app = QGuiApplication.instance()
    if app is None:
        app = QGuiApplication(sys.argv[:1])

    root = Path(__file__).resolve().parents[1]
    svg_path = root / "resources" / "icons" / "goblin_mascot.svg"
    if not svg_path.exists():
        svg_path = root / "src" / "readgoblin" / "resources" / "icons" / "goblin_mascot.svg"

    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise RuntimeError(f"Failed to load SVG from {svg_path}")

    # Render at high resolution (512x512) for clean downsampling
    high_res = 512
    qimage = QImage(high_res, high_res, QImage.Format.Format_ARGB32_Premultiplied)
    qimage.fill(Qt.GlobalColor.transparent)

    painter = QPainter(qimage)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, high_res, high_res))
    painter.end()

    # Convert QImage to PNG bytes
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    qimage.save(buf, "PNG")
    png_bytes = bytes(buf.data())

    # Load into Pillow to build standard Windows multi-resolution ICO
    pil_img = Image.open(BytesIO(png_bytes))

    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]

    dest_paths = [
        root / "resources" / "icons" / "readgoblin.ico",
        root / "src" / "readgoblin" / "resources" / "icons" / "readgoblin.ico",
    ]

    for dest in dest_paths:
        dest.parent.mkdir(parents=True, exist_ok=True)
        pil_img.save(dest, format="ICO", sizes=sizes)
        print(f"Generated: {dest} ({dest.stat().st_size} bytes)")


if __name__ == "__main__":
    generate_ico()
