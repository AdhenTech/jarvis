"""
Kendali penuh laptop untuk JARVIS:
  1. PowerShell  - menjalankan perintah apa pun di Windows (perintah berbahaya wajib izin pengguna).
  2. Layar       - melihat layar (screenshot) dan menggerakkan mouse / keyboard, lewat
                   computer use toolset dari Anthropic (computer_toolset_20260801).

Rem darurat: geser mouse ke POJOK KIRI ATAS layar, atau klik kanan ikon tray -> "Hentikan aksi".
"""

import base64
import io
import re
import subprocess
import threading
import time

TOOLSET_KOMPUTER = {"type": "computer_toolset_20260801"}

TOOL_POWERSHELL = {
    "name": "jalankan_powershell",
    "description": (
        "Menjalankan perintah PowerShell di laptop Windows pengguna dan mengembalikan output-nya. "
        "Bisa untuk apa saja: mengelola file & folder, membuka / menutup program, mengatur Windows, "
        "melihat info sistem, jaringan, instal aplikasi lewat winget, dll. Berjalan sebagai pengguna biasa "
        "(bukan admin). Utamakan alat ini dibanding mengklik layar bila tugas bisa dikerjakan lewat perintah. "
        "Set berisiko=true untuk perintah yang menghapus, menimpa, memindahkan, mematikan, menginstal, atau "
        "mengubah pengaturan; pengguna akan dimintai izin dulu."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "perintah": {"type": "string", "description": "Skrip PowerShell yang akan dijalankan"},
            "penjelasan": {"type": "string", "description": "Penjelasan singkat dalam Bahasa Indonesia "
                                                            "tentang apa yang dilakukan perintah ini"},
            "berisiko": {"type": "boolean"},
        },
        "required": ["perintah", "penjelasan", "berisiko"],
        "additionalProperties": False,
    },
}

# Pola perintah yang selalu dimintakan izin walau model menganggapnya aman
POLA_BERBAHAYA = re.compile("|".join([
    r"\bremove-item\b", r"\b(rm|del|erase|rd|rmdir|ri)\s", r"\bformat-volume\b", r"(^|[\s;|&(])format(\.com)?\s+[a-z]:", r"\bdiskpart\b",
    r"\bclear-(content|recyclebin|disk)\b", r"\bstop-computer\b", r"\brestart-computer\b", r"\bshutdown\b",
    r"\breg(\.exe)?\s+(delete|add|import)", r"\b(set|new|remove)-itemproperty\b", r"\bset-executionpolicy\b",
    r"\bnetsh\b", r"\bbcdedit\b", r"\bcipher\b", r"\buninstall", r"\bwinget\s+(install|uninstall|upgrade)",
    r"\bstop-process\b", r"\btaskkill\b", r"\bkill\b", r"\b(move|rename|copy)-item\b", r"\b(mv|move|ren)\s",
    r"\bset-content\b", r"\badd-content\b", r"\bout-file\b", r"(?<![<2])>\s*[^&\s]", r"\bicacls\b",
    r"\btakeown\b", r"\b(disable|enable)-", r"\bsc(\.exe)?\s+(delete|stop|config|create)",
    r"\b(invoke-webrequest|iwr|invoke-restmethod|irm|curl|wget|invoke-expression|iex)\b",
    r"-verb\s+runas", r"\bsend-mailmessage\b", r"\bset-(service|date|timezone|mppreference)\b",
    r"\bnew-item\b", r"\bmkdir\b", r"\bschtasks\b", r"\bregister-scheduledtask\b",
]), re.IGNORECASE)


def perlu_izin(perintah: str, berisiko: bool) -> bool:
    return berisiko or bool(POLA_BERBAHAYA.search(perintah))


def jalankan_powershell(perintah: str, batas_detik: int = 120) -> str:
    skrip = ("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
             "$ProgressPreference = 'SilentlyContinue'; " + perintah)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", skrip],
                           capture_output=True, timeout=batas_detik, creationflags=flags)
    except subprocess.TimeoutExpired:
        return f"Perintah dihentikan karena melebihi {batas_detik} detik."
    out = r.stdout.decode("utf-8", "replace").strip()
    err = r.stderr.decode("utf-8", "replace").strip()
    hasil = out or "(tanpa output)"
    if err:
        hasil += f"\n[error]\n{err}"
    hasil = f"[kode keluar {r.returncode}]\n{hasil}"
    return hasil if len(hasil) <= 8000 else hasil[:8000] + "\n...(dipotong)"


# ------------------------------------------------------------------ #
# Kendali layar (computer use toolset)
# ------------------------------------------------------------------ #
NAMA_TOMBOL = {
    "return": "enter", "enter": "enter", "escape": "esc", "esc": "esc", "backspace": "backspace",
    "delete": "delete", "del": "delete", "tab": "tab", "space": "space", "super": "win", "win": "win",
    "cmd": "win", "meta": "win", "super_l": "win", "control": "ctrl", "ctrl": "ctrl", "control_l": "ctrl",
    "alt": "alt", "alt_l": "alt", "shift": "shift", "shift_l": "shift", "page_up": "pageup",
    "prior": "pageup", "page_down": "pagedown", "next": "pagedown", "home": "home", "end": "end",
    "up": "up", "down": "down", "left": "left", "right": "right", "insert": "insert",
    "print": "printscreen", "caps_lock": "capslock", "menu": "apps",
}


