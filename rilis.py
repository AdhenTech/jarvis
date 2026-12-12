"""
Membuat installer JARVIS dan (opsional) menerbitkannya sebagai update.

  python rilis.py                         -> buat installer untuk versi sekarang
  python rilis.py 1.0.1 -c "Catatan"      -> naikkan versi lalu buat installer + latest.json
  python rilis.py 1.0.1 -c "..." --terbitkan
        -> sekaligus upload ke GitHub Releases. Semua JARVIS yang terpasang akan
           mengunduh update ini otomatis (dicek saat dibuka dan tiap 6 jam).
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Folder build berpath pendek, supaya file di dalamnya tidak melewati batas 260 karakter Windows
BUILD = Path(os.environ.get("TEMP", ROOT)) / "jarvis_build"
ISCC_KANDIDAT = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Inno Setup 6/ISCC.exe",
    Path("C:/Program Files (x86)/Inno Setup 6/ISCC.exe"),
    Path("C:/Program Files/Inno Setup 6/ISCC.exe"),
]


def langkah(teks):
    print(f"\n\033[96m==> {teks}\033[0m", flush=True)


def set_versi(versi: str):
    if not re.fullmatch(r"\d+\.\d+\.\d+", versi):
        sys.exit("Format versi harus seperti 1.0.1")
    f = ROOT / "versi.py"
    isi = re.sub(r'^VERSI = ".*"$', f'VERSI = "{versi}"', f.read_text(encoding="utf-8"), flags=re.M)
    f.write_text(isi, encoding="utf-8")


def baca_versi():
    ns = {}
    exec((ROOT / "versi.py").read_text(encoding="utf-8"), ns)
    return ns["VERSI"], ns["REPO_GITHUB"]


def buat_ikon():
    tujuan = ROOT / "aset" / "jarvis.ico"
    if tujuan.exists():
        return
    langkah("Membuat ikon")
    tujuan.parent.mkdir(exist_ok=True)
    from PySide6.QtCore import Qt, QPointF
    from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap, QRadialGradient
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
    pm = QPixmap(256, 256)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(4, 16, 28))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(128, 128), 124, 124)
    g = QRadialGradient(128, 128, 80)
    g.setColorAt(0, QColor(255, 255, 255))
    g.setColorAt(0.3, QColor(0, 229, 255))
    g.setColorAt(1, QColor(0, 229, 255, 0))
    p.setBrush(g)
    p.drawEllipse(QPointF(128, 128), 80, 80)
    p.setBrush(Qt.NoBrush)
    for r, w, start, span in ((108, 12, 30, 100), (108, 12, 150, 100), (108, 12, 270, 100), (86, 4, 0, 360)):
        p.setPen(QPen(QColor(0, 229, 255), w))
        p.drawArc(128 - r, 128 - r, 2 * r, 2 * r, start * 16, span * 16)
    p.end()
    if not pm.save(str(tujuan), "ICO"):
        sys.exit("Gagal menyimpan ikon .ico")


def jalankan_pyinstaller():
    langkah("Mengemas aplikasi dengan PyInstaller (beberapa menit)")
    shutil.rmtree(BUILD, ignore_errors=True)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
           "--name", "JARVIS", "--icon", str(ROOT / "aset" / "jarvis.ico"),
           "--distpath", str(BUILD / "dist"), "--workpath", str(BUILD / "work"),
           "--specpath", str(BUILD),
           "--collect-all", "speech_recognition",
           "--hidden-import", "pyttsx3.drivers", "--hidden-import", "pyttsx3.drivers.sapi5",
           "--exclude-module", "tkinter",
           "jarvis.py"]
    subprocess.run(cmd, cwd=ROOT, check=True)


def jalankan_inno(versi):
    langkah("Membuat installer dengan Inno Setup")
    iscc = next((p for p in ISCC_KANDIDAT if p.exists()), None)
    if not iscc:
        sys.exit("Inno Setup tidak ditemukan. Pasang dengan: winget install JRSoftware.InnoSetup")
    subprocess.run([str(iscc), "/Q", f"/DMyAppVersion={versi}", f"/DSourceDir={BUILD / 'dist' / 'JARVIS'}",
                    "installer.iss"], cwd=ROOT, check=True)
    return ROOT / "dist_installer" / f"JARVIS-Setup-{versi}.exe"


def tulis_manifest(installer: Path, versi, repo, catatan):
    sha = hashlib.sha256(installer.read_bytes()).hexdigest()
    info = {
        "versi": versi,
        "url": f"https://github.com/{repo}/releases/download/v{versi}/{installer.name}",
        "sha256": sha,
        "catatan": catatan,
    }
    path = installer.parent / "latest.json"
    path.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def terbitkan(installer, manifest, versi, repo, catatan):
    langkah(f"Menerbitkan v{versi} ke github.com/{repo}")
    subprocess.run(["gh", "release", "create", f"v{versi}", str(installer), str(manifest),
                    "--repo", repo, "--title", f"JARVIS {versi}", "--notes", catatan or f"JARVIS {versi}"],
                   check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("versi", nargs="?", help="versi baru, mis. 1.0.1")
    ap.add_argument("-c", "--catatan", default="", help="catatan perubahan")
    ap.add_argument("--terbitkan", action="store_true", help="upload ke GitHub Releases")
    ap.add_argument("--lewati-pyinstaller", action="store_true", help="pakai folder dist yang sudah ada")
    a = ap.parse_args()

    if a.versi:
        set_versi(a.versi)
    versi, repo = baca_versi()
    buat_ikon()
    if not a.lewati_pyinstaller:
        jalankan_pyinstaller()
    installer = jalankan_inno(versi)
    manifest = tulis_manifest(installer, versi, repo, a.catatan)
    print(f"\nInstaller : {installer}  ({installer.stat().st_size / 1e6:.0f} MB)\nManifest  : {manifest}")
    if a.terbitkan:
        if not repo:
            sys.exit("REPO_GITHUB di versi.py masih kosong.")
        terbitkan(installer, manifest, versi, repo, a.catatan)
        print("\nSelesai! JARVIS yang sudah terpasang akan mengambil update ini otomatis.")


if __name__ == "__main__":
    main()
