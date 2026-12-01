"""
The app's bigger custom widgets: the sidebar, page headers, KPI cards, the stock
history chart, and the bar list used for "on loan by place".
"""

import os, sys
from datetime import timedelta

from PyQt5.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget)
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from app_info import APP_TITLE, APP_VERSION
from ui.common import Card, _initials, _small_label, pill
from ui.theme import ACCENT, AMBER, BORDER, DIVIDER, INK, MUTED, SIDEBAR_MUTED, SUBTLE


def _asset(name):
    """A file from assets/ — bundled next to the app by build_mac.sh, or the repo when run from source."""
    roots = [getattr(sys, "_MEIPASS", ""),
             os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")]
    for root in roots:
        path = os.path.join(root, "assets", name)
        if root and os.path.exists(path):
            return path
    return ""


# ── sidebar ───────────────────────────────────────────────────────────────────

NAV = [("overview", "▦", "Overview"), ("stock", "▤", "Stock"), ("loans", "⇄", "Loans"),
       ("orders", "▣", "Orders"), ("activity", "≡", "Activity")]


class Sidebar(QFrame):
    navigate = pyqtSignal(str)
    check_updates = pyqtSignal()
    install_update = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(236)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 18, 14, 16)
        root.setSpacing(4)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        icon = _asset("icon.png")
        if icon:
            pm = QPixmap(icon).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(2.0)                     # 32 pt, sharp on Retina
            logo.setPixmap(pm)
        brand.addWidget(logo)
        name = QLabel(APP_TITLE)
        name.setStyleSheet("color:#FFFFFF; font-size:17px; font-weight:700;")
        brand.addWidget(name, 1)
        root.addLayout(brand)
        root.addSpacing(14)

        ws = QFrame()
        ws.setObjectName("sideCard")
        ws_lay = QHBoxLayout(ws)
        ws_lay.setContentsMargins(10, 9, 10, 9)
        self.ws_badge = QLabel("Q")
        self.ws_badge.setFixedSize(30, 30)
        self.ws_badge.setAlignment(Qt.AlignCenter)
        self.ws_badge.setStyleSheet("background:#F3E3C3; color:#7A4E12; border-radius:7px; "
                                    "font-weight:700; font-size:13px;")
        ws_lay.addWidget(self.ws_badge)
        ws_text = QVBoxLayout()
        ws_text.setSpacing(0)
        self.ws_name = QLabel("Inventory")
        self.ws_name.setStyleSheet("color:#FFFFFF; font-weight:600; font-size:13px;")
        self.ws_sub = QLabel("")
        self.ws_sub.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px;")
        ws_text.addWidget(self.ws_name)
        ws_text.addWidget(self.ws_sub)
        ws_lay.addLayout(ws_text, 1)
        root.addWidget(ws)
        root.addSpacing(16)

        self.buttons, self.badges = {}, {}
        for key, glyph, label in NAV:
            root.addWidget(self._nav_button(key, glyph, label))
        root.addSpacing(18)
        section = QLabel("WORKSPACE")
        section.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px; font-weight:600; "
                              "letter-spacing:1px; padding-left:12px;")
        root.addWidget(section)
        root.addSpacing(4)
        root.addWidget(self._nav_button("settings", "⚙", "Settings"))
        root.addStretch(1)

        status = QFrame()
        status.setObjectName("sideCard")
        st = QVBoxLayout(status)
        st.setContentsMargins(12, 10, 12, 12)
        st.setSpacing(3)
        self.conn_title = QLabel("● Connecting…")
        self.conn_title.setStyleSheet("color:#FFFFFF; font-weight:600; font-size:12px;")
        self.conn_sub = QLabel("")
        self.conn_sub.setWordWrap(True)
        self.conn_sub.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px;")
        st.addWidget(self.conn_title)
        st.addWidget(self.conn_sub)
        self.update_btn = QPushButton()
        self.update_btn.setObjectName("update")
        self.update_btn.hide()
        self.update_btn.clicked.connect(self.install_update.emit)
        st.addSpacing(4)
        st.addWidget(self.update_btn)
        root.addWidget(status)
        root.addSpacing(10)

        me = QHBoxLayout()
        me.setSpacing(10)
        self.avatar = QLabel("?")
        self.avatar.setFixedSize(34, 34)
        self.avatar.setAlignment(Qt.AlignCenter)
        self.avatar.setStyleSheet("background:#3B6656; color:#FFFFFF; border-radius:17px; font-weight:700;")
        me.addWidget(self.avatar)
        who = QVBoxLayout()
        who.setSpacing(0)
        self.user_name = QLabel("")
        self.user_name.setStyleSheet("color:#FFFFFF; font-weight:600;")
        version = QPushButton(f"v{APP_VERSION} · check for updates")
        version.setCursor(Qt.PointingHandCursor)
        version.setStyleSheet(f"QPushButton {{ color:{SIDEBAR_MUTED}; font-size:11px; background:transparent; "
                              "border:none; padding:0; text-align:left; }"
                              "QPushButton:hover { color:#FFFFFF; }")
        version.clicked.connect(self.check_updates.emit)
        who.addWidget(self.user_name)
        who.addWidget(version)
        me.addLayout(who, 1)
        root.addLayout(me)

    def _nav_button(self, key, glyph, label):
        btn = QPushButton(f"{glyph}    {label}")
        btn.setObjectName("nav")
        btn.setCheckable(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda: self.navigate.emit(key))
        lay = QHBoxLayout(btn)
        lay.setContentsMargins(0, 0, 10, 0)
        lay.addStretch(1)
        badge = QLabel()
        badge.setStyleSheet("background:#E6A93B; color:#1E3A2F; border-radius:9px; padding:1px 7px; "
                            "font-size:11px; font-weight:700;")
        badge.hide()
        lay.addWidget(badge)
        self.buttons[key], self.badges[key] = btn, badge
        return btn

    def select(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)

    def set_badge(self, key, n):
        badge = self.badges[key]
        badge.setText(str(n))
        badge.setVisible(bool(n))

    def set_workspace(self, name, sub):
        self.ws_name.setText(name)
        self.ws_sub.setText(sub)
        self.ws_badge.setText((name[:1] or "Q").upper())

    def set_user(self, name):
        self.user_name.setText(name)
        self.avatar.setText(_initials(name))

    def set_connection(self, title, sub, color):
        self.conn_title.setText(f'<span style="color:{color};">●</span>  {title}')
        self.conn_sub.setText(sub)

    def show_update(self, tag):
        self.update_btn.setText(f"⬆  Update to {tag}")
        self.update_btn.setToolTip("A newer version is available. Click to install it.")
        self.update_btn.show()


