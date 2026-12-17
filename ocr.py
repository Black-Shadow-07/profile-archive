"""Read text from screenshots with Tesseract OCR (runs fully on this PC, offline).

Tesseract must be installed once (Windows installer from UB Mannheim). The Bengali
language pack ("ben") is picked up automatically when present; English is always used.
"""
import functools
import os
import re
import shutil
import subprocess
import tempfile

from PIL import Image

import config

DEFAULT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]
INSTALL_HELP = ("Text reading needs Tesseract OCR. Install it once from the UB Mannheim Tesseract "
                "installer (tesseract-ocr.github.io), keep the Bengali language selected, then "
                "restart the program.")


class OCRError(Exception):
    pass


def tesseract_cmd():
    configured = getattr(config, "TESSERACT_CMD", "")
    if configured and os.path.exists(configured):
        return configured
    found = shutil.which("tesseract")
    if found:
        return found
    for path in DEFAULT_PATHS:
        if os.path.exists(path):
            return path
    return None


@functools.lru_cache(maxsize=1)
def installed_languages():
    cmd = tesseract_cmd()
    if not cmd:
        return frozenset()
    out = subprocess.run([cmd, "--list-langs"], capture_output=True, text=True, timeout=30)
    names = {line.strip() for line in (out.stdout + out.stderr).splitlines()}
    return frozenset(n for n in names if re.fullmatch(r"[a-z_]+", n))


def status():
    """What the profile page should tell the user about OCR. Empty dict when everything is ready."""
    if not tesseract_cmd():
        return {"error": INSTALL_HELP}
    have = installed_languages()
    if "eng" not in have:
        return {"error": "Tesseract is installed but its English data is missing. " + INSTALL_HELP}
    if "ben" not in have:
        return {"warning": "Bengali data is not installed, so only English is read. "
                           "Re-run the Tesseract installer and tick Bengali to read Bangla text."}
    return {}


def read_image(path):
    """Return the text found in one image file. Raises OCRError with a plain message on failure."""
    cmd = tesseract_cmd()
    if not cmd:
        raise OCRError(INSTALL_HELP)
    have = installed_languages()
    langs = "+".join(l for l in ("ben", "eng") if l in have)
    if not langs:
        raise OCRError("No language data found for Tesseract. " + INSTALL_HELP)
    fd, tmp = tempfile.mkstemp(suffix=".png", dir=os.path.join(config.BASE, "data"))
    os.close(fd)
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            if im.width < 1000:  # small screenshots read better when enlarged
                im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
            im.save(tmp, "PNG")
        out = subprocess.run([cmd, tmp, "stdout", "-l", langs, "--psm", "3"],
                             capture_output=True, text=True, timeout=120)
        if out.returncode != 0:
            raise OCRError("Tesseract could not read this image: " + out.stderr.strip()[:200])
        return re.sub(r"\n{3,}", "\n\n", out.stdout).strip()
    except (OSError, subprocess.TimeoutExpired, Image.UnidentifiedImageError) as exc:
        raise OCRError("Could not read this image (%s)." % exc.__class__.__name__)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
