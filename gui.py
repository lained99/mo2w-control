#!/usr/bin/env python3
"""MO2W-control: Qt front end for the Model O 2 Wireless. Needs led.py, MouseIcon.png and mouse.png next to it.

  python3 gui.py            window; closing it quits the app
  python3 gui.py --hidden   start in the tray; closing the window hides it again
"""
import json, os, signal, sys
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QApplication, QButtonGroup, QColorDialog, QComboBox, QLabel,
                               QMainWindow, QMenu, QPushButton, QSlider, QSpinBox,
                               QSystemTrayIcon, QWidget)

import led

HERE = Path(__file__).resolve().parent
_CFG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
CONFIG = _CFG / "mo2w-control" / "config.json"
_OLD = _CFG / "glorious-o2w" / "config.json"        # earlier name: move the saved settings over
if _OLD.exists() and not CONFIG.exists():
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    _OLD.replace(CONFIG)

# ---- design tokens (sampled from the mockups) ----
WIN_W, WIN_H = 900, 450                  # fixed window size in pixels
TITLE = "Mouse Controls"
BG, PANEL, TAB_OFF, GREY = "#161925", "#2d3140", "#232736", "#7e7f83"
FONTS = ["Noto Sans", "Open Sans", "DejaVu Sans", "Sans Serif"]
PX, PY, PW, PH = 25, 117, 626, 302       # panel rectangle
MOUSE_POS = (691, 226)                   # top-left of the mouse picture

NAMES = {"off": "Off", "steady": "Steady", "breathing": "Breathing", "seamless": "Seamless",
         "breathing-multi": "Breathing Multi", "rainbow": "Rainbow", "tail": "Tail",
         "rave": "Rave", "wave": "Wave"}

QSS = f"""
#root {{ background: {BG}; }}
#panel {{ background: {PANEL}; border-radius: 8px; border-top-left-radius: 0px; }}
QPushButton#tab {{ background: {TAB_OFF}; color: {GREY}; border: none;
                   border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QPushButton#tab:checked {{ background: {PANEL}; }}
QPushButton#apply {{ background: {GREY}; color: #ffffff; border: none; }}
QPushButton#apply:hover {{ background: #909196; }}
QPushButton#apply:pressed {{ background: #6c6d71; }}
QComboBox {{ background: {GREY}; color: #ffffff; border: none; padding-left: 10px; }}
QComboBox::drop-down {{ border: none; width: 0px; }}
QComboBox QAbstractItemView {{ background: #3a3e50; color: #ffffff; border: none; outline: 0;
                               selection-background-color: {GREY}; }}
QSpinBox {{ background: transparent; color: #ffffff; border: 1px solid {GREY};
            selection-background-color: {GREY}; }}
QSlider::groove:horizontal {{ height: 2px; background: {GREY}; }}
QSlider::handle:horizontal {{ background: {GREY}; width: 12px; height: 12px;
                              margin: -5px 0; border-radius: 6px; }}
QSlider::groove:horizontal:disabled {{ background: #45474f; }}
QSlider::handle:horizontal:disabled {{ background: #45474f; }}
"""

def font(pt, bold=True):
    f = QFont(); f.setFamilies(FONTS); f.setPointSize(pt); f.setBold(bold)
    return f

def label(parent, text, x, y, w, h, pt, color="#ffffff", align=Qt.AlignLeft | Qt.AlignVCenter):
    l = QLabel(text, parent)
    l.setFont(font(pt)); l.setAlignment(align)
    l.setStyleSheet(f"color: {color}; background: transparent;")
    l.setGeometry(x, y, w, h)
    return l

def at(w, x, y, ww, hh):
    """Place a widget using window coordinates inside the panel."""
    w.setGeometry(x - PX, y - PY, ww, hh)
    return w

def category(parent, text, x, y, w, h, align=Qt.AlignLeft | Qt.AlignVCenter):
    label(parent, text, x - PX, y - PY, w, h, 15, align=align)

def value_label(parent, text, x, y, w, h):
    return label(parent, text, x - PX, y - PY, w, h, 11, GREY)

def slider(parent, lo, hi, val, x, y, w, h=20):
    s = QSlider(Qt.Horizontal, parent); s.setRange(lo, hi); s.setValue(val)
    return at(s, x, y, w, h)

