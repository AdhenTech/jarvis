"""Otak lokal JARVIS: AI gratis yang berjalan di laptop sendiri lewat Ollama (tanpa internet, tanpa biaya)."""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

OLLAMA = os.environ.get("JARVIS_OLLAMA", "http://127.0.0.1:11434")
MODEL_LOKAL = os.environ.get("JARVIS_MODEL_LOKAL", "qwen2.5:3b")  # ~2 GB, mendukung tool, paham Indonesia
TANPA_JENDELA = 0x08000000 if sys.platform == "win32" else 0

TOOL_SERAHKAN = {
    "name": "serahkan_ke_claude",
    "description": "Serahkan permintaan ke otak Claude yang lebih pintar. Pakai bila tugas butuh melihat atau "
                   "mengoperasikan layar (klik, mengetik di aplikasi), mencari info terbaru di internet, "
                   "menulis panjang, atau terlalu rumit untukmu.",
    "input_schema": {"type": "object", "properties": {"alasan": {"type": "string"}}, "required": ["alasan"]},
}


def _ringkas_skema(skema: dict) -> dict:
    """Buang deskripsi panjang di parameter (cukup nama + tipe) agar instruksi model kecil tetap pendek."""
    props = {k: {kk: vv for kk, vv in v.items() if kk in ("type", "enum")}
             for k, v in skema.get("properties", {}).items()}
    return {"type": "object", "properties": props, "required": skema.get("required", [])}


def _http(path: str, data: dict | None = None, timeout: float = 5):
    req = urllib.request.Request(OLLAMA + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=timeout)


