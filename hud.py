"""
HUD hologram JARVIS: lapisan transparan di atas seluruh layar yang muncul saat JARVIS dipanggil.

Jalankan `python hud.py` untuk melihat demo tampilannya tanpa mikrofon / API.
"""

import datetime
import math
import random
import sys
import threading
import time
from collections import deque

import psutil
from PySide6.QtCore import QLineF, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QConicalGradient, QFont, QIcon, QPainter, QPen,
                           QPixmap, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget

WARNA = {
    "standby": (0, 200, 255),
    "listening": (0, 229, 255),
    "thinking": (255, 176, 0),
    "speaking": (110, 240, 255),
}
LABEL = {
    "standby": "SIAGA",
    "listening": "MENDENGARKAN",
    "thinking": "MEMPROSES",
    "speaking": "BERBICARA",
}
HARI = ["SENIN", "SELASA", "RABU", "KAMIS", "JUMAT", "SABTU", "MINGGU"]
BULAN = ["JANUARI", "FEBRUARI", "MARET", "APRIL", "MEI", "JUNI", "JULI", "AGUSTUS",
         "SEPTEMBER", "OKTOBER", "NOVEMBER", "DESEMBER"]
FONT = "Consolas"


# ------------------------------------------------------------------ #
# Jembatan antar-thread: asisten berjalan di thread lain, Qt di thread utama
# ------------------------------------------------------------------ #
class Jembatan(QObject):
    s_tampil = Signal()
    s_status = Signal(str)
    s_pengguna = Signal(str)
    s_jawaban = Signal(str)
    s_protokol = Signal(str)
    s_sembunyi = Signal(int)
    s_keluar = Signal()
    s_notifikasi = Signal(str, str)
    s_konfirmasi = Signal(str, str, object)


class Antarmuka:
    """Dipanggil dari thread asisten. Semua pesan diteruskan ke HUD lewat sinyal Qt (aman)."""

    def __init__(self, j: Jembatan, menu: "QMenu | None" = None):
        self.j = j
        self._menu = menu

    def tambah_menu(self, label: str, fungsi, centang: bool | None = None):
        """Tambah item di menu ikon tray. Panggil dari thread utama sebelum app.exec().
        Bila `centang` diisi, item menjadi kotak centang dan `fungsi(dicentang)` dipanggil."""
        if self._menu is not None:
            aksi = QAction(label, self._menu)
            if centang is None:
                aksi.triggered.connect(lambda _=False: fungsi())
            else:
                aksi.setCheckable(True)
                aksi.setChecked(centang)
                aksi.triggered.connect(fungsi)
            self._menu.insertAction(self._menu.actions()[-1], aksi)  # sebelum "Matikan JARVIS"

    def konfirmasi(self, judul: str, pesan: str, batas_detik: int = 120) -> bool:
        """Tampilkan dialog Ya/Tidak dan tunggu jawabannya (dipanggil dari thread asisten)."""
        kotak = {"hasil": False, "selesai": threading.Event()}
        self.j.s_konfirmasi.emit(judul, pesan, kotak)
        kotak["selesai"].wait(batas_detik)
        return kotak["hasil"]

    def notifikasi(self, judul: str, pesan: str): self.j.s_notifikasi.emit(judul, pesan)

    def tampil(self): self.j.s_tampil.emit()
    def status(self, s: str): self.j.s_status.emit(s)
    def pengguna(self, t: str): self.j.s_pengguna.emit(t)
    def jawaban(self, t: str): self.j.s_jawaban.emit(t)
    def protokol(self, t: str): self.j.s_protokol.emit(t)
    def sembunyi(self, ms: int = 0): self.j.s_sembunyi.emit(ms)
    def keluar(self): self.j.s_keluar.emit()


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


