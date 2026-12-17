"""Search across every profile and page: name, phone, email, links, details,
screenshot text, post links and categories.

Several words must all be found (each word may be in a different field).
Bangla digits are read as normal digits, so ০১৬ and 016 both work.
Phone numbers match when 5 or more digits of the search appear in the number,
ignoring spaces, dashes and the +880 prefix.
"""
import re

import classifier

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
MAX_RESULTS = 300


def norm(text):
    return classifier.normalize((text or "").translate(BANGLA_DIGITS))


def digits_only(text):
    return re.sub(r"\D", "", (text or "").translate(BANGLA_DIGITS))


def snippet(text, pos, length):
    start = max(0, pos - 30)
    end = min(len(text), pos + length + 50)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


def is_phone_text(term):
    """A search made only of digits and phone symbols (+ space - ( ) .) with 5 or more digits."""
    return bool(re.fullmatch(r"[+\d\s().\-]+", term)) and len(digits_only(term)) >= 5


def phone_candidates(term):
    """Digit strings a phone number may be stored as: with 00 or a 0 trunk prefix, or without.
    '0014155550132', '+14155550132' and '14155550132' all give '14155550132'."""
    d = digits_only(term)
    options = {d, d.lstrip("0"), d[2:] if d.startswith("00") else d}
    return [x for x in options if len(x) >= 5]


def find_in(term, text):
    """(found, snippet) for one search word in one field.

    Phone searches (digits with optional +, spaces, dashes, brackets) match the digits of a
    stored number in any country format. Plain digit words that are too short match nothing
    here; a serial number is matched in search() instead.
    """
    t = norm(text)
    if not t:
        return False, ""
    if is_phone_text(term):
        dt = digits_only(text)
        if any(c in dt for c in phone_candidates(term)):
            return True, (text or "").strip()[:120]
        return False, ""
    if term.isdigit():
        return False, ""
    pos = t.find(term)
    if pos >= 0:
        return True, snippet(t, pos, len(term))
    return False, ""


def load_profiles(db):
    """One record per profile with its searchable fields."""
    cats = {}
    for r in db.query("SELECT pc.ProfileSerial, pc.CatID, c.CatName FROM ProfileCategories pc "
                      "INNER JOIN Categories c ON pc.CatID = c.CatID ORDER BY c.CatID"):
        cats.setdefault(r["profileserial"], []).append((r["catid"], r["catname"]))
    shots = {}
    for r in db.query("SELECT ProfileSerial, TextBody FROM ShotText"):
        shots.setdefault(r["profileserial"], []).append(r["textbody"] or "")
    links = {}
    for r in db.query("SELECT ProfileSerial, PostUrl FROM PostLinks ORDER BY LinkID"):
        links.setdefault(r["profileserial"], []).append(r["posturl"] or "")
    out = []
    for p in db.query("SELECT [Serial], ProfType, IDName, IDLink, OtherDetails, Mobile, Email "
                      "FROM Profiles ORDER BY [Serial] DESC"):
        s = p["serial"]
        c = cats.get(s, [])
        out.append({
            "serial": s,
            "proftype": p["proftype"] or "Profile",
            "idname": p["idname"] or "",
            "cat_ids": {cid for cid, _ in c},
            "fields": [
                ("নাম", p["idname"]),
                ("লিংক", p["idlink"]),
                ("মোবাইল", p["mobile"]),
                ("ইমেল", p["email"]),
                ("বিবরণ", p["otherdetails"]),
                ("স্ক্রিনশটের টেক্সট", "\n".join(shots.get(s, []))),
                ("পোস্ট লিংক", "\n".join(links.get(s, []))),
                ("ক্যাটাগরি", ", ".join(name for _, name in c)),
            ],
        })
    return out


def search(profiles, q, ptype="", cat_id=0):
    qn = norm(q)
    if not qn:
        return [], 0
    terms = [qn] if is_phone_text(qn) else [t for t in qn.split(" ") if t]
    results = []
    for p in profiles:
        if ptype and p["proftype"] != ptype:
            continue
        if cat_id and cat_id not in p["cat_ids"]:
            continue
        matches, ok = [], True
        for term in terms:
            found_here = []
            if term.isdigit() and term == str(p["serial"]):
                found_here.append(("সিরিয়াল", "#%d" % p["serial"]))
            for label, text in p["fields"]:
                hit, snip = find_in(term, text)
                if hit:
                    found_here.append((label, snip))
            if not found_here:
                ok = False
                break
            matches.extend(found_here)
        if ok:
            seen, unique = set(), []
            for label, snip in matches:
                if label not in seen:
                    seen.add(label)
                    unique.append((label, snip))
            results.append({"serial": p["serial"], "proftype": p["proftype"], "idname": p["idname"],
                            "matches": unique})
    return results[:MAX_RESULTS], len(results)