def server_hidup() -> bool:
    try:
        with _http("/api/tags", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def model_terpasang() -> bool:
    try:
        with _http("/api/tags", timeout=3) as r:
            nama = [m["name"] for m in json.load(r).get("models", [])]
        return any(n == MODEL_LOKAL or n.startswith(MODEL_LOKAL + "-") for n in nama)
    except Exception:
        return False


def lokasi_ollama() -> str | None:
    kandidat = [shutil.which("ollama"),
                str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe")]
    return next((k for k in kandidat if k and Path(k).exists()), None)


def nyalakan_server(tunggu: float = 20) -> bool:
    """Jalankan `ollama serve` di latar belakang bila belum hidup."""
    if server_hidup():
        return True
    exe = lokasi_ollama()
    if not exe:
        return False
    subprocess.Popen([exe, "serve"], creationflags=TANPA_JENDELA,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    batas = time.time() + tunggu
    while time.time() < batas:
        if server_hidup():
            return True
        time.sleep(0.5)
    return False


def pasang_ollama() -> bool:
    """Pasang Ollama lewat winget (per-pengguna, tanpa hak admin)."""
    winget = shutil.which("winget")
    if not winget:
        return False
    subprocess.run([winget, "install", "-e", "--id", "Ollama.Ollama", "--silent", "--disable-interactivity",
                    "--accept-package-agreements", "--accept-source-agreements"],
                   creationflags=TANPA_JENDELA, capture_output=True, timeout=900)
    return lokasi_ollama() is not None


def unduh_model(laporan=lambda teks: None) -> bool:
    """Unduh model lokal (sekali saja). `laporan` menerima teks kemajuan, mis. '45%'."""
    terakhir = -10
    with _http("/api/pull", {"model": MODEL_LOKAL, "stream": True}, timeout=3600) as r:
        for baris in r:
            info = json.loads(baris or b"{}")
            if info.get("error"):
                raise RuntimeError(info["error"])
            if info.get("total") and info.get("completed"):
                persen = int(info["completed"] * 100 / info["total"])
                if persen >= terakhir + 10:
                    terakhir = persen
                    laporan(f"Mengunduh otak lokal {persen}%")
    return model_terpasang()


def panaskan():
    """Muat model ke memori lebih dulu supaya jawaban pertama tidak lambat."""
    try:
        with _http("/api/generate", {"model": MODEL_LOKAL, "keep_alive": "30m"}, timeout=120):
            pass
    except Exception:
        pass


# Deskripsi alat yang ringkas: model kecil lebih tepat memilih alat bila teksnya pendek dan jelas.
DESKRIPSI_RINGKAS = {
    "waktu_sekarang": "Jam, hari, dan tanggal sekarang.",
    "buka_aplikasi": "Buka aplikasi Windows (notepad, kalkulator, chrome, word, excel, spotify, explorer, dll).",
    "buka_website": "Buka situs web di browser.",
    "cari_di_browser": "Cari sesuatu di Google atau YouTube (putar lagu/video).",
    "info_sistem": "Info laptop: baterai, CPU, RAM, sisa disk.",
    "simpan_catatan": "Simpan catatan/pengingat.",
    "baca_catatan": "Baca catatan yang tersimpan.",
    "atur_volume": "Naikkan, turunkan, atau bisukan volume suara.",
    "kontrol_daya": "Kunci layar, matikan, restart, atau batalkan matikan laptop.",
    "jalankan_powershell": "Jalankan perintah PowerShell untuk tugas lain di laptop: file, folder, program, "
                           "pengaturan. Isi perintah, penjelasan singkat, dan berisiko=true bila mengubah/menghapus.",
    "serahkan_ke_claude": "Serahkan ke otak Claude bila tugas butuh layar, internet terbaru, atau terlalu rumit.",
}


class Serahkan(Exception):
    """Otak lokal meminta tugas ini dikerjakan Claude."""


class OtakLokal:
    MAKS_LANGKAH = 8

    def __init__(self, system: str, tools: list, jalankan):
        self.system = system
        # Format tool Claude -> format tool Ollama. Tool server (web_search) dan toolset layar dilewati.
        self.tools = [{"type": "function", "function": {
            "name": t["name"], "description": DESKRIPSI_RINGKAS.get(t["name"], t["description"]),
            "parameters": _ringkas_skema(t["input_schema"])}} for t in tools if "name" in t and "input_schema" in t]
        self.jalankan = jalankan  # fungsi(nama, input) -> str
        self.messages: list = []

    def _minta(self, messages: list, **opsi) -> dict:
        with _http("/api/chat", {
            "model": MODEL_LOKAL, "stream": False, "keep_alive": "60m",
            "messages": [{"role": "system", "content": self.system}] + messages,
            "tools": self.tools, "options": {"num_ctx": 4096, "temperature": 0.2, **opsi},
        }, timeout=300) as r:
            return json.load(r)["message"]

    def panaskan(self):
        """Proses instruksi + daftar alat sekali di awal, supaya perintah pertama pengguna cepat dijawab."""
        try:
            self._minta([{"role": "user", "content": "halo"}], num_predict=1)
        except Exception:
            pass

    def pikir(self, teks: str) -> str:
        self.messages = self.messages[-16:]  # model kecil: riwayat pendek agar cepat
        while self.messages and self.messages[0]["role"] != "user":
            self.messages.pop(0)
        awal = len(self.messages)
        self.messages.append({"role": "user", "content": teks})
        dicoba_ulang = False
        for _ in range(self.MAKS_LANGKAH):
            pesan = self._minta(self.messages)
            self.messages.append({k: v for k, v in pesan.items() if k in ("role", "content", "tool_calls")})
            panggilan = pesan.get("tool_calls") or []
            if not panggilan:
                jawaban = (pesan.get("content") or "").strip()
                if jawaban:
                    return jawaban
                if not dicoba_ulang:  # model kecil kadang diam: dorong sekali lagi
                    dicoba_ulang = True
                    self.messages.pop()
                    self.messages.append({"role": "user", "content": "Kerjakan permintaan tadi: panggil alat yang "
                                                                     "sesuai, atau jawab singkat."})
                    continue
                del self.messages[awal:]
                raise Serahkan("otak lokal tidak bisa menjawab")
            for p in panggilan:
                nama = p["function"]["name"]
                arg = p["function"].get("arguments") or {}
                if isinstance(arg, str):
                    try:
                        arg = json.loads(arg)
                    except json.JSONDecodeError:
                        arg = {}
                if nama == "serahkan_ke_claude":
                    del self.messages[awal:]
                    raise Serahkan(arg.get("alasan", ""))
                try:
                    hasil = self.jalankan(nama, arg)
                except Exception as e:
                    hasil = f"Error: {e}"
                self.messages.append({"role": "tool", "content": str(hasil)[:4000], "tool_name": nama})
        return "Maaf, tugas ini terlalu panjang untuk otak lokal saya."
