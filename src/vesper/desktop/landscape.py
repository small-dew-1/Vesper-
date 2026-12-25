"""A small dusk illustration painted in logical pixels at any display scale."""

from random import Random

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget


class Dusk(QWidget):
    def __init__(self):
        super().__init__()
        self.setMaximumHeight(166)
        self.setMinimumHeight(0)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def sizeHint(self):
        return QSize(470, 166)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            scale = min(self.width() / 470, 1)
            p.translate((self.width() - 470 * scale) / 2, 166 * (1 - scale))
            p.scale(scale, scale)
            p.setPen(Qt.NoPen)
            random = Random(31)
            sky = QLinearGradient(0, 0, 0, 159)
            for y, c in [
                (0, "#a99be7"),
                (0.4, "#cfb8f2"),
                (0.69, "#ffd3b6"),
                (0.8, "#f8d6e1"),
                (1, "#a99bdd"),
            ]:
                sky.setColorAt(y, QColor(c))
            # A domed sky with hills extending beyond it.
            horizon = QPainterPath()
            horizon.moveTo(65, 123)
            horizon.cubicTo(100, -37, 355, -40, 397, 123)
            p.fillPath(horizon, sky)
            p.setBrush(QColor("#fff5d9"))
            p.drawEllipse(QPointF(238, 116), 29, 29)
            for _ in range(56):
                x = random.uniform(90, 380)
                y = random.uniform(10, 103)
                if horizon.contains(QPointF(x, y)):
                    r = random.uniform(0.45, 1.55)
                    p.drawEllipse(QPointF(x, y), r, r)
            for x, y, r in [(205, 42, 7), (276, 22, 4), (344, 59, 6), (102, 51, 5), (384, 43, 3)]:
                p.setBrush(QColor("#9785d8" if x in (102, 384) else "#fffdee"))
                p.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(x + a * r, y + b * r)
                            for a, b in [
                                (0, -1),
                                (0.2, -0.2),
                                (0.8, 0),
                                (0.2, 0.2),
                                (0, 1),
                                (-0.2, 0.2),
                                (-0.8, 0),
                                (-0.2, -0.2),
                            ]
                        ]
                    )
                )
            moon = QPainterPath()
            moon.addEllipse(QPointF(261, 55), 18, 18)
            shadow = QPainterPath()
            shadow.addEllipse(QPointF(268, 48), 18, 18)
            p.fillPath(moon.subtracted(shadow), QColor("#fff9de"))
            for x, y, w in [(63, 81, 78), (304, 76, 105), (140, 58, 43), (279, 92, 42)]:
                p.setBrush(QColor(255, 244, 234, 158))
                p.drawEllipse(QPointF(x + w / 2, y), w / 2, 1.5)
                p.drawEllipse(QPointF(x + w * 0.55, y - 2), w * 0.27, 2.5)
            for color, peaks in [
                (
                    "#c2a4db",
                    [
                        (48, 116),
                        (137, 80),
                        (211, 113),
                        (229, 118),
                        (260, 115),
                        (300, 92),
                        (324, 99),
                        (382, 79),
                        (417, 117),
                    ],
                ),
                (
                    "#9887cc",
                    [
                        (29, 120),
                        (86, 91),
                        (126, 104),
                        (163, 96),
                        (225, 121),
                        (290, 115),
                        (357, 87),
                        (389, 105),
                        (437, 122),
                    ],
                ),
                (
                    "#7666b6",
                    [
                        (14, 123),
                        (89, 108),
                        (133, 116),
                        (175, 111),
                        (209, 123),
                        (310, 122),
                        (363, 107),
                        (387, 109),
                        (429, 101),
                        (454, 123),
                    ],
                ),
            ]:
                p.setBrush(QColor(color))
                p.drawPolygon(
                    QPolygonF(
                        [QPointF(10, 123)] + [QPointF(*pt) for pt in peaks] + [QPointF(455, 123)]
                    )
                )
            p.setBrush(sky)
            p.drawRoundedRect(48, 122, 365, 24, 12, 12)
            for _ in range(56):
                p.setBrush(QColor("#fff0d4" if _ % 2 else "#e2d7ff"))
                p.drawRoundedRect(
                    random.uniform(90, 368),
                    random.uniform(124, 148),
                    random.uniform(3, 27),
                    1,
                    1,
                    1,
                )
            for i, w in enumerate([65, 41, 53, 32, 43, 25, 17]):
                p.setBrush(QColor("#fff4db"))
                p.drawRoundedRect(236 - w / 2 + random.uniform(-8, 8), 123 + i * 3, w, 2, 1, 1)
            for flip in [False, True]:
                p.save()
                if flip:
                    p.translate(470, 4)
                    p.scale(-1, 1)
                p.setBrush(QColor("#554692"))
                p.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(x, y)
                            for x, y in [
                                (5, 137),
                                (57, 120),
                                (97, 125),
                                (142, 135),
                                (182, 139),
                                (145, 141),
                                (52, 141),
                            ]
                        ]
                    )
                )
                for x, h in [
                    (33, 32),
                    (48, 50),
                    (61, 39),
                    (79, 60),
                    (95, 40),
                    (108, 29),
                    (124, 24),
                    (134, 16),
                    (148, 12),
                ]:
                    h *= random.uniform(0.65, 1.05)
                    y = 134 - 9 * (1 - abs(x - 68) / 90)
                    p.drawRect(x - 1, y - h * 0.45, 2, h * 0.55)
                    for i in range(3):
                        w = h * (0.12 + 0.04 * i)
                        t = y - h + i * h * 0.21
                        p.drawPolygon(
                            QPolygonF(
                                [
                                    QPointF(x, t),
                                    QPointF(x - w, t + h * 0.47),
                                    QPointF(x + w, t + h * 0.47),
                                ]
                            )
                        )
                p.restore()
            for x, y, w in [(35, 148, 58), (134, 153, 89), (316, 151, 67), (250, 158, 45)]:
                p.setBrush(QColor("#cfc5f6"))
                p.drawRoundedRect(x, y, w, 2, 1, 1)