# ── page header ───────────────────────────────────────────────────────────────

class PageHeader(QWidget):
    """Big title, a muted sync line under it, and actions on the right."""

    def __init__(self, title, right=()):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = QLabel(title)
        self.title.setStyleSheet(f"font-size:26px; font-weight:700; color:{INK};")
        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color:{SUBTLE}; font-size:12px;")
        text.addWidget(self.title)
        text.addWidget(self.sub)
        lay.addLayout(text, 1)
        for w in right:
            lay.addWidget(w, 0, Qt.AlignVCenter)

    def set_sync(self, html):
        self.sub.setText(html)


# ── KPI card ──────────────────────────────────────────────────────────────────

class KpiCard(Card):
    clicked = pyqtSignal()

    def __init__(self, title, glyph=""):
        super().__init__(margins=(18, 14, 18, 14))
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(118)
        top = QHBoxLayout()
        top.addWidget(_small_label(title, SUBTLE, 12))
        top.addStretch(1)
        top.addWidget(_small_label(glyph, MUTED, 14))
        self.body.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.value = QLabel("0")
        self.value.setStyleSheet(f"font-size:32px; font-weight:700; color:{INK};")
        self.unit = _small_label("", SUBTLE, 14)
        row.addWidget(self.value, 0, Qt.AlignBottom)
        row.addWidget(self.unit, 0, Qt.AlignBottom)
        row.addStretch(1)
        self.body.addLayout(row)
        self.foot = QHBoxLayout()
        self.foot.setSpacing(8)
        self.pill_box = QHBoxLayout()
        self.foot.addLayout(self.pill_box)
        self.note = _small_label("", MUTED, 12)
        self.foot.addWidget(self.note)
        self.foot.addStretch(1)
        self.body.addLayout(self.foot)

    def set(self, value, unit="", pill_text="", pill_kind="neutral", note=""):
        self.value.setText(f"{value:,}" if isinstance(value, int) else str(value))
        self.unit.setText(unit)
        while self.pill_box.count():
            w = self.pill_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        if pill_text:
            self.pill_box.addWidget(pill(pill_text, pill_kind))
        self.note.setText(note)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


# ── stock history chart ───────────────────────────────────────────────────────

def _nice_max(v):
    """A round axis top that splits into 4 whole-number steps."""
    for step in (1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000):
        if v <= step * 4:
            return step * 4
    return v * 1.2