def _tombol(nama: str) -> str:
    n = nama.strip().lower()
    return NAMA_TOMBOL.get(n, n)


class Berhenti(Exception):
    """Aksi layar dihentikan pengguna (rem darurat)."""


class Layar:
    LEBAR_MAKS = 1366  # screenshot dikecilkan ke sini: hemat token, tetap jelas

    def __init__(self):
        import pyautogui
        self.pg = pyautogui
        pyautogui.FAILSAFE = True   # mouse ke pojok kiri atas = berhenti
        pyautogui.PAUSE = 0.05
        self.skala = 1.0
        self.berhenti = threading.Event()

    @staticmethod
    def _tangkap(bbox=None):
        # Pillow ImageGrab ikut menangkap menu, tooltip, dan popup (jendela berlapis) di layar utama.
        from PIL import ImageGrab
        return ImageGrab.grab(bbox=bbox, all_screens=False).convert("RGB")

    # --- koordinat: model memakai piksel screenshot yang sudah dikecilkan ---
    def _asli(self, xy):
        x, y = xy
        return int(round(x / self.skala)), int(round(y / self.skala))

    def _png(self, img) -> str:
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode()

    def screenshot(self) -> str:
        from PIL import Image
        img = self._tangkap()
        self.skala = min(1.0, self.LEBAR_MAKS / img.width)
        if self.skala < 1.0:
            img = img.resize((round(img.width * self.skala), round(img.height * self.skala)), Image.LANCZOS)
        return self._png(img)

    def zoom(self, region) -> str:
        from PIL import Image
        x0, y0 = self._asli(region[:2])
        x1, y1 = self._asli(region[2:])
        kiri, atas = min(x0, x1), min(y0, y1)
        img = self._tangkap((kiri, atas, max(kiri + 1, x0, x1), max(atas + 1, y0, y1)))
        img.thumbnail((1600, 1600), Image.LANCZOS)  # tetap di bawah batas ukuran gambar
        return self._png(img)

    def _dengan_modifier(self, mods: str | None, aksi):
        tombol = [_tombol(m) for m in mods.split("+")] if mods else []
        for t in tombol:
            self.pg.keyDown(t)
        try:
            aksi()
        finally:
            for t in reversed(tombol):
                self.pg.keyUp(t)

    def _ketik(self, teks: str):
        if teks.isascii():
            self.pg.write(teks, interval=0.01)
            return
        import pyperclip  # karakter non-ASCII (emoji, huruf khusus) lewat clipboard
        lama = pyperclip.paste()
        pyperclip.copy(teks)
        self.pg.hotkey("ctrl", "v")
        time.sleep(0.2)
        pyperclip.copy(lama)

    def jalankan(self, nama: str, inp: dict):
        """Kembalikan ("gambar", base64png) atau ("teks", str)."""
        if self.berhenti.is_set():
            raise Berhenti()
        pg = self.pg
        xy = self._asli(inp["coordinate"]) if inp.get("coordinate") else None
        mods = inp.get("text") if nama not in ("type", "key", "hold_key") else None

        if nama == "screenshot":
            return "gambar", self.screenshot()
        if nama == "zoom":
            return "gambar", self.zoom(inp["region"])
        if nama in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
            tombol = {"right_click": "right", "middle_click": "middle"}.get(nama, "left")
            klik = {"double_click": 2, "triple_click": 3}.get(nama, 1)
            pos = xy or pg.position()
            self._dengan_modifier(mods, lambda: pg.click(*pos, clicks=klik, interval=0.08, button=tombol))
        elif nama == "mouse_move":
            pg.moveTo(*xy, duration=0.15)
        elif nama == "left_click_drag":
            awal = self._asli(inp["start_coordinate"])

            def seret():
                pg.moveTo(*awal)
                pg.mouseDown()
                pg.moveTo(*xy, duration=0.4)
                pg.mouseUp()
            self._dengan_modifier(mods, seret)
        elif nama == "left_mouse_down":
            pg.mouseDown()
        elif nama == "left_mouse_up":
            pg.mouseUp()
        elif nama == "cursor_position":
            x, y = pg.position()
            return "teks", f"X={int(x * self.skala)}, Y={int(y * self.skala)}"
        elif nama == "scroll":
            if xy:
                pg.moveTo(*xy)
            n = int(inp.get("scroll_amount", 3))
            arah = inp.get("scroll_direction", "down")

            def gulir():
                if arah in ("up", "down"):
                    pg.scroll(n * 120 if arah == "up" else -n * 120)
                else:
                    pg.hscroll(n * 120 if arah == "right" else -n * 120)
            self._dengan_modifier(mods, gulir)
        elif nama == "type":
            self._ketik(inp["text"])
        elif nama == "key":
            kombinasi = [_tombol(k) for k in inp["text"].split("+")]
            for _ in range(int(inp.get("repeat", 1))):
                pg.hotkey(*kombinasi)
        elif nama == "hold_key":
            kombinasi = [_tombol(k) for k in inp["text"].split("+")]
            for k in kombinasi:
                pg.keyDown(k)
            time.sleep(min(float(inp.get("duration", 1)), 300))
            for k in reversed(kombinasi):
                pg.keyUp(k)
        elif nama == "wait":
            time.sleep(min(float(inp.get("duration", 1)), 300))
        else:
            raise ValueError(f"Aksi layar tidak dikenal: {nama}")
        return "teks", "OK"
