"""Profile Archive V2 - settings.

No password is stored here. The admin ID and password are set by the user
on the first run, from the setup page.
"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))

# Database file (Microsoft Access). Created on first run if missing.
DB_PATH = os.path.join(BASE, "data", "archive.accdb")

# Folder for profile pictures, cover photos and post screenshots.
UPLOAD_DIR = os.path.join(BASE, "uploads")

# Server address. Use "0.0.0.0" to open the site from other devices on the network.
HOST = "127.0.0.1"
PORT = 5000

# Rows per page in the list and dashboard views.
PER_PAGE = 24

# Login protection: this many failed logins blocks the computer for this many minutes.
MAX_LOGIN_FAILURES = 20
LOCKOUT_MINUTES = 1

# Automatic logout after this many minutes with no activity.
SESSION_TIMEOUT_MINUTES = 30

# Largest upload allowed for one request, in megabytes.
MAX_UPLOAD_MB = 300

# Bangla font for the PDF report. The first path that exists is used.
# Nirmala UI comes with Windows. A downloaded Noto Sans Bengali .ttf can be
# placed in the data folder and added here instead.
PDF_FONT_PATHS = [
    r"C:\Windows\Fonts\Nirmala.ttf",
    r"C:\Windows\Fonts\NirmalaUI.ttf",
    os.path.join(BASE, "data", "NotoSansBengali-Regular.ttf"),
]

# Optional: full path to tesseract.exe if it is not found automatically.
TESSERACT_CMD = ""
