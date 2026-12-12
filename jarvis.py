"""
J.A.R.V.I.S. - Just A Rather Very Intelligent System
Asisten AI pribadi berbasis suara untuk Windows, ditenagai Claude.

Mode:
  python jarvis.py          -> mode suara (bicara ke mikrofon, JARVIS menjawab dengan suara)
  python jarvis.py --teks   -> mode ketik (tanpa mikrofon)
  python jarvis.py --bisu   -> mode suara tapi jawaban hanya ditulis (tanpa suara)
"""

import argparse
import asyncio
import datetime
import json
import os
import platform
import queue
import subprocess
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

import anthropic

# ------------------------------------------------------------------ #
# Konfigurasi
# ------------------------------------------------------------------ #
MODEL = "claude-opus-5-5"
NAMA_PENGGUNA = os.environ.get("JARVIS_NAMA", "Tuan")      # cara JARVIS memanggil Anda
SUARA_TTS = os.environ.get("JARVIS_SUARA", "id-ID-ArdiNeural")  # suara pria Indonesia
# Pengenal suara kadang menulis "Jarvis" dengan ejaan lain, jadi semua variasi ini diterima.
WAKE_WORDS = ("jarvis", "jervis", "jarfis", "javis", "jarviz", "jarves", "harvis", "jarwis")
# Data pengguna disimpan di %APPDATA%\JARVIS supaya tetap aman saat software di-update / diinstal ulang.
FOLDER_DATA = Path(os.environ.get("APPDATA", Path.home())) / "JARVIS"
FILE_CATATAN = FOLDER_DATA / "catatan.json"
FILE_CONFIG = FOLDER_DATA / "config.json"
TERINSTAL = getattr(sys, "frozen", False)  # True bila berjalan sebagai JARVIS.exe hasil installer
antrian_ketik: "queue.Queue[str]" = queue.Queue()  # perintah yang diketik lewat menu tray
DRIVE_C = "C:\\"

SYSTEM_PROMPT = f"""Kamu adalah J.A.R.V.I.S., asisten AI pribadi yang cerdas, sopan, dan sedikit jenaka \
dengan gaya kepala pelayan Inggris yang setia. Kamu memanggil penggunamu "{NAMA_PENGGUNA}".

Kamu berjalan di komputer Windows milik {NAMA_PENGGUNA} dan punya alat (tools) untuk:
membuka aplikasi dan situs web, mencari di internet, melihat info sistem, menyimpan dan membaca catatan,
mengatur volume, dan mengunci atau mematikan komputer. Gunakan alat itu bila diminta.

Aturan menjawab:
- Jawaban akan DIUCAPKAN lewat suara, jadi bicaralah singkat dan natural: biasanya 1-3 kalimat.
- Jangan pakai markdown, bullet, tabel, emoji, atau simbol aneh.
- Gunakan bahasa yang sama dengan pengguna (default Bahasa Indonesia).
- Setelah menjalankan alat, laporkan hasilnya dengan singkat.
- Untuk mematikan / restart komputer, selalu minta konfirmasi lisan dulu sebelum memanggil alatnya."""

# ------------------------------------------------------------------ #
# Tools (kemampuan JARVIS di komputer)
# ------------------------------------------------------------------ #
APLIKASI = {
    "notepad": "notepad",
    "kalkulator": "calc",
    "calculator": "calc",
    "paint": "mspaint",
    "explorer": "explorer",
    "file explorer": "explorer",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "task manager": "taskmgr",
    "settings": "ms-settings:",
    "pengaturan": "ms-settings:",
    "chrome": "chrome",
    "edge": "msedge",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "spotify": "spotify:",
    "vscode": "code",
    "vs code": "code",
}

