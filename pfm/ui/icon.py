from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap


def draw_icon(size: int) -> QPixmap:
    """Tres columnas que crecen, sobre el color del programa."""
    image = QPixmap(size, size)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 64, size / 64)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#17324d"))
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 13, 13)
    for x, height, color in ((13, 16, "#cfeae5"), (27, 26, "#6fc3b6"), (41, 38, "#f47230")):
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(x, 52 - height, 10, height), 2.5, 2.5)
    p.end()
    return image


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(draw_icon(size))
    return icon