class Combo(QComboBox):
    """Dropdown with a drawn chevron."""
    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#ffffff"), 2); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx, cy = self.width() - 16, self.height() / 2
        p.drawPolyline(QPolygonF([QPointF(cx - 5, cy - 3), QPointF(cx, cy + 3), QPointF(cx + 5, cy - 3)]))

class StageRadio(QWidget):
    """'Stage N' text with a circle that gets a dot when selected."""
    clicked = Signal()
    def __init__(self, text, parent):
        super().__init__(parent)
        self.text, self.checked = text, False
        self.setCursor(Qt.PointingHandCursor)
    def setChecked(self, v):
        self.checked = v; self.update()
    def mousePressEvent(self, e):
        self.clicked.emit()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        d = 16
        p.setFont(font(11)); p.setPen(QColor(GREY))
        p.drawText(0, 0, self.width() - d - 8, self.height(), Qt.AlignLeft | Qt.AlignVCenter, self.text)
        c = QPointF(self.width() - d / 2 - 2, self.height() / 2)
        p.setPen(QPen(QColor(GREY), 2)); p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, d / 2 - 1, d / 2 - 1)
        if self.checked:
            p.setPen(Qt.NoPen); p.setBrush(QColor(GREY))
            p.drawEllipse(c, 4, 4)

