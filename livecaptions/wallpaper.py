"""The desktop background, as Windows is showing it now."""

import ctypes
import os
import winreg
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, QSizeF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QImageReader

GET_WALLPAPER = 0x0073
CENTER, STRETCH, FIT = "0", "2", "6"  # any other style fills the screen
# Windows keeps its own copy, which is there even if the original has been deleted.
COPY = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Themes/TranscodedWallpaper"


def _registry(key, name, default):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Control Panel\{key}") as opened:
            return str(winreg.QueryValueEx(opened, name)[0])
    except OSError:
        return default


def _file_name():
    """The picture's path, or "" if the background is a plain color."""
    name = ctypes.create_unicode_buffer(1024)
    ctypes.windll.user32.SystemParametersInfoW(GET_WALLPAPER, len(name), name, 0)
    return name.value


def _changed_at(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return None


def _color():
    try:
        return QColor(*map(int, _registry("Colors", "Background", "0 0 0").split()))
    except (TypeError, ValueError):
        return QColor(Qt.black)


class Wallpaper(QObject):
    """Call check() now and then. It emits `changed` when there is something new to draw."""

    changed = Signal()

    LARGEST = 1600  # pixels kept of each side, plenty for a preview

    def __init__(self):
        super().__init__()
        self._seen = None
        self._picture, self._size = QImage(), QSizeF()
        self._style, self._tiled, self._background = "", False, QColor(Qt.black)
        self.check()

    def check(self):
        name = _file_name()
        look = (_registry("Desktop", "WallpaperStyle", "10"),
                _registry("Desktop", "TileWallpaper", "0") == "1", _color())
        seen = name, _changed_at(name), _changed_at(COPY), look
        if seen == self._seen:
            return
        picture, size = self._read(name) if name else (QImage(), QSizeF())
        if name and picture.isNull() and not self._picture.isNull():
            return  # perhaps it is still being written, so keep the old one and try again
        self._seen = seen
        self._picture, self._size = picture, size
        self._style, self._tiled, self._background = look
        self.changed.emit()

    def _read(self, name):
        """The picture, made smaller if it is large, and its original size."""
        for path in (name, str(COPY)):
            reader = QImageReader(path)
            reader.setDecideFormatFromContent(True)  # the copy has no suffix
            reader.setAutoTransform(True)
            picture = reader.read()
            if not picture.isNull():
                size = QSizeF(picture.size())
                if max(size.width(), size.height()) > self.LARGEST:
                    picture = picture.scaled(self.LARGEST, self.LARGEST, Qt.KeepAspectRatio,
                                             Qt.SmoothTransformation)
                return picture, size
        return QImage(), QSizeF()

    def draw(self, painter, area, screen):
        """Fill `area` with the middle of the background of `screen`, a QScreen."""
        painter.fillRect(area, self._background)
        if self._picture.isNull():
            return
        real = QSizeF(screen.geometry().size())
        shown = real.scaled(QSizeF(area.size()), Qt.KeepAspectRatioByExpanding)
        if self._tiled or self._style == CENTER:
            size = self._size / screen.devicePixelRatio() * (shown.width() / real.width())
        else:
            size = self._size.scaled(shown, {STRETCH: Qt.IgnoreAspectRatio, FIT: Qt.KeepAspectRatio}
                                     .get(self._style, Qt.KeepAspectRatioByExpanding))
        middle = QRectF(area).center()
        if self._tiled:
            corner = middle - QPointF(shown.width(), shown.height()) / 2
            brush = QBrush(self._picture)
            transform = brush.transform().translate(corner.x(), corner.y())
            transform.scale(size.width() / self._picture.width(),
                            size.height() / self._picture.height())
            brush.setTransform(transform)
            painter.fillRect(area, brush)
        else:
            corner = middle - QPointF(size.width(), size.height()) / 2
            painter.drawImage(QRectF(corner, size), self._picture)