class StockChart(QWidget):
    """In stock over time (a step line, from the change log) against the low-stock alert level."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(250)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.points, self.alert, self.empty = [], None, "No history yet."

    def set_series(self, points, alert=None, empty="No history yet."):
        """points: [(datetime, qty)] oldest first; the last one is "now"."""
        self.points, self.alert, self.empty = points, alert, empty
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left, right, top, bottom = 44, 16, 14, 30
        plot = QRectF(left, top, self.width() - left - right, self.height() - top - bottom)
        small = QFont(self.font())
        small.setPointSizeF(max(8.5, small.pointSizeF() - 2))
        p.setFont(small)

        if len(self.points) < 2:
            p.setPen(QColor(MUTED))
            p.drawText(plot, Qt.AlignCenter, self.empty)
            p.end()
            return

        t0, t1 = self.points[0][0], self.points[-1][0]
        if (t1 - t0).total_seconds() < 3600:
            t0 = t1 - timedelta(days=1)
        span = (t1 - t0).total_seconds()
        ymax = _nice_max(max(max(q for _, q in self.points), self.alert or 0) * 1.15)

        def x(t):
            return plot.left() + plot.width() * (t - t0).total_seconds() / span

        def y(v):
            return plot.bottom() - plot.height() * v / ymax

        # grid + y labels
        for i in range(5):
            v = ymax * i / 4
            yy = y(v)
            p.setPen(QPen(QColor(DIVIDER), 1))
            p.drawLine(QPointF(plot.left(), yy), QPointF(plot.right(), yy))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(0, yy - 8, left - 8, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v:,.0f}")

        # x labels: 5 evenly spaced dates
        for i in range(5):
            t = t0 + timedelta(seconds=span * i / 4)
            xx = x(t)
            label = "Today" if i == 4 else t.strftime("%b %d")
            p.drawText(QRectF(xx - 40, plot.bottom() + 8, 80, 16), Qt.AlignHCenter | Qt.AlignTop, label)

        # step line + soft fill
        path = QPainterPath(QPointF(x(self.points[0][0]), y(self.points[0][1])))
        for (_, q0), (t, q) in zip(self.points, self.points[1:]):
            path.lineTo(QPointF(x(t), y(q0)))
            path.lineTo(QPointF(x(t), y(q)))
        area = QPainterPath(path)
        area.lineTo(QPointF(x(self.points[-1][0]), plot.bottom()))
        area.lineTo(QPointF(x(self.points[0][0]), plot.bottom()))
        area.closeSubpath()
        grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
        c = QColor(ACCENT)
        c.setAlpha(55)
        grad.setColorAt(0, c)
        c.setAlpha(5)
        grad.setColorAt(1, c)
        p.fillPath(area, QBrush(grad))
        p.setPen(QPen(QColor(ACCENT), 2.2))
        p.drawPath(path)

        # alert level
        if self.alert:
            yy = y(self.alert)
            pen = QPen(QColor(AMBER), 1.6, Qt.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(plot.left(), yy), QPointF(plot.right(), yy))
            tag = f"Alert level · {self.alert}"
            w = p.fontMetrics().horizontalAdvance(tag) + 14
            box = QRectF(plot.right() - w, yy - 22, w, 18)
            p.setPen(QPen(QColor("#E8C98C"), 1))
            p.setBrush(QColor("#FBF3E2"))
            p.drawRoundedRect(box, 6, 6)
            p.setPen(QColor(AMBER))
            p.drawText(box, Qt.AlignCenter, tag)

        # "now" marker
        nx, ny = x(self.points[-1][0]), y(self.points[-1][1])
        p.setPen(QPen(QColor(ACCENT), 2))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(nx, ny), 5, 5)
        p.end()


# ── bar list ──────────────────────────────────────────────────────────────────

class BarList(QWidget):
    """Rows of "name ··· count" with a thin bar under each, scaled to the biggest."""

    def __init__(self, empty="Nothing here yet."):
        super().__init__()
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(12)
        self.empty = empty

    def set_rows(self, rows, limit=6):
        while self.lay.count():
            item = self.lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        if not rows:
            self.lay.addWidget(_small_label(self.empty, MUTED, 12))
            self.lay.addStretch(1)
            return
        top = max(n for _, n in rows) or 1
        for name, n in rows[:limit]:
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(5)
            line = QHBoxLayout()
            label = QLabel(name)
            label.setStyleSheet(f"color:{SUBTLE}; font-size:12px;")
            label.setToolTip(name)
            count = QLabel(str(n))
            count.setStyleSheet(f"color:{INK}; font-size:15px; font-weight:700;")
            line.addWidget(label, 1)
            line.addWidget(count)
            v.addLayout(line)
            bar = QProgressBar()
            bar.setRange(0, top)
            bar.setValue(n)
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar.setStyleSheet(f"QProgressBar {{ background:{DIVIDER}; border:none; border-radius:3px; }}"
                              f"QProgressBar::chunk {{ background:{ACCENT}; border-radius:3px; }}")
            v.addWidget(bar)
            self.lay.addWidget(box)
        if len(rows) > limit:
            self.lay.addWidget(_small_label(f"+ {len(rows) - limit} more", MUTED, 11))
        self.lay.addStretch(1)


def divider_line():
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{BORDER}; border:none;")
    return line