class Window(QMainWindow):
    def __init__(self, icon, tray_mode):
        super().__init__()
        self.tray_mode = tray_mode
        self.setWindowTitle(TITLE); self.setWindowIcon(icon)
        self.setFixedSize(WIN_W, WIN_H)

        self.st = led.Settings()
        self.light = {"effect": "steady", "color": "#ffffff", "speed": 50, "brightness": 50}
        self.load()
        self.active = self.st.active
        self.color = QColor(self.light["color"])

        root = QWidget(); root.setObjectName("root"); root.setAttribute(Qt.WA_StyledBackground, True)
        root.setStyleSheet(QSS)
        self.setCentralWidget(root)

        # mouse picture (bottom right, clipped by the window like in the mockup)
        pix = QPixmap(str(HERE / "mouse.png")); pix.setDevicePixelRatio(2.0)
        pic = QLabel(root); pic.setPixmap(pix); pic.setStyleSheet("background: transparent;")
        pic.setGeometry(MOUSE_POS[0], MOUSE_POS[1], pix.width() // 2, pix.height() // 2)

        label(root, TITLE, 19, 8, 720, 54, 27)

        panel = QWidget(root); panel.setObjectName("panel"); panel.setAttribute(Qt.WA_StyledBackground, True)
        panel.setGeometry(PX, PY, PW, PH)

        self.page_mouse, self.page_light = QWidget(panel), QWidget(panel)
        for pg in (self.page_mouse, self.page_light):
            pg.setGeometry(0, 0, PW, PH)
        self.build_mouse(self.page_mouse)
        self.build_light(self.page_light)

        self.status = label(panel, "", 13, PH - 32, PW - 26, 20, 10, GREY)

        # tabs
        self.tabs = QButtonGroup(self)
        for i, (name, x, w) in enumerate((("Settings", 22, 132), ("Lighting", 161, 144))):
            b = QPushButton(name, root); b.setObjectName("tab"); b.setCheckable(True)
            b.setFont(font(15)); b.setCursor(Qt.PointingHandCursor)
            b.setGeometry(x, PY - 41, w, 41)
            self.tabs.addButton(b, i)
        self.tabs.idClicked.connect(self.show_tab)
        self.tabs.button(0).setChecked(True)
        self.show_tab(0)

        apply_btn = QPushButton("Apply", root); apply_btn.setObjectName("apply")
        apply_btn.setFont(font(15)); apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.setGeometry(721, 69, 132, 50)
        apply_btn.clicked.connect(self.apply_current)

    # ---- pages ----
    def build_mouse(self, pg):
        category(pg, "DPI", 38, 114, 100, 28)
        self.dpi_boxes, self.stages = [], []
        for i in range(4):
            x = 39 + i * 116
            sb = QSpinBox(pg); sb.setRange(100, 26000); sb.setSingleStep(50)
            sb.setButtonSymbols(QSpinBox.NoButtons); sb.setAlignment(Qt.AlignCenter)
            sb.setKeyboardTracking(False); sb.setFont(font(11))
            sb.setValue(self.st.dpis[i])
            sb.editingFinished.connect(lambda sb=sb: self.snap(sb))
            at(sb, x + 8, 147, 78, 24)
            self.dpi_boxes.append(sb)
            r = StageRadio(f"Stage {i + 1}", pg); at(r, x, 175, 100, 22)
            r.clicked.connect(lambda i=i: self.select_stage(i))
            self.stages.append(r)
        self.select_stage(self.active)

        category(pg, "Debounce", 38, 207, 200, 26)
        self.deb = slider(pg, 0, 8, self.st.debounce // 2, 40, 236, 200)
        self.deb_val = value_label(pg, "", 250, 236, 70, 20)
        self.deb.valueChanged.connect(lambda v: self.deb_val.setText(f"{v * 2} ms"))
        self.deb_val.setText(f"{self.st.debounce} ms")

        category(pg, "Polling rate", 38, 262, 200, 26)
        self.poll = Combo(pg); self.poll.setFont(font(11))
        for hz in led.POLL: self.poll.addItem(f"{hz} Hz", hz)
        self.poll.setCurrentIndex(self.poll.findData(self.st.polling))
        at(self.poll, 40, 290, 145, 25)

        category(pg, "Lift-off Distance", 38, 321, 220, 26)
        self.lod = Combo(pg); self.lod.setFont(font(11))
        self.lod.addItem("1 mm", 1); self.lod.addItem("2 mm", 2)
        self.lod.setCurrentIndex(self.lod.findData(self.st.lod))
        at(self.lod, 40, 349, 145, 25)

        category(pg, "Standby", 390, 296, 126, 30, Qt.AlignCenter)
        self.sby = slider(pg, 0, 15, self.st.standby, 322, 335, 223)
        self.sby_val = value_label(pg, "", 553, 335, 90, 20)
        self.sby.valueChanged.connect(self.show_standby)
        self.show_standby(self.st.standby)

    def build_light(self, pg):
        category(pg, "Effect", 40, 136, 100, 28)
        self.effect = Combo(pg); self.effect.setFont(font(11))
        for e in led.EFFECTS: self.effect.addItem(NAMES[e], e)
        self.effect.setCurrentIndex(max(0, self.effect.findData(self.light["effect"])))
        at(self.effect, 142, 134, 180, 31)

        category(pg, "Color", 40, 198, 100, 28)
        self.color_btn = QPushButton(pg); self.color_btn.setFont(font(11))
        self.color_btn.setCursor(Qt.PointingHandCursor)
        self.color_btn.clicked.connect(self.pick_color)
        at(self.color_btn, 142, 198, 180, 32)

        category(pg, "Brightness", 40, 254, 160, 28)
        self.bri = slider(pg, 0, 20, self.light["brightness"] // 5, 220, 258, 190)
        self.bri_val = value_label(pg, "", 425, 257, 50, 22)
        self.bri.valueChanged.connect(lambda v: self.bri_val.setText(str(v * 5)))
        self.bri_val.setText(str(self.light["brightness"] // 5 * 5))

        category(pg, "Speed", 40, 301, 160, 28)
        self.spd = slider(pg, 1, 20, max(1, self.light["speed"] // 5), 220, 312, 190)
        self.spd_val = value_label(pg, "", 425, 311, 50, 22)
        self.spd.valueChanged.connect(lambda v: self.spd_val.setText(str(v * 5)))
        self.spd_val.setText(str(max(5, self.light["speed"] // 5 * 5)))

        self.effect.currentIndexChanged.connect(self.refresh_light)
        self.refresh_light()

    # ---- behaviour ----
    def show_tab(self, i):
        self.page_mouse.setVisible(i == 0)
        self.page_light.setVisible(i == 1)

    def apply_current(self):
        (self.apply_mouse if self.page_mouse.isVisible() else self.apply_light)()

    def snap(self, sb):
        sb.interpretText()
        sb.setValue(min(26000, max(100, round(sb.value() / 50) * 50)))

    def select_stage(self, i):
        self.active = i
        for n, r in enumerate(self.stages): r.setChecked(n == i)

    def show_standby(self, v):
        self.sby_val.setText("Never" if v == 0 else f"{v} min")

    def refresh_light(self):
        e = self.effect.currentData()
        uses_color = e in led.USES_COLOR
        self.color_btn.setEnabled(uses_color)
        self.spd.setEnabled(e not in ("off", "steady"))
        self.bri.setEnabled(e != "off")
        bg, fg = (self.color.name(), "#000000") if uses_color else ("#3a3d4b", "#6a6b70")
        self.color_btn.setText(self.color.name())
        self.color_btn.setStyleSheet(f"background: {bg}; color: {fg}; border: none;")

    def pick_color(self):
        c = QColorDialog.getColor(self.color, self, "Lighting color")
        if c.isValid():
            self.color = c; self.refresh_light()

    def collect_settings(self):
        self.st = led.Settings(
            dpis=[min(26000, max(100, round(b.value() / 50) * 50)) for b in self.dpi_boxes],
            active=self.active, polling=self.poll.currentData(), lod=self.lod.currentData(),
            debounce=self.deb.value() * 2, standby=self.sby.value())

    def apply_mouse(self):
        self.collect_settings()
        self.run(led.profile(self.st), "Mouse settings")

    def set_active(self, i):               # used by the tray menu
        self.select_stage(i)
        self.apply_mouse()

    def apply_light(self):
        self.light = {"effect": self.effect.currentData(), "color": self.color.name(),
                      "speed": self.spd.value() * 5, "brightness": self.bri.value() * 5}
        c = self.color
        self.run(led.lighting(self.light["effect"], c.red(), c.green(), c.blue(),
                              self.light["speed"], self.light["brightness"]), "Lighting")

    # ---- persistence / sending ----
    def load(self):
        try:
            d = json.loads(CONFIG.read_text())
            self.st = led.Settings(**d["settings"])
            self.light.update(d["lighting"])
            if self.light.get("effect") == "glorious":      # effect was renamed
                self.light["effect"] = "rainbow"
        except Exception:
            pass

    def save(self):
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps({"settings": asdict(self.st), "lighting": self.light}, indent=2))

    def run(self, packets, what):
        try:
            led.send(packets); self.save()
            self.status.setText(f"{what} applied")
            return True
        except (RuntimeError, OSError, AssertionError) as e:
            self.status.setText(f"{what} failed: {e}")
            return False

    def closeEvent(self, ev):
        if self.tray_mode:                 # started with --hidden: keep living in the tray
            ev.ignore(); self.hide()
        else:                              # normal start: closing the window ends the process
            ev.accept(); QApplication.quit()

def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)     # Ctrl+C in the terminal works too
    app = QApplication(sys.argv)
    tray_mode = "--hidden" in sys.argv
    app.setQuitOnLastWindowClosed(not tray_mode)
    icon = QIcon(str(HERE / "MouseIcon.png"))
    win = Window(icon, tray_mode)

    tray = QSystemTrayIcon(icon, app)
    menu = QMenu()
    show = QAction("Open settings", menu); show.triggered.connect(lambda: (win.show(), win.raise_()))
    menu.addAction(show); menu.addSeparator()
    for i in range(4):
        a = QAction(f"DPI stage {i + 1}", menu)
        a.triggered.connect(lambda _=False, i=i: win.set_active(i))
        menu.addAction(a)
    menu.addSeparator()
    quit_ = QAction("Quit", menu); quit_.triggered.connect(app.quit); menu.addAction(quit_)
    tray.setContextMenu(menu); tray.setToolTip("Model O 2 Wireless")
    tray.activated.connect(lambda r: win.show() if r == QSystemTrayIcon.Trigger else None)
    tray.show()
    app.aboutToQuit.connect(tray.hide)

    if CONFIG.exists():                              # re-send the saved profile on start
        if win.run(led.profile(win.st), "Mouse settings"):
            c = QColor(win.light["color"])
            win.run(led.lighting(win.light["effect"], c.red(), c.green(), c.blue(),
                                 win.light["speed"], win.light["brightness"]), "Lighting")
    if not tray_mode:
        win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