# ------------------------------------------------------------------ #
# Jendela HUD
# ------------------------------------------------------------------ #
class HUD(QWidget):
    def __init__(self, j: Jembatan):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                            | Qt.WindowTransparentForInput)  # klik tembus ke aplikasi di bawahnya
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setGeometry(QApplication.primaryScreen().availableGeometry())  # tanpa menutupi taskbar
        self._kecualikan_dari_screenshot()

        self.t0 = time.monotonic()
        self.t = 0.0
        self.t_muncul = self.t0
        self.opasitas = 0.0
        self.target = 0.0
        self.state = "standby"
        self.warna = QColor(*WARNA["standby"])
        self.level = 0.0
        self.bars = [0.0] * 90
        self.teks_pengguna = ""
        self.teks_jawaban = ""
        self.n_tampil = 0
        self.log = deque(maxlen=6)
        self.stats = {}
        psutil.cpu_percent(None)
        self._update_stats()

        self._tick = QTimer(self, timeout=self._frame)
        self._tick.start(33)  # ~30 fps
        QTimer(self, timeout=self._update_stats).start(1000)
        self._hide = QTimer(self, singleShot=True, timeout=lambda: setattr(self, "target", 0.0))

        j.s_tampil.connect(self.on_tampil)
        j.s_status.connect(self.on_status)
        j.s_pengguna.connect(self.on_pengguna)
        j.s_jawaban.connect(self.on_jawaban)
        j.s_protokol.connect(lambda n: self.log.append(f"{datetime.datetime.now():%H:%M:%S}  {n.upper()}"))
        j.s_sembunyi.connect(lambda ms: self._hide.start(ms))
        j.s_keluar.connect(self.on_keluar)

    def _kecualikan_dari_screenshot(self):
        """Hologram tetap terlihat oleh Anda, tapi tidak ikut tertangkap saat JARVIS melihat layar."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            WDA_EXCLUDEFROMCAPTURE = 0x11  # Windows 10 versi 2004 ke atas
            ctypes.windll.user32.SetWindowDisplayAffinity(int(self.winId()), WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            pass

    # ---------- reaksi terhadap asisten ----------
    def on_tampil(self):
        self._hide.stop()
        if self.opasitas < 0.05:
            self.t_muncul = time.monotonic()  # ulang animasi "membuka"
        self.target = 1.0
        self.show()
        self.raise_()

    def on_status(self, s):
        self.state = s if s in WARNA else "standby"
        if s != "standby":
            self._hide.stop()

    def on_pengguna(self, t):
        self.teks_pengguna = t
        self.teks_jawaban = ""
        self.n_tampil = 0

    def on_jawaban(self, t):
        self.teks_jawaban = t
        self.n_tampil = 0

    def on_keluar(self):
        self.target = 0.0
        QTimer.singleShot(1500, QApplication.quit)

    def _update_stats(self):
        try:
            bat = psutil.sensors_battery()
            self.stats = {
                "CPU": psutil.cpu_percent(None),
                "RAM": psutil.virtual_memory().percent,
                "DISK": psutil.disk_usage("C:\\").percent,
                "BATERAI": bat.percent if bat else None,
            }
        except Exception:
            pass

    # ---------- animasi per frame ----------
    def _frame(self):
        self.t = time.monotonic() - self.t0
        self.opasitas += (self.target - self.opasitas) * 0.12
        if self.target == 0.0 and self.opasitas < 0.02:
            if self.isVisible():
                self.hide()
            self.opasitas = 0.0
            return
        if not self.isVisible():
            return

        # transisi warna halus antar status
        tr, tg, tb = WARNA[self.state]
        c = self.warna
        self.warna = QColor(int(c.red() + (tr - c.red()) * 0.1),
                            int(c.green() + (tg - c.green()) * 0.1),
                            int(c.blue() + (tb - c.blue()) * 0.1))

        dasar = {"standby": 0.08, "listening": 0.35, "thinking": 0.15, "speaking": 0.8}[self.state]
        if self.state == "speaking":
            dasar *= 0.55 + 0.45 * abs(math.sin(self.t * 9) * math.sin(self.t * 3.3))
        self.level += (dasar - self.level) * 0.15
        n = len(self.bars)
        for i in range(n):
            gelombang = 0.5 + 0.5 * math.sin(i * 0.45 + self.t * 5)
            target = (0.35 * gelombang + 0.65 * random.random()) * self.level
            self.bars[i] += (target - self.bars[i]) * 0.35

        if self.n_tampil < len(self.teks_jawaban):
            self.n_tampil += 2  # efek mesin ketik
        self.update()

    # ---------- alat gambar ----------
    def _c(self, alpha, warna=None):
        c = QColor(warna or self.warna)
        c.setAlpha(max(0, min(255, int(alpha))))
        return c

    def _pen(self, alpha, width, warna=None):
        pen = QPen(self._c(alpha, warna), width)
        pen.setCapStyle(Qt.FlatCap)
        return pen

    def _arc_glow(self, p, cx, cy, r, start, span, width, alpha=230):
        rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
        for mul, a in ((4.0, 0.10), (2.2, 0.25), (1.0, 1.0)):
            p.setPen(self._pen(alpha * a, width * mul))
            p.drawArc(rect, int(start * 16), int(span * 16))

    def _font(self, px, bold=False):
        f = QFont(FONT)
        f.setPixelSize(max(8, int(px)))
        f.setBold(bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, px * 0.12)
        return f

    def _teks(self, p, x, y, teks, px, alpha=230, bold=False, align=Qt.AlignLeft, w=2000, warna=None):
        p.setFont(self._font(px, bold))
        p.setPen(self._c(alpha, warna))
        if align == Qt.AlignHCenter:
            rect = QRectF(x - w / 2, y - px, w, px * 1.6)
        elif align == Qt.AlignRight:
            rect = QRectF(x - w, y - px, w, px * 1.6)
        else:
            rect = QRectF(x, y - px, w, px * 1.6)
        p.setPen(QColor(0, 0, 0, int(alpha * 0.8)))  # bayangan agar terbaca di wallpaper terang
        for dx, dy in ((1.5, 1.5), (-1, 1), (1, -1)):
            p.drawText(rect.translated(dx, dy), align | Qt.AlignVCenter, teks)
        p.setPen(self._c(alpha, warna))
        p.drawText(rect, align | Qt.AlignVCenter, teks)

    def _panel(self, p, x, y, w, h, judul, S):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 14, 24, 205))
        p.drawRect(QRectF(x, y, w, h))
        L = 22 * S
        p.setPen(self._pen(230, 2.2 * S))
        for (px_, py_, dx, dy) in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
            p.drawLine(QPointF(px_, py_), QPointF(px_ + dx * L, py_))
            p.drawLine(QPointF(px_, py_), QPointF(px_, py_ + dy * L))
        p.setPen(self._pen(60, 1))
        p.drawRect(QRectF(x, y, w, h))
        self._teks(p, x + 18 * S, y + 30 * S, judul, 15 * S, 255, bold=True)
        p.setPen(self._pen(110, 1))
        p.drawLine(QPointF(x + 18 * S, y + 46 * S), QPointF(x + w - 18 * S, y + 46 * S))
        p.setBrush(self._c(230))
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(x + w - 18 * S - 40 * S, y + 44 * S, 40 * S, 4 * S))

    # ---------- menggambar ----------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setOpacity(self.opasitas)

        W, H = self.width(), self.height()
        S = H / 1080
        e = _ease((time.monotonic() - self.t_muncul) / 0.9)  # 0 -> 1 saat membuka
        cx, cy = W / 2, H * 0.47
        R = H * 0.17 * (0.55 + 0.45 * e)
        t = self.t

        # latar gelap lembut di belakang reaktor agar hologram kontras
        g = QRadialGradient(cx, cy, R * 2.6)
        g.setColorAt(0, QColor(0, 12, 22, 200))
        g.setColorAt(0.7, QColor(0, 12, 22, 120))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), R * 2.6, R * 2.6)

        self._gambar_reaktor(p, cx, cy, R, t, e, S)
        self._gambar_panel_kiri(p, W, H, S, e, cy)
        self._gambar_panel_kanan(p, W, H, S, e, cy)
        self._gambar_bawah(p, W, H, S, t)
        p.end()

    def _gambar_reaktor(self, p, cx, cy, R, t, e, S):
        p.setBrush(Qt.NoBrush)

        # lingkaran radar luar + sapuan radar
        for r, a in ((R * 1.78, 70), (R * 2.08, 45)):
            p.setPen(self._pen(a, 1))
            p.drawEllipse(QPointF(cx, cy), r, r)
        sweep = QConicalGradient(cx, cy, -t * 70)
        sweep.setColorAt(0.0, self._c(90))
        sweep.setColorAt(0.12, self._c(0))
        sweep.setColorAt(1.0, self._c(0))
        p.setPen(Qt.NoPen)
        p.setBrush(sweep)
        p.drawEllipse(QPointF(cx, cy), R * 2.08, R * 2.08)
        p.setBrush(QColor(0, 12, 22, 200))
        p.drawEllipse(QPointF(cx, cy), R * 1.62, R * 1.62)
        p.setBrush(Qt.NoBrush)

        # garis bidik (crosshair)
        p.setPen(self._pen(55, 1))
        for ang in (0, 90, 180, 270):
            a = math.radians(ang)
            p.drawLine(QPointF(cx + math.cos(a) * R * 1.65, cy + math.sin(a) * R * 1.65),
                       QPointF(cx + math.cos(a) * R * 2.35, cy + math.sin(a) * R * 2.35))

        # label kecil di sekeliling
        for ang, lbl in ((-135, "NEURAL"), (-45, "JARINGAN"), (45, "DAYA"), (135, "SENSOR")):
            a = math.radians(ang)
            x, y = cx + math.cos(a) * R * 2.0, cy + math.sin(a) * R * 2.0
            al = Qt.AlignLeft if math.cos(a) > 0 else Qt.AlignRight
            self._teks(p, x + (12 if math.cos(a) > 0 else -12) * S, y, lbl, 11 * S, 150, align=al, w=200 * S)
            p.setBrush(self._c(220))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(x, y), 3 * S, 3 * S)
            p.setBrush(Qt.NoBrush)

        # cincin gerigi (tick) berputar pelan
        garis = []
        n = 120
        rot = t * 8
        for i in range(n):
            a = math.radians(i * 360 / n + rot)
            panjang = R * (0.10 if i % 10 == 0 else 0.045)
            r1 = R * 1.52
            garis.append(QLineF(cx + math.cos(a) * r1, cy + math.sin(a) * r1,
                                cx + math.cos(a) * (r1 - panjang), cy + math.sin(a) * (r1 - panjang)))
        p.setPen(self._pen(200, 1.4 * S))
        p.drawLines(garis)

        # cincin bersegmen (3 busur tebal) searah jarum jam
        for k in range(3):
            self._arc_glow(p, cx, cy, R * 1.33, -t * 25 + k * 120, 85, 5 * S)
        # cincin putus-putus berlawanan arah
        for k in range(24):
            self._arc_glow(p, cx, cy, R * 1.22, t * 40 + k * 15, 7, 2 * S, 170)

        # visualizer suara melingkar
        garis = []
        n = len(self.bars)
        base = R * 0.98
        for i, v in enumerate(self.bars):
            a = math.radians(i * 360 / n - 90)
            panjang = R * 0.04 + v * R * 0.18
            garis.append(QLineF(cx + math.cos(a) * base, cy + math.sin(a) * base,
                                cx + math.cos(a) * (base + panjang), cy + math.sin(a) * (base + panjang)))
        p.setPen(self._pen(90, 5 * S))
        p.drawLines(garis)
        p.setPen(self._pen(240, 2 * S))
        p.drawLines(garis)

        # cincin dalam: saat memproses jadi spinner cepat
        if self.state == "thinking":
            self._arc_glow(p, cx, cy, R * 0.82, -t * 300, 100, 6 * S)
            self._arc_glow(p, cx, cy, R * 0.82, -t * 300 + 180, 100, 6 * S)
        else:
            self._arc_glow(p, cx, cy, R * 0.82, 0, 360, 2.5 * S, 160)
        self._arc_glow(p, cx, cy, R * 0.72, t * 60, 300, 1.2 * S, 140)

        # inti reaktor yang berdenyut
        rc = R * 0.42 * (1 + 0.05 * math.sin(t * 3) + 0.30 * self.level) * e
        g = QRadialGradient(cx, cy, rc * 1.9)
        g.setColorAt(0.0, QColor(255, 255, 255, 250))
        g.setColorAt(0.22, self._c(235))
        g.setColorAt(0.55, self._c(70))
        g.setColorAt(1.0, self._c(0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), rc * 1.9, rc * 1.9)

        # segitiga & segienam berputar di dalam inti
        p.setBrush(Qt.NoBrush)
        for sisi, rr, arah, alpha in ((6, rc * 1.25, 1, 150), (3, rc * 0.95, -1, 220)):
            poly = QPolygonF([QPointF(cx + math.cos(math.radians(arah * t * 30 + i * 360 / sisi - 90)) * rr,
                                      cy + math.sin(math.radians(arah * t * 30 + i * 360 / sisi - 90)) * rr)
                              for i in range(sisi)])
            p.setPen(self._pen(alpha, 1.5 * S, QColor(255, 255, 255)))
            p.drawPolygon(poly)

        # judul & status
        self._teks(p, cx, cy - R * 2.32, "J . A . R . V . I . S", 30 * S, 255, bold=True, align=Qt.AlignHCenter)
        self._teks(p, cx, cy - R * 2.32 + 32 * S, "JUST A RATHER VERY INTELLIGENT SYSTEM", 12 * S, 150,
                   align=Qt.AlignHCenter)
        kedip = 255 if self.state == "standby" else int(170 + 85 * abs(math.sin(t * 4)))
        titik = "." * (int(t * 3) % 4) if self.state != "standby" else ""
        self._teks(p, cx, cy + R * 2.3, f"[ {LABEL[self.state]}{titik:<3} ]", 20 * S, kedip, bold=True,
                   align=Qt.AlignHCenter)

    def _gambar_panel_kiri(self, p, W, H, S, e, cy):
        w, h = 380 * S, 560 * S
        x = 40 * S - (1 - e) * 200 * S
        y = cy - h / 2
        p.save()
        p.setOpacity(self.opasitas * e)
        self._panel(p, x, y, w, h, "STATUS SISTEM", S)

        now = datetime.datetime.now()
        self._teks(p, x + 18 * S, y + 100 * S, f"{now:%H:%M:%S}", 52 * S, 255, bold=True)
        self._teks(p, x + 18 * S, y + 140 * S,
                   f"{HARI[now.weekday()]}, {now.day} {BULAN[now.month - 1]} {now.year}", 14 * S, 170)

        yy = y + 190 * S
        for nama in ("CPU", "RAM", "DISK", "BATERAI"):
            v = self.stats.get(nama)
            self._teks(p, x + 18 * S, yy, nama, 13 * S, 200)
            self._teks(p, x + w - 18 * S, yy, "--" if v is None else f"{v:.0f}%", 13 * S, 255, bold=True,
                       align=Qt.AlignRight, w=120 * S)
            bx, by, bw = x + 18 * S, yy + 12 * S, w - 36 * S
            p.setPen(Qt.NoPen)
            p.setBrush(self._c(40))
            p.drawRect(QRectF(bx, by, bw, 8 * S))
            if v is not None:
                warna = QColor(255, 80, 80) if (nama != "BATERAI" and v > 85) or (nama == "BATERAI" and v < 20) \
                    else None
                p.setBrush(self._c(220, warna))
                p.drawRect(QRectF(bx, by, bw * v / 100 * e, 8 * S))
            yy += 50 * S

        self._teks(p, x + 18 * S, yy + 10 * S, "LOG PROTOKOL", 13 * S, 255, bold=True)
        yy += 40 * S
        log = list(self.log) or ["--:--:--  MENUNGGU PERINTAH"]
        for baris in log[-5:]:
            self._teks(p, x + 18 * S, yy, f"> {baris}", 12 * S, 170, w=w - 36 * S)
            yy += 22 * S
        p.restore()

    def _gambar_panel_kanan(self, p, W, H, S, e, cy):
        w, h = 400 * S, 560 * S
        x = W - w - 40 * S + (1 - e) * 200 * S
        y = cy - h / 2
        p.save()
        p.setOpacity(self.opasitas * e)
        self._panel(p, x, y, w, h, "KOMUNIKASI", S)

        flags = Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap
        yy = y + 70 * S
        self._teks(p, x + 18 * S, yy, "ANDA", 12 * S, 140)
        p.setFont(self._font(16 * S))
        p.setPen(QColor(230, 250, 255, 230))
        kotak = QRectF(x + 18 * S, yy + 14 * S, w - 36 * S, 120 * S)
        p.drawText(kotak, flags, self.teks_pengguna or "...")
        tinggi = p.boundingRect(kotak, flags, self.teks_pengguna or "...").height()

        yy += tinggi + 50 * S
        self._teks(p, x + 18 * S, yy, "JARVIS", 12 * S, 140)
        teks = self.teks_jawaban[: self.n_tampil]
        if self.state == "thinking":
            teks = "Menganalisis" + "." * (int(self.t * 3) % 4)
        elif int(self.t * 2) % 2 == 0 or self.n_tampil < len(self.teks_jawaban):
            teks += " \u258c"
        p.setFont(self._font(17 * S))
        p.setPen(self._c(255))
        p.drawText(QRectF(x + 18 * S, yy + 14 * S, w - 36 * S, y + h - yy - 30 * S), flags, teks)
        p.restore()

    def _gambar_bawah(self, p, W, H, S, t):
        y = H - 46 * S
        p.setPen(self._pen(70, 1))
        p.drawLine(QPointF(40 * S, y), QPointF(W - 40 * S, y))
        lebar = 160 * S
        pos = (t * 300 * S) % (W - 80 * S - lebar)
        p.setPen(self._pen(230, 3 * S))
        p.drawLine(QPointF(40 * S + pos, y), QPointF(40 * S + pos + lebar, y))
        self._teks(p, W / 2, y + 22 * S,
                   "SISTEM AI PRIBADI  //  SEMUA SISTEM NORMAL  //  KONEKSI NEURAL AKTIF", 12 * S, 140,
                   align=Qt.AlignHCenter, w=W)


# ------------------------------------------------------------------ #
def _ikon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QRadialGradient(32, 32, 30)
    g.setColorAt(0, QColor(255, 255, 255))
    g.setColorAt(0.4, QColor(0, 229, 255))
    g.setColorAt(1, QColor(0, 229, 255, 0))
    p.setBrush(g)
    p.setPen(QPen(QColor(0, 229, 255), 4))
    p.drawEllipse(6, 6, 52, 52)
    p.end()
    return QIcon(pm)


def buat_hud():
    """Membuat aplikasi Qt + HUD. Kembalikan (app, antarmuka) — antarmuka aman dipanggil dari thread lain."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    j = Jembatan()
    hud = HUD(j)
    tray = QSystemTrayIcon(_ikon(), app)
    tray.setToolTip("J.A.R.V.I.S.")
    menu = QMenu()
    aksi_tampil = QAction("Tampilkan HUD", menu, triggered=hud.on_tampil)
    aksi_sembunyi = QAction("Sembunyikan HUD", menu, triggered=lambda: setattr(hud, "target", 0.0))
    aksi_keluar = QAction("Matikan JARVIS", menu, triggered=app.quit)
    for a in (aksi_tampil, aksi_sembunyi, aksi_keluar):
        menu.addAction(a)
    tray.setContextMenu(menu)
    tray.show()
    j.s_notifikasi.connect(lambda judul, pesan: tray.showMessage(judul, pesan, _ikon(), 6000))

    def tanya(judul, pesan, kotak):
        box = QMessageBox(QMessageBox.Warning, judul, pesan, QMessageBox.Yes | QMessageBox.No)
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        box.setDefaultButton(QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Izinkan")
        box.button(QMessageBox.No).setText("Tolak")
        kotak["hasil"] = box.exec() == QMessageBox.Yes
        kotak["selesai"].set()
    j.s_konfirmasi.connect(tanya)
    app.setWindowIcon(_ikon())
    app._jarvis_refs = (j, hud, tray, menu)  # cegah objek dihapus garbage collector
    return app, Antarmuka(j, menu)


def _demo(ui: Antarmuka):
    time.sleep(0.5)
    ui.tampil(); ui.status("speaking")
    ui.jawaban("Selamat datang kembali, Tuan. Semua sistem online dan siap digunakan.")
    time.sleep(5)
    ui.status("listening"); time.sleep(3)
    ui.pengguna("Jarvis, berapa baterai laptop saya?")
    ui.status("thinking"); ui.protokol("info_sistem"); time.sleep(3)
    ui.jawaban("Baterai Anda 100 persen dan sedang dicas, Tuan. Kondisi sistem prima.")
    ui.status("speaking"); time.sleep(5)
    ui.pengguna("Buka YouTube dan putar lagu santai")
    ui.status("thinking"); ui.protokol("cari_di_browser"); time.sleep(2.5)
    ui.jawaban("Tentu. Saya sudah membuka YouTube dengan daftar lagu santai untuk Anda.")
    ui.status("speaking"); time.sleep(5)
    ui.status("standby"); ui.sembunyi(1500); time.sleep(3)
    ui.keluar()


if __name__ == "__main__":
    import signal
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app, ui = buat_hud()
    threading.Thread(target=_demo, args=(ui,), daemon=True).start()
    app.exec()
