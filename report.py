"""PDF report for one profile, built with ReportLab."""
import io
import os
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate,
                                Spacer)

import config

FONT = "ArchiveFont"
PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
TEXT_W = PAGE_W - 2 * MARGIN


def register_font():
    """Register the Bangla font. Raises FileNotFoundError if none is found."""
    for path in config.PDF_FONT_PATHS:
        if os.path.exists(path):
            if FONT not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(FONT, path))
            return FONT
    raise FileNotFoundError(
        "PDF font not found. Install Nirmala UI or place a Bangla .ttf in the data folder.")


def _styles():
    base = dict(fontName=FONT, textColor=colors.HexColor("#111111"))
    return {
        "title": ParagraphStyle("title", fontSize=20, leading=26, spaceAfter=4, **base),
        "sub": ParagraphStyle("sub", fontSize=10, leading=14, textColor=colors.HexColor("#555555"), fontName=FONT),
        "h": ParagraphStyle("h", fontSize=12, leading=17, spaceBefore=12, spaceAfter=4, **base),
        "body": ParagraphStyle("body", fontSize=10.5, leading=16, **base),
        "item": ParagraphStyle("item", fontSize=9.5, leading=14, leftIndent=12, **base),
    }


def _image(path, max_w, max_h):
    """A flowable scaled to fit inside max_w x max_h points, or None if unreadable."""
    if not path or not os.path.exists(path):
        return None
    try:
        with PILImage.open(path) as im:
            w, h = im.size
        scale = min(max_w / w, max_h / h)
        return Image(path, width=w * scale, height=h * scale)
    except Exception:
        return None


def _link(url):
    """Escaped text; a clickable link only for http and https addresses."""
    url = (url or "").strip()
    text = escape(url)
    if url.lower().startswith(("http://", "https://")):
        return '<font color="#3084C5"><a href="%s">%s</a></font>' % (escape(url, {'"': "&quot;"}), text)
    return text


def _multiline(text):
    return escape(text or "").replace("\n", "<br/>")


def _footer(canv, doc):
    canv.saveState()
    canv.setFont(FONT, 8)
    canv.setFillColor(colors.HexColor("#777777"))
    canv.drawRightString(PAGE_W - MARGIN, 9 * mm, "%d" % canv.getPageNumber())
    canv.restoreState()


def build_pdf(p, include_contact=True, include_shots=True):
    """Return the PDF bytes for profile dict p (as from app.get_profile)."""
    register_font()
    st = _styles()
    upload = config.UPLOAD_DIR
    story = []

    # Header: picture (if any) beside the name
    head = []
    pic = _image(os.path.join(upload, p["profilepicture"]) if p.get("profilepicture") else None,
                 30 * mm, 30 * mm)
    if pic:
        head.append(pic)
    name_block = [
        Paragraph(escape("%s · #%s" % (p.get("proftype") or "Profile", p["serial"])), st["sub"]),
        Paragraph(escape(p.get("idname") or ""), st["title"]),
    ]
    if p.get("idlink"):
        name_block.append(Paragraph(_link(p["idlink"]), st["sub"]))
    story.append(_header_table(head, name_block))
    story.append(Spacer(1, 6 * mm))

    cover = _image(os.path.join(upload, p["coverphoto"]) if p.get("coverphoto") else None,
                   TEXT_W, 60 * mm)
    if cover:
        story.append(cover)

    if p.get("otherdetails"):
        story.append(Paragraph("Other details", st["h"]))
        story.append(Paragraph(_multiline(p["otherdetails"]), st["body"]))

    if include_contact and (p.get("mobile") or p.get("email")):
        story.append(Paragraph("Contact", st["h"]))
        if p.get("mobile"):
            story.append(Paragraph("Mobile: " + escape(p["mobile"]), st["body"]))
        if p.get("email"):
            story.append(Paragraph("Email: " + escape(p["email"]), st["body"]))

    links = p.get("links") or []
    story.append(Paragraph("Post links (%d)" % len(links), st["h"]))
    if links:
        for i, l in enumerate(links, 1):
            story.append(Paragraph("%d. %s" % (i, _link(l["posturl"])), st["item"]))
    else:
        story.append(Paragraph("None.", st["body"]))

    shots = p.get("shots") or []
    if include_shots and shots:
        story.append(Paragraph("Post screenshots (%d)" % len(shots), st["h"]))
        for s in shots:
            img = _image(os.path.join(upload, s["filename"]), TEXT_W, 200 * mm)
            if img:
                story.append(KeepTogether([img, Spacer(1, 6 * mm)]))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
                            topMargin=MARGIN, bottomMargin=16 * mm,
                            title="Profile #%s" % p["serial"], author="Profile Archive")
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def _header_table(left, right):
    from reportlab.platypus import Table, TableStyle
    cells = [left[0] if left else "", right]
    t = Table([cells], colWidths=[34 * mm, TEXT_W - 34 * mm] if left else [0, TEXT_W])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
    return t
