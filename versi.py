# File ini diperbarui otomatis oleh rilis.py — jangan diedit manual kecuali REPO_GITHUB.
VERSI = "1.1.0"

# Repositori GitHub tempat file update diterbitkan (format "pemilik/nama-repo").
# Kosongkan untuk mematikan update otomatis.
REPO_GITHUB = "AdhenTech/jarvis"


def url_update() -> str:
    if not REPO_GITHUB:
        return ""
    return f"https://github.com/{REPO_GITHUB}/releases/latest/download/latest.json"