TOOLS = [
    {
        "name": "waktu_sekarang",
        "description": "Mendapatkan tanggal, hari, dan jam saat ini di komputer pengguna.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "buka_aplikasi",
        "description": "Membuka aplikasi di Windows. Contoh: notepad, kalkulator, paint, explorer, chrome, "
                       "edge, word, excel, powerpoint, spotify, vscode, task manager, pengaturan, cmd.",
        "input_schema": {
            "type": "object",
            "properties": {"nama": {"type": "string", "description": "Nama aplikasi"}},
            "required": ["nama"],
            "additionalProperties": False,
        },
    },
    {
        "name": "buka_website",
        "description": "Membuka situs web di browser default. Bisa URL lengkap atau nama situs (youtube.com).",
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cari_di_browser",
        "description": "Membuka hasil pencarian Google atau YouTube di browser untuk dilihat pengguna.",
        "input_schema": {
            "type": "object",
            "properties": {
                "kata_kunci": {"type": "string"},
                "situs": {"type": "string", "enum": ["google", "youtube"]},
            },
            "required": ["kata_kunci", "situs"],
            "additionalProperties": False,
        },
    },
    {
        "name": "info_sistem",
        "description": "Melihat kondisi komputer: baterai, pemakaian CPU, RAM, dan disk.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "simpan_catatan",
        "description": "Menyimpan catatan / pengingat milik pengguna agar bisa dibaca lagi nanti.",
        "input_schema": {
            "type": "object",
            "properties": {"isi": {"type": "string"}},
            "required": ["isi"],
            "additionalProperties": False,
        },
    },
    {
        "name": "baca_catatan",
        "description": "Membaca semua catatan yang pernah disimpan pengguna.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "atur_volume",
        "description": "Menaikkan, menurunkan, atau membisukan volume suara komputer.",
        "input_schema": {
            "type": "object",
            "properties": {"aksi": {"type": "string", "enum": ["naik", "turun", "bisu"]}},
            "required": ["aksi"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kontrol_daya",
        "description": "Mengunci layar, mematikan, atau me-restart komputer. Untuk matikan/restart "
                       "WAJIB sudah dapat konfirmasi pengguna di percakapan sebelumnya.",
        "input_schema": {
            "type": "object",
            "properties": {"aksi": {"type": "string", "enum": ["kunci", "matikan", "restart", "batal"]}},
            "required": ["aksi"],
            "additionalProperties": False,
        },
    },
    # Tool server dari Anthropic: JARVIS bisa mencari info terbaru di internet sendiri.
    {"type": "web_search_20260318", "name": "web_search", "max_uses": 3},
]


def _baca_catatan_file() -> list:
    try:
        return json.loads(FILE_CATATAN.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def jalankan_tool(nama: str, inp: dict) -> str:
    """Menjalankan tool yang diminta Claude, mengembalikan hasil sebagai teks."""
    if nama == "waktu_sekarang":
        hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
        now = datetime.datetime.now()
        return f"{hari[now.weekday()]}, {now:%d-%m-%Y}, pukul {now:%H:%M}"

    if nama == "buka_aplikasi":
        key = inp["nama"].strip().lower()
        target = APLIKASI.get(key, key)
        # 'start' memakai pencarian aplikasi Windows, jadi nama yang tidak ada di daftar pun bisa dicoba.
        subprocess.Popen(f'start "" "{target}"', shell=True)
        return f"Perintah membuka '{inp['nama']}' sudah dijalankan."

    if nama == "buka_website":
        url = inp["url"].strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        webbrowser.open(url)
        return f"Membuka {url}"

    if nama == "cari_di_browser":
        q = quote_plus(inp["kata_kunci"])
        if inp["situs"] == "youtube":
            url = f"https://www.youtube.com/results?search_query={q}"
        else:
            url = f"https://www.google.com/search?q={q}"
        webbrowser.open(url)
        return f"Hasil pencarian {inp['situs']} untuk '{inp['kata_kunci']}' sudah dibuka."

    if nama == "info_sistem":
        import psutil
        bagian = [f"OS {platform.system()} {platform.release()}",
                  f"CPU {psutil.cpu_percent(interval=0.5)}%",
                  f"RAM terpakai {psutil.virtual_memory().percent}%",
                  f"Disk C terpakai {psutil.disk_usage(DRIVE_C).percent}%"]
        bat = psutil.sensors_battery()
        if bat:
            status = "sedang dicas" if bat.power_plugged else "tidak dicas"
            bagian.append(f"baterai {bat.percent:.0f}% ({status})")
        return ", ".join(bagian)

    if nama == "simpan_catatan":
        FOLDER_DATA.mkdir(parents=True, exist_ok=True)
        catatan = _baca_catatan_file()
        catatan.append({"waktu": f"{datetime.datetime.now():%d-%m-%Y %H:%M}", "isi": inp["isi"]})
        FILE_CATATAN.write_text(json.dumps(catatan, ensure_ascii=False, indent=2), encoding="utf-8")
        return "Catatan tersimpan."

    if nama == "baca_catatan":
        catatan = _baca_catatan_file()
        if not catatan:
            return "Belum ada catatan."
        return "\n".join(f"[{c['waktu']}] {c['isi']}" for c in catatan)

    if nama == "atur_volume":
        # Tombol media Windows: 175 = volume naik, 174 = turun, 173 = bisu
        kode, ulang = {"naik": (175, 5), "turun": (174, 5), "bisu": (173, 1)}[inp["aksi"]]
        ps = ("$w = New-Object -ComObject WScript.Shell; "
              f"1..{ulang} | ForEach-Object {{ $w.SendKeys([char]{kode}) }}")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
        return f"Volume: {inp['aksi']}."

    if nama == "kontrol_daya":
        perintah = {
            "kunci": "rundll32.exe user32.dll,LockWorkStation",
            "matikan": "shutdown /s /t 30",
            "restart": "shutdown /r /t 30",
            "batal": "shutdown /a",
        }[inp["aksi"]]
        subprocess.run(perintah, shell=True)
        if inp["aksi"] in ("matikan", "restart"):
            return f"Komputer akan {inp['aksi']} dalam 30 detik. Katakan 'batal' untuk membatalkan."
        return f"Perintah '{inp['aksi']}' dijalankan."

    raise ValueError(f"Tool tidak dikenal: {nama}")


# ------------------------------------------------------------------ #
# Suara: text-to-speech (bicara) dan speech-to-text (mendengar)
# ------------------------------------------------------------------ #
class Suara:
    def __init__(self, aktif: bool):
        self.aktif = aktif
        self.mode = None
        if not aktif:
            return
        try:
            import edge_tts  # noqa: F401  (suara natural Microsoft, butuh internet)
            import pygame
            pygame.mixer.init()
            self.mode = "edge"
        except Exception:
            try:
                import pyttsx3
                self.engine = pyttsx3.init()
                self.mode = "pyttsx3"
            except Exception:
                print("(!) Text-to-speech tidak tersedia, jawaban hanya ditampilkan sebagai teks.")

    def bicara(self, teks: str):
        print(f"\nJARVIS: {teks}\n")
        if not self.aktif or not teks:
            return
        try:
            if self.mode == "edge":
                self._bicara_edge(teks)
            elif self.mode == "pyttsx3":
                self.engine.say(teks)
                self.engine.runAndWait()
        except Exception as e:
            print(f"(!) Gagal bersuara: {e}")

    def bunyi_aktif(self):
        """Bunyi 'ting' futuristik saat JARVIS terpanggil."""
        if self.mode != "edge":
            return
        try:
            import array
            import math
            import pygame
            if not hasattr(self, "_chime"):
                rate, _, ch = pygame.mixer.get_init()
                buf, fase = array.array("h"), 0.0
                for f0, f1, dur in ((700, 1400, 0.08), (1400, 2100, 0.16)):
                    n = int(rate * dur)
                    for i in range(n):
                        fase += 2 * math.pi * (f0 + (f1 - f0) * i / n) / rate
                        env = min(1.0, i / (0.005 * rate)) * (1 - i / n) ** 2
                        v = int(7000 * env * math.sin(fase))
                        buf.extend([v] * ch)
                self._chime = pygame.mixer.Sound(buffer=buf.tobytes())
            self._chime.play()
        except Exception:
            pass

    def _bicara_edge(self, teks: str):
        import edge_tts
        import pygame
        path = Path(tempfile.gettempdir()) / "jarvis_suara.mp3"
        pygame.mixer.music.unload()
        asyncio.run(edge_tts.Communicate(teks, SUARA_TTS, rate="+5%").save(str(path)))
        pygame.mixer.music.load(str(path))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.wait(100)


class Telinga:
    """Mendengarkan mikrofon dan mengubah ucapan menjadi teks (Google Speech Recognition gratis)."""

    def __init__(self):
        import speech_recognition as sr
        self.sr = sr
        self.rec = sr.Recognizer()
        self.rec.pause_threshold = 0.8
        self.mic = sr.Microphone()
        with self.mic as source:
            print("Mengkalibrasi mikrofon, harap tenang sebentar...")
            self.rec.adjust_for_ambient_noise(source, duration=1)

    def dengar(self) -> str | None:
        with self.mic as source:
            try:
                audio = self.rec.listen(source, timeout=5, phrase_time_limit=15)
            except self.sr.WaitTimeoutError:
                return None
        try:
            return self.rec.recognize_google(audio, language="id-ID")
        except self.sr.UnknownValueError:
            return None
        except self.sr.RequestError as e:
            print(f"(!) Layanan pengenalan suara error: {e}")
            return None


# ------------------------------------------------------------------ #
# Otak JARVIS: Claude + loop tool
# ------------------------------------------------------------------ #
class Otak:
    def __init__(self):
        self.client = anthropic.Anthropic()  # pakai ANTHROPIC_API_KEY atau login `ant auth login`
        self.messages: list = []
        self.saat_tool = lambda nama: None  # dipanggil setiap kali tool dijalankan (untuk HUD)

    def pikir(self, teks_pengguna: str) -> str:
        self.messages.append({"role": "user", "content": teks_pengguna})
        while True:
            response = self.client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=self.messages,
                # "low" = cepat & hemat, cocok untuk percakapan suara. Naikkan ke "medium"/"high" bila
                # ingin JARVIS berpikir lebih dalam.
                output_config={"effort": "low"},
                # Bila model utama menolak sebuah permintaan, API otomatis mencoba model cadangan.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                cache_control={"type": "ephemeral"},  # prompt caching otomatis -> lebih hemat
            )
            # Simpan seluruh konten (termasuk blok thinking) apa adanya agar percakapan tetap valid.
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "refusal":
                return "Maaf, saya tidak bisa membantu permintaan itu."

            if response.stop_reason == "pause_turn":  # pencarian web butuh dilanjutkan
                continue

            if response.stop_reason == "tool_use":
                hasil = []
                for blok in response.content:
                    if blok.type != "tool_use":
                        continue
                    print(f"   [menjalankan: {blok.name} {json.dumps(blok.input, ensure_ascii=False)}]")
                    self.saat_tool(blok.name)
                    try:
                        isi = jalankan_tool(blok.name, blok.input)
                        hasil.append({"type": "tool_result", "tool_use_id": blok.id, "content": isi})
                    except Exception as e:
                        hasil.append({"type": "tool_result", "tool_use_id": blok.id,
                                      "content": f"Error: {e}", "is_error": True})
                self.messages.append({"role": "user", "content": hasil})
                continue

            # end_turn / max_tokens: ambil teks jawabannya
            return " ".join(b.text for b in response.content if b.type == "text").strip()


# ------------------------------------------------------------------ #
# Program utama
# ------------------------------------------------------------------ #
KATA_KELUAR = ("keluar", "exit", "quit", "selamat tinggal", "matikan jarvis", "sampai jumpa")


def sapaan() -> str:
    jam = datetime.datetime.now().hour
    waktu = "pagi" if jam < 11 else "siang" if jam < 15 else "sore" if jam < 19 else "malam"
    return f"Selamat {waktu}, {NAMA_PENGGUNA}. JARVIS siap membantu."


def tanya_otak(otak: Otak, teks: str) -> str:
    try:
        return otak.pikir(teks)
    except anthropic.AuthenticationError:
        return "Saya belum bisa terhubung ke otak saya. Kunci API belum diatur atau tidak valid."
    except anthropic.RateLimitError:
        return "Server sedang sibuk, coba lagi sebentar lagi."
    except anthropic.APIConnectionError:
        return "Koneksi internet sepertinya terputus."
    except anthropic.APIStatusError as e:
        return f"Terjadi kesalahan dari server, kode {e.status_code}."


class TanpaHUD:
    """Pengganti HUD bila tampilan hologram dimatikan / tidak tersedia: semua perintah diabaikan."""

    def __getattr__(self, _):
        return lambda *a, **k: None


def cari_wake_word(teks: str):
    """Kembalikan sisa kalimat setelah kata 'Jarvis', atau None bila tidak dipanggil."""
    low = teks.lower()
    for w in WAKE_WORDS:
        if w in low:
            return teks[low.index(w) + len(w):].strip(" ,.!?")
    return None


def jawab(otak, suara, ui, teks):
    ui.tampil()
    ui.pengguna(teks)
    ui.status("thinking")
    balasan = tanya_otak(otak, teks)
    ui.jawaban(balasan)
    ui.status("speaking")
    suara.bicara(balasan)


def ambil_perintah(telinga, sesi_aktif, args):
    """Ambil perintah berikutnya. Kembalikan (teks, lewat_ketik)."""
    try:
        return antrian_ketik.get_nowait(), True  # perintah dari menu "Ketik perintah..."
    except queue.Empty:
        pass
    if telinga:
        return telinga.dengar(), False
    if sys.stdin is not None and not TERINSTAL:  # dijalankan dari terminal
        try:
            return input("Anda: ").strip(), True
        except (EOFError, KeyboardInterrupt):
            return None, None  # sinyal berhenti
    return antrian_ketik.get(), True  # tanpa mikrofon & tanpa konsol: tunggu perintah dari tray


def loop_asisten(args, otak, suara, telinga, ui):
    ui.tampil()
    ui.status("speaking")
    ui.jawaban(sapaan())
    suara.bunyi_aktif()
    suara.bicara(sapaan())
    ui.status("standby")
    ui.sembunyi(3000)
    if telinga and not args.tanpa_wake_word:
        print("Ucapkan 'Jarvis' diikuti perintah Anda. Contoh: 'Jarvis, jam berapa sekarang?'")

    sesi_aktif = False  # setelah dipanggil, JARVIS mendengar perintah lanjutan tanpa perlu "Jarvis" lagi
    while True:
        if telinga and sesi_aktif:
            ui.status("listening")
        teks, lewat_ketik = ambil_perintah(telinga, sesi_aktif, args)
        if lewat_ketik is None:
            break
        if not teks:
            if telinga and sesi_aktif:  # diam terlalu lama -> hologram menghilang
                sesi_aktif = False
                ui.status("standby")
                ui.sembunyi(1000)
            continue
        print(f"Anda: {teks}")

        if not lewat_ketik and not sesi_aktif and not args.tanpa_wake_word:
            sisa = cari_wake_word(teks)
            if sisa is None:
                continue
            suara.bunyi_aktif()
            ui.tampil()
            if not sisa:  # hanya "Jarvis" saja
                ui.pengguna(teks)
                ui.status("speaking")
                ui.jawaban(f"Ya, {NAMA_PENGGUNA}?")
                suara.bicara(f"Ya, {NAMA_PENGGUNA}?")
                sesi_aktif = True
                continue
            teks = sisa

        if any(k in teks.lower() for k in KATA_KELUAR):
            pamit = f"Baik, {NAMA_PENGGUNA}. Saya akan beristirahat. Sampai jumpa."
            ui.tampil()
            ui.status("speaking")
            ui.jawaban(pamit)
            suara.bicara(pamit)
            break

        jawab(otak, suara, ui, teks)
        if telinga:
            sesi_aktif = True
        else:
            ui.status("standby")
            ui.sembunyi(10000)


# ------------------------------------------------------------------ #
# Pengaturan, kunci API, satu-instance, update
# ------------------------------------------------------------------ #
def muat_config() -> dict:
    try:
        return json.loads(FILE_CONFIG.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def simpan_config(cfg: dict):
    FOLDER_DATA.mkdir(parents=True, exist_ok=True)
    FILE_CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def minta_api_key(app) -> str | None:
    """Tanya API key ke pengguna (jendela dialog, atau terminal bila tanpa HUD). Simpan bila diisi."""
    pesan = ("Tempel API key Claude Anda (buat di console.anthropic.com → API Keys).\n"
             "Kosongkan lalu OK bila Anda sudah login dengan `ant auth login`.")
    if app is not None:
        from PySide6.QtWidgets import QInputDialog, QLineEdit
        kunci, ok = QInputDialog.getText(None, "JARVIS — Hubungkan ke Claude", pesan, QLineEdit.Password)
        if not ok:
            return None
    elif sys.stdin:
        import getpass
        print(pesan)
        kunci = getpass.getpass("API key: ")
    else:
        return None
    cfg = muat_config()
    kunci = kunci.strip()
    if kunci:
        cfg["api_key"] = kunci
        cfg.pop("lewati_kunci", None)
        os.environ["ANTHROPIC_API_KEY"] = kunci
    else:
        cfg["lewati_kunci"] = True
    simpan_config(cfg)
    return kunci or None


def siapkan_kredensial(app):
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return
    cfg = muat_config()
    if cfg.get("api_key"):
        os.environ["ANTHROPIC_API_KEY"] = cfg["api_key"]
    elif not cfg.get("lewati_kunci"):
        minta_api_key(app)


_mutex = None


def sudah_berjalan() -> bool:
    """Cegah dua JARVIS berjalan bersamaan (mis. dari autostart + klik ikon)."""
    global _mutex
    if sys.platform != "win32":
        return False
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _mutex = kernel32.CreateMutexW(None, False, "Local\\JARVIS_AI_SATU_INSTANCE")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def mulai_pembaru(app, ui):
    from updater import PembaruOtomatis

    def saat_update(info):
        print(f"Update ditemukan: versi {info['versi']}")
        ui.notifikasi("Update JARVIS", f"Mengunduh versi {info['versi']}...")
        ui.tampil()
        ui.status("thinking")
        ui.jawaban(f"Memperbarui sistem ke versi {info['versi']}. Saya akan kembali sebentar lagi.")

    def saat_selesai():
        print("Installer update dijalankan, JARVIS menutup diri.")
        ui.keluar()
        if app is None:
            threading.Timer(2, os._exit, [0]).start()

    def saat_gagal(e):
        print(f"(update) {e}")

    p = PembaruOtomatis(saat_update, saat_selesai, saat_gagal)
    p.start()
    return p


def main():
    parser = argparse.ArgumentParser(description="JARVIS - asisten AI pribadi")
    parser.add_argument("--teks", action="store_true", help="mode ketik, tanpa mikrofon")
    parser.add_argument("--bisu", action="store_true", help="tanpa suara keluaran")
    parser.add_argument("--tanpa-wake-word", action="store_true",
                        help="mode suara: tidak perlu menyebut 'Jarvis' dulu")
    parser.add_argument("--tanpa-hud", action="store_true", help="matikan tampilan hologram")
    parser.add_argument("--cek-update", action="store_true", help="aktifkan update otomatis saat dijalankan dari kode")
    args = parser.parse_args()

    if TERINSTAL:  # versi .exe tidak punya jendela konsol: catat keluaran ke file log
        FOLDER_DATA.mkdir(parents=True, exist_ok=True)
        log = open(FOLDER_DATA / "jarvis.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
        print(f"\n=== JARVIS dimulai {datetime.datetime.now():%Y-%m-%d %H:%M:%S} ===")

    if sudah_berjalan():
        print("JARVIS sudah berjalan.")
        return

    from versi import VERSI
    if sys.platform == "win32" and not TERINSTAL:
        os.system("")  # aktifkan warna ANSI di terminal Windows
    print("\033[96m" + r"""
       _   _    ____  __     __ ___  ____
      | | / \  |  _ \ \ \   / /|_ _|/ ___|
   _  | |/ _ \ | |_) | \ \ / /  | | \___ \
  | |_| / ___ \|  _ <   \ V /   | |  ___) |
   \___/_/   \_\_| \_\   \_/   |___||____/
""" + f"  versi {VERSI}\033[0m")

    app, ui = None, TanpaHUD()
    if not args.tanpa_hud:
        try:
            from hud import buat_hud
            app, ui = buat_hud()
        except Exception as e:
            print(f"(!) Tampilan hologram tidak tersedia ({e}). Lanjut tanpa HUD.")

    siapkan_kredensial(app)
    otak = Otak()
    otak.saat_tool = ui.protokol
    suara = Suara(aktif=not args.bisu)
    telinga = None
    if not args.teks:
        try:
            telinga = Telinga()
        except Exception as e:
            print(f"(!) Mikrofon tidak bisa dipakai ({e}). Beralih ke mode ketik.")
            ui.notifikasi("JARVIS", "Mikrofon tidak ditemukan. Klik kanan ikon JARVIS → Ketik perintah.")

    pembaru = mulai_pembaru(app, ui) if (TERINSTAL or args.cek_update) else None

    if app is not None:
        from PySide6.QtWidgets import QInputDialog

        def ketik():
            teks, ok = QInputDialog.getText(None, "JARVIS", "Ketik perintah untuk JARVIS:")
            if ok and teks.strip():
                antrian_ketik.put(teks.strip())

        def ganti_kunci():
            if minta_api_key(app):
                otak.client = anthropic.Anthropic()

        def cek_update():
            if pembaru:
                pembaru.cek_sekarang()
                ui.notifikasi("JARVIS", "Memeriksa update...")
            else:
                ui.notifikasi("JARVIS", "Update otomatis hanya aktif pada versi yang diinstal.")

        ui.tambah_menu("Ketik perintah...", ketik)
        ui.tambah_menu("Ganti API key...", ganti_kunci)
        ui.tambah_menu("Cek update sekarang", cek_update)
        ui.tambah_menu(f"Tentang (versi {VERSI})",
                       lambda: ui.notifikasi("J.A.R.V.I.S.", f"Versi {VERSI}\nData: {FOLDER_DATA}"))

    def jalankan():
        try:
            loop_asisten(args, otak, suara, telinga, ui)
        except Exception as e:
            print(f"(!) Terjadi kesalahan: {e}")
        finally:
            ui.keluar()

    if app is None:
        jalankan()
        return

    import signal
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C tetap bisa mematikan
    threading.Thread(target=jalankan, daemon=True).start()
    app.exec()  # Qt (tampilan) harus berjalan di thread utama


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nJARVIS dimatikan.")
