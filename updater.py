"""
Update otomatis JARVIS.

Cara kerja:
1. Secara berkala JARVIS membaca file latest.json dari rilis terbaru di GitHub:
     {"versi": "1.0.1", "url": "https://.../JARVIS-Setup-1.0.1.exe", "sha256": "...", "catatan": "..."}
2. Bila versinya lebih baru, installer diunduh dan sidik jarinya (SHA-256) dicocokkan,
   supaya file yang rusak atau dipalsukan tidak pernah dijalankan.
3. Installer dijalankan diam-diam, JARVIS menutup diri, installer memasang versi baru
   lalu membuka JARVIS lagi.
"""

import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from versi import VERSI, url_update

INTERVAL_CEK = 6 * 60 * 60  # cek tiap 6 jam
HEADERS = {"User-Agent": f"JARVIS-Updater/{VERSI}"}


def _ke_angka(v: str) -> tuple:
    return tuple(int(x) for x in v.strip().lstrip("vV").split("."))


def _url_aman(url: str) -> bool:
    u = urlparse(url)
    # https wajib; http hanya diizinkan ke komputer sendiri (untuk pengujian)
    return u.scheme == "https" or (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"))


def cek_update(url: str | None = None, versi_sekarang: str = VERSI) -> dict | None:
    """Kembalikan info rilis bila ada versi lebih baru, selain itu None."""
    url = url or url_update()
    if not url or not _url_aman(url):
        return None
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as r:
        info = json.load(r)
    if _ke_angka(info["versi"]) > _ke_angka(versi_sekarang):
        return info
    return None


def unduh_installer(info: dict) -> Path:
    url = info["url"]
    if not _url_aman(url):
        raise ValueError("Alamat installer tidak aman (harus https).")
    tujuan = Path(tempfile.gettempdir()) / f"JARVIS-Setup-{info['versi']}.exe"
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r, open(tujuan, "wb") as f:
        while blok := r.read(1 << 20):
            h.update(blok)
            f.write(blok)
    if h.hexdigest().lower() != info["sha256"].strip().lower():
        tujuan.unlink(missing_ok=True)
        raise ValueError("Sidik jari installer tidak cocok. Update dibatalkan demi keamanan.")
    return tujuan


def jalankan_installer(path: Path, ekstra: list[str] | None = None):
    args = [str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"]
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(args + (ekstra or []), creationflags=flags, close_fds=True)


class PembaruOtomatis(threading.Thread):
    """Thread latar yang mengecek update. `saat_update(info)` dipanggil sebelum installer dijalankan;
    `saat_selesai()` dipanggil setelahnya — di situ aplikasi harus menutup diri."""

    def __init__(self, saat_update, saat_selesai, saat_gagal=None, jeda_awal=20):
        super().__init__(daemon=True)
        self.saat_update = saat_update
        self.saat_selesai = saat_selesai
        self.saat_gagal = saat_gagal or (lambda e: print(f"(update) {e}"))
        self.jeda_awal = jeda_awal
        self._sekarang = threading.Event()

    def cek_sekarang(self):
        self._sekarang.set()

    def run(self):
        self._sekarang.wait(self.jeda_awal)
        while True:
            self._sekarang.clear()
            try:
                info = cek_update()
                if info:
                    self.saat_update(info)
                    path = unduh_installer(info)
                    jalankan_installer(path)
                    self.saat_selesai()
                    return
            except Exception as e:
                self.saat_gagal(e)
            self._sekarang.wait(INTERVAL_CEK)
