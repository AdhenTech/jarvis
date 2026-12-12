# J.A.R.V.I.S. — Asisten AI Pribadi

Asisten suara ala JARVIS di Iron Man, untuk Windows. Otaknya Claude (Anthropic).

## Yang bisa dilakukan
- Diajak ngobrol pakai suara (Bahasa Indonesia), menjawab dengan suara pria yang natural
- Membuka aplikasi: notepad, kalkulator, chrome, word, excel, spotify, vscode, dll.
- Membuka situs web, mencari di Google / YouTube
- Mencari info terbaru di internet sendiri (berita, cuaca, kurs, dll.)
- Melaporkan kondisi laptop: baterai, CPU, RAM, disk
- Menyimpan dan membacakan catatan / pengingat
- Mengatur volume, mengunci layar, mematikan / restart (dengan konfirmasi)

## Dua otak: lokal gratis + Claude hemat
JARVIS memakai dua otak supaya biayanya hampir nol:
- **Otak lokal (gratis selamanya):** model `qwen2.5:3b` yang berjalan di laptop Anda lewat
  [Ollama](https://ollama.com). Model ini menangani perintah sehari-hari: jam, membuka aplikasi dan situs,
  volume, baterai, catatan, perintah Windows sederhana. Tidak butuh internet atau saldo.
- **Otak Claude (Haiku 5.5, model Claude termurah):** hanya dipakai untuk tugas sulit, yaitu mengoperasikan
  layar, mencari info terbaru di internet, menulis atau menerjemahkan, dan tugas rumit. Satu perintah
  biasanya kurang dari Rp 10.
- **Saldo Claude habis?** JARVIS otomatis beralih ke otak lokal dan tetap bisa dipakai.
- **Mau 100% gratis?** Klik kanan ikon tray, lalu centang *Hemat: otak lokal saja*. Anda juga bisa
  mengosongkan API key saat diminta.

Saat pertama kali dibuka, JARVIS menawarkan pemasangan otak lokal: Ollama ditambah model sekitar 2 GB,
sekali saja. Di laptop tanpa kartu grafis, otak lokal butuh beberapa detik per jawaban.

## Mode kendali penuh
JARVIS bisa mengerjakan hampir apa pun di laptop yang Anda suruh, dengan dua cara:
- **Perintah Windows (PowerShell)**: mengelola file dan folder, membuka atau menutup program, mengubah
  pengaturan, memasang aplikasi lewat winget, melihat info jaringan, dan lain-lain.
- **Melihat dan mengoperasikan layar**: JARVIS mengambil screenshot, lalu menggerakkan mouse, mengklik,
  mengetik, menekan tombol, dan menggulir. Cara ini dipakai untuk aplikasi yang harus dioperasikan lewat
  tampilannya. Hologram tidak ikut tertangkap screenshot, jadi tidak mengganggu penglihatan JARVIS.

Contoh: *"Jarvis, buat folder Tugas di Desktop dan pindahkan semua PDF ke sana"*, *"Jarvis, buka Word
dan ketik surat izin sakit"*, *"Jarvis, nyalakan mode gelap"*, *"Jarvis, tutup semua jendela Chrome"*.

**Pengaman:**
- Perintah berbahaya (menghapus, menimpa, memindahkan, mematikan program, menginstal, mengubah
  registry atau pengaturan, mengunduh skrip) selalu memunculkan **dialog izin**. JARVIS hanya
  menjalankannya kalau Anda klik *Izinkan*. Kalau tidak dijawab dalam 2 menit, dianggap ditolak.
- Sebelum menghapus, mengirim pesan, atau membeli sesuatu lewat layar, JARVIS diminta bertanya dulu.
- JARVIS tidak akan mengetik kata sandi atau nomor kartu. Itu tetap Anda yang mengetik.
- **Rem darurat:** geser mouse ke **pojok kiri atas layar**, atau klik kanan ikon tray → *Hentikan aksi*.
- JARVIS berjalan sebagai pengguna biasa, bukan admin. Tugas yang butuh hak admin akan memunculkan
  jendela UAC Windows untuk Anda setujui sendiri.
- Mode ini bisa dimatikan kapan saja: klik kanan ikon tray → hilangkan centang *Mode kendali penuh*.

Tugas lewat layar memakai lebih banyak token, karena setiap screenshot ikut dikirim. Satu tugas
bertahap bisa memakan sekitar $0,05–0,50, tergantung panjangnya.

## Tampilan hologram (HUD)
Saat Anda memanggil "Jarvis", muncul hologram transparan di atas layar. Hologram ini tidak menghalangi
klik, jadi Anda tetap bisa memakai aplikasi di bawahnya:
- Reaktor bercahaya di tengah dengan cincin berputar, sapuan radar, dan visualizer suara
- Warnanya berubah sesuai status: **biru** saat mendengar atau berbicara, **oranye** saat berpikir
- Panel kiri: jam, tanggal, CPU, RAM, disk, baterai (merah bila kritis), dan log perintah
- Panel kanan: ucapan Anda dan jawaban JARVIS dengan efek mesin ketik
- Bunyi "ting" saat JARVIS terpanggil. Hologram memudar sendiri bila Anda diam beberapa detik.
- Setelah dipanggil sekali, Anda bisa langsung memberi perintah lanjutan tanpa menyebut "Jarvis" lagi
- Ikon JARVIS di system tray (pojok kanan bawah): klik kanan untuk Tampilkan / Sembunyikan / Matikan

Ingin melihat hologramnya tanpa mikrofon atau API? Klik dua kali **`lihat_hologram.bat`** untuk demo ±25 detik.

## Pasang sebagai software (disarankan)

1. Jalankan **`dist_installer\JARVIS-Setup-<versi>.exe`**, lalu klik Next sampai selesai.
   - Tidak butuh hak admin. JARVIS dipasang di `%LOCALAPPDATA%\Programs\JARVIS`.
   - Pilihan: ikon di Desktop, dan **jalankan otomatis saat Windows menyala**.
   - Setelah terpasang, JARVIS ada di Start Menu dan bisa di-uninstall dari *Settings → Apps*.
2. Saat pertama dibuka, JARVIS meminta **API key Claude** (dari console.anthropic.com → *API Keys*).
   Kunci disimpan di `%APPDATA%\JARVIS\config.json`. Untuk menggantinya: klik kanan ikon tray → *Ganti API key*.
   Kalau sudah login dengan `ant auth login`, kosongkan saja isiannya.
3. JARVIS berjalan di latar dengan ikon di system tray. Klik kanan ikon itu untuk:
   *Ketik perintah*, *Cek update sekarang*, *Tentang*, atau *Matikan JARVIS*.

Catatan, data, dan log (`jarvis.log`) tersimpan di `%APPDATA%\JARVIS`, jadi tidak hilang saat update.

### Update otomatis
JARVIS mengecek update saat dibuka dan setiap 6 jam. Kalau ada versi baru:
1. JARVIS mengunduh installer versi baru dari GitHub Releases.
2. Sidik jari SHA-256 dicocokkan, sehingga file rusak atau palsu tidak pernah dijalankan.
3. Installer memasang versi baru diam-diam, lalu JARVIS terbuka kembali sendiri.

**Cara menerbitkan update** (untuk Anda sebagai pembuat), dari folder ini:
```powershell
.venv\Scripts\python rilis.py 1.0.1 -c "Tambah fitur baru" --terbitkan
```
Perintah itu menaikkan versi, mengemas ulang aplikasi, membuat installer + `latest.json`,
lalu mengunggahnya ke repo GitHub yang tertulis di `versi.py` (`REPO_GITHUB`). Semua JARVIS
yang sudah terpasang akan memperbarui diri otomatis.
Tanpa `--terbitkan`, perintah itu hanya membuat installer di `dist_installer\`.

Yang dibutuhkan untuk membuat installer: Inno Setup (`winget install JRSoftware.InnoSetup`),
plus GitHub CLI yang sudah login (`gh auth login`) bila ingin menerbitkan.

## Menjalankan dari kode (untuk pengembangan)

1. **Hubungkan ke Claude.** Pilih salah satu:
   - Login lewat browser (paling mudah): pasang Anthropic CLI lalu jalankan `ant auth login`
     dengan akun Claude Console (console.anthropic.com — beda dengan akun claude.ai).
   - Atau buat API key di console.anthropic.com → *API Keys*, lalu simpan di Windows:
     ```powershell
     setx ANTHROPIC_API_KEY "sk-ant-...kunci-anda..."
     ```
     Tutup lalu buka lagi terminal setelah `setx`.

   Pemakaian API dikenakan biaya sesuai token (bayar per pemakaian di Console).

2. **Jalankan** dengan klik dua kali `jalankan_jarvis.bat`.
   Pertama kali akan memasang library yang dibutuhkan (butuh internet, beberapa menit).

## Cara pakai
- Ucapkan **"Jarvis, ..."** lalu perintah Anda, misalnya:
  - "Jarvis, jam berapa sekarang?"
  - "Jarvis, buka YouTube dan cari lagu Coldplay"
  - "Jarvis, berapa baterai laptop saya?"
  - "Jarvis, catat besok rapat jam 9"
  - "Jarvis, berita teknologi hari ini apa?"
- Ucapkan **"Jarvis, sampai jumpa"** untuk mematikan.

Pilihan lain (jalankan lewat terminal di folder ini):

| Perintah | Fungsi |
|---|---|
| `jalankan_jarvis.bat --teks` | Mode ketik, tanpa mikrofon |
| `jalankan_jarvis.bat --tanpa-wake-word` | Tidak perlu menyebut "Jarvis" setiap kali |
| `jalankan_jarvis.bat --bisu` | Jawaban hanya tulisan |
| `jalankan_jarvis.bat --tanpa-hud` | Tanpa tampilan hologram |

## Kustomisasi
- Ganti panggilan "Tuan": `setx JARVIS_NAMA "Bos"`
- Ganti suara (mis. suara wanita): `setx JARVIS_SUARA "id-ID-GadisNeural"`
  atau suara Inggris ala film: `en-GB-RyanNeural`
- Ganti warna hologram: edit `WARNA` di `hud.py` (mis. merah-emas `(255, 60, 40)`)
- Tambah aplikasi: edit kamus `APLIKASI` di `jarvis.py`
- Tambah kemampuan baru: tambahkan entri di `TOOLS` dan logikanya di `jalankan_tool()`

## Masalah umum
- **Mikrofon tidak terdeteksi** → cek *Settings → Privacy → Microphone*, izinkan aplikasi desktop.
- **Gagal install PyAudio** → jalankan `pip install pipwin` lalu `pipwin install pyaudio`,
  atau pakai `--teks` dulu.
- **"Kunci API belum diatur"** → klik kanan ikon tray → *Ganti API key* (versi terinstal),
  atau ulangi langkah 1 di bagian pengembangan.
- **JARVIS terinstal tidak merespons** → lihat log di `%APPDATA%\JARVIS\jarvis.log`.

## Mengatasi masalah

### JARVIS tidak mendengar saat dipanggil "Halo Jarvis"
- JARVIS otomatis memilih mikrofon yang benar-benar menangkap suara. Mikrofon virtual yang tidak
  tersambung (misalnya WO Mic) dan Stereo Mix dilewati.
- Klik kanan ikon tray → **Pilih mikrofon...** untuk memilih sendiri. Bicaralah saat daftar dibuka;
  mikrofon yang benar akan bertanda "ADA" sinyal.
- Kalau layar laptop ditutup (memakai monitor luar), mikrofon bawaan ikut tertutup. Pakai headset,
  mikrofon USB, atau buka layar laptopnya.
- Mikrofon kini mendengar terus-menerus tanpa jeda. JARVIS juga mengenali ejaan mirip seperti
  "Jervis" atau "Travis".
