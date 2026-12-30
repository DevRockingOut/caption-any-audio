"""Colors, icons and the style sheet that every window shares."""

from functools import cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

BACKGROUND = "#1b1c1f"
PANEL = "#292b30"
PANEL_HOVER = "#34363c"
EDGE = "#3f4147"
GROOVE = "#5b5e66"
MUTED = "#a9abb2"
SOFT = "#d4d5d9"
WHITE = "#f5f5f2"
INK = "#17181a"  # on yellow and white
YELLOW = "#ffd83d"
WARNING = "#ffb86b"

STYLE = f"""
QWidget {{ color: {WHITE}; font-family: "Segoe UI"; font-size: 14px; }}
#page {{ background: {BACKGROUND}; }}
#title {{ font-size: 12px; font-weight: 600; }}
#miniTitle {{ font-size: 12px; color: {SOFT}; }}
#label {{ font-weight: 600; }}
#muted {{ font-size: 12px; color: {MUTED}; }}
#bubble {{ background: {WHITE}; color: {INK}; border-radius: 6px; padding: 10px 13px; }}
#warning {{ font-size: 13px; color: {WARNING}; }}

QPushButton {{ background: {PANEL}; border: 2px solid transparent; border-radius: 6px;
    padding: 6px 14px; }}
QPushButton:hover {{ background: {PANEL_HOVER}; }}
QPushButton:focus {{ border-color: {WHITE}; }}
#icon {{ background: transparent; padding: 0; }}
#icon:hover {{ background: {PANEL_HOVER}; }}
#start, #stop {{ color: {INK}; border-radius: 9px; font-size: 16px; font-weight: 700; padding: 0; }}
#start {{ background: {YELLOW}; }}
#start:hover {{ background: #ffe169; }}
#stop {{ background: {WHITE}; }}
#stop:hover {{ background: #ffffff; }}
#start:focus, #stop:focus {{ border-color: #7aa7ff; }}
#start:disabled {{ background: {PANEL}; color: {MUTED}; }}
#place:checked {{ background: {WHITE}; }}
#purpose {{ padding: 0; }}
#purpose:checked {{ background: {WHITE}; color: {INK}; font-weight: 600; }}
#purpose:checked:focus {{ border-color: #7aa7ff; }}
#row {{ background: transparent; text-align: left; font-weight: 600; padding: 0;
    margin-left: -2px; }}

QTextEdit {{ background: transparent; border: none; font-size: 17px;
    selection-background-color: {GROOVE}; }}
QLineEdit {{ background: {PANEL}; border: 2px solid transparent; border-radius: 6px;
    padding: 5px 10px; selection-background-color: {GROOVE}; }}
QLineEdit:focus {{ border-color: {WHITE}; }}

QSlider {{ min-height: 24px; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {GROOVE}; }}
QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {WHITE}; }}
QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -7px 0; border-radius: 9px;
    background: {WHITE}; }}
QSlider::handle:horizontal:focus {{ background: {YELLOW}; }}

QComboBox QAbstractItemView, QMenu {{ background: {PANEL}; border: 1px solid {EDGE}; outline: 0;
    selection-background-color: {EDGE}; selection-color: {WHITE}; }}
QToolTip {{ background: {PANEL}; color: {WHITE}; border: 1px solid {EDGE}; padding: 4px; }}

QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {EDGE}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""

SCREEN = '<rect x="2" y="4" width="20" height="16" rx="2.5"/>'
# Drawn on a 24 x 24 grid with a line 1.6 wide. "@" stands for the color.
ICONS = {
    "cc": '<rect x="1.5" y="4.5" width="21" height="15" rx="2.5"/>'
          '<path d="M10.5 10.4a2.2 2.2 0 1 0 0 3.2M17.5 10.4a2.2 2.2 0 1 0 0 3.2"/>',
    "page": '<path d="M6 2.8h8.2L19 7.6v13.6H6zM14 3v5h5M9 12.5h7M9 16.5h7"/>',
    "gear": '<circle cx="12" cy="12" r="3.2"/><path d="M10.3 2.5h3.4l.5 2.7 1.7.7 2.3-1.6 2.4 2.4'
            '-1.6 2.3.7 1.7 2.7.5v3.4l-2.7.5-.7 1.7 1.6 2.3-2.4 2.4-2.3-1.6-1.7.7-.5 2.7h-3.4'
            'l-.5-2.7-1.7-.7-2.3 1.6-2.4-2.4 1.6-2.3-.7-1.7-2.7-.5v-3.4l2.7-.5.7-1.7-1.6-2.3'
            ' 2.4-2.4 2.3 1.6 1.7-.7z" transform="translate(1.2 .9) scale(.9)"/>',
    "minimize": '<path d="M5 12h14"/>',
    "close": '<path d="M5.5 5.5l13 13M18.5 5.5l-13 13"/>',
    "enlarge": '<rect x="5.5" y="5.5" width="13" height="13"/>',
    "back": '<path d="M15 4.5L7.5 12l7.5 7.5"/>',
    "forward": '<path d="M9 4.5l7.5 7.5L9 19.5"/>',
    "down": '<path d="M5 9l7 7 7-7"/>',
    "pause": '<path d="M8.5 5v14M15.5 5v14" stroke-width="3.4"/>',
    "play": '<path d="M7 4.5v15L19.5 12z" fill="@"/>',
    "stop": '<rect x="4.5" y="4.5" width="15" height="15" rx="1.5" fill="@"/>',
    "info": '<path d="M12 10.8v6.4" stroke-width="2.2"/><circle cx="12" cy="7" r=".7" fill="@"/>',
    "grip": "".join(f'<circle cx="{x}" cy="{y}" r="1.2" fill="@"/>'
                    for x in (8, 16) for y in (5, 12, 19)),
    "top": SCREEN + '<path d="M6 8.2h12" stroke-width="2.2"/>',
    "bottom": SCREEN + '<path d="M6 15.8h12" stroke-width="2.2"/>',
    "left": SCREEN + '<path d="M5.8 12h5.4" stroke-width="2.2"/>',
    "right": SCREEN + '<path d="M12.8 12h5.4" stroke-width="2.2"/>',
    "spinner": f'<circle cx="12" cy="12" r="8.5" stroke="{GROOVE}" stroke-width="2.4"/>'
               '<path d="M12 3.5a8.5 8.5 0 0 1 8.5 8.5" stroke-width="2.4"/>',
}


@cache
def _drawing(name, color):
    return QSvgRenderer(QByteArray((
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="@" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        + ICONS[name] + "</svg>").replace("@", color).encode()))


def draw_icon(painter, name, color, area):
    _drawing(name, color).render(painter, QRectF(area))


@cache
def icon(name, color=SOFT, size=18, turned=0):
    """An icon that stays sharp at every Windows display scale. `turned` is in degrees."""
    result = QIcon()
    for scale in (1, 1.25, 1.5, 1.75, 2, 2.5, 3):
        side = round(size * scale)
        picture = QPixmap(side, side)
        picture.fill(Qt.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(side / 2, side / 2)
        painter.rotate(turned)
        draw_icon(painter, name, color, QRectF(-side / 2, -side / 2, side, side))
        painter.end()
        # A disabled button would otherwise get a faded copy.
        for mode in (QIcon.Normal, QIcon.Disabled):
            result.addPixmap(picture, mode)
    return result
