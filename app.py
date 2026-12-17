"""Profile Archive V2 - web application (Flask)."""
import hmac
import os
import re
import secrets
import time
from datetime import datetime
from functools import wraps

import io
import uuid

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_file, send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import classifier
import config
import finder
import db
import ocr
import report

os.makedirs(os.path.join(config.BASE, "data"), exist_ok=True)
os.makedirs(config.UPLOAD_DIR, exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024

# The session key is created once and kept in the data folder.
_key_file = os.path.join(config.BASE, "data", "secret.key")
if not os.path.exists(_key_file):
    with open(_key_file, "w") as f:
        f.write(secrets.token_hex(32))
with open(_key_file) as f:
    app.secret_key = f.read().strip()

db.init_db()  # create the database file and tables on every start, if missing

USERNAME_RE = re.compile(r"[A-Za-z0-9_.-]{3,50}")
_failures = {}  # ip -> list of failure times (kept in memory)


# ---------- helpers ----------
def has_users():
    return bool(db.query("SELECT UserID FROM Users"))


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals.update(csrf_token=csrf_token, current_user=lambda: g.user)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def is_locked(ip):
    now = time.time()
    window = config.LOCKOUT_MINUTES * 60
    recent = [t for t in _failures.get(ip, []) if now - t < window]
    _failures[ip] = recent
    return len(recent) >= config.MAX_LOGIN_FAILURES


# ---------- request hooks ----------
@app.before_request
def load_user():
    g.user = None
    uid = session.get("uid")
    if uid:
        # Log out after a period with no activity.
        now = time.time()
        last = session.get("last_seen", now)
        if now - last > config.SESSION_TIMEOUT_MINUTES * 60:
            session.clear()
            flash("You were logged out after %d minutes of inactivity. Please log in again." % config.SESSION_TIMEOUT_MINUTES)
            return None
        session["last_seen"] = now
        rows = db.query("SELECT UserID, Username, Role FROM Users WHERE UserID = ?", [uid])
        if rows:
            g.user = {"id": rows[0]["userid"], "username": rows[0]["username"], "role": rows[0]["role"]}
        else:
            session.clear()


@app.before_request
def first_run_guard():
    # Until an admin exists, every page sends the user to the setup page.
    if request.endpoint in ("setup", "static"):
        return None
    if not has_users():
        return redirect(url_for("setup"))
    return None


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
            abort(400, "Invalid form token. Reload the page and try again.")


@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------- first run: create the admin ----------
@app.route("/setup", methods=["GET", "POST"])
def setup():
    if has_users():
        return redirect(url_for("login"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        if not USERNAME_RE.fullmatch(username):
            flash("Username must be 3-50 characters: letters, digits, dot, dash or underscore.")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.")
        elif password != confirm:
            flash("The two passwords do not match.")
        else:
            with db.Tx() as t:
                t.execute("INSERT INTO Users (Username, PasswordHash, Role, CreatedOn) VALUES (?,?,?,?)",
                          [username, generate_password_hash(password), "admin",
                           datetime.now().strftime("%Y-%m-%d %H:%M")])
            flash("Admin account created. Please log in.")
            return redirect(url_for("login"))
    return render_template("setup.html", username=request.form.get("username", "") if request.method == "POST" else "")


# ---------- login / logout ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("index"))
    if request.method == "POST":
        ip = request.remote_addr or "unknown"
        if is_locked(ip):
            flash("Too many failed attempts. Please wait a minute and try again.")
            return render_template("login.html")
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = next((u for u in db.query("SELECT UserID, Username, PasswordHash FROM Users")
                     if (u["username"] or "").lower() == username.lower()), None)
        if user and check_password_hash(user["passwordhash"], password):
            session.clear()
            session["uid"] = user["userid"]
            session["last_seen"] = time.time()
            _failures.pop(ip, None)
            return redirect(url_for("index"))
        _failures.setdefault(ip, []).append(time.time())
        flash("Wrong username or password.")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- pages (all behind login) ----------
def dashboard_numbers():
    def count(sql, params=()):
        rows = db.query(sql, params)
        return int(rows[0]["n"]) if rows else 0

    return {
        "profiles": count("SELECT COUNT(*) AS n FROM Profiles WHERE ProfType = ?", ["Profile"]),
        "pages": count("SELECT COUNT(*) AS n FROM Profiles WHERE ProfType = ?", ["Page"]),
        "screenshots": count("SELECT COUNT(*) AS n FROM Screenshots"),
        "links": count("SELECT COUNT(*) AS n FROM PostLinks"),
    }


@app.route("/")
@login_required
def index():
    recent = db.query("SELECT TOP 8 [Serial], ProfType, IDName, ProfilePicture, AddedOn "
                      "FROM Profiles ORDER BY [Serial] DESC")
    for r in recent:
        r["proftype"] = r["proftype"] or "Profile"
    return render_template("index.html", numbers=dashboard_numbers(), recent=recent)


# ---------- profiles: helpers ----------
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
TYPES = ("Profile", "Page")


def safe_url(value):
    value = (value or "").strip()
    return value if value.lower().startswith(("http://", "https://")) else ""


def parse_links(text):
    seen, out = set(), []
    for line in (text or "").splitlines():
        u = safe_url(line)
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out


def save_image(fs):
    """Save an uploaded image under a random name. Returns the file name or None."""
    if not fs or not fs.filename:
        return None
    ext = os.path.splitext(fs.filename)[1].lower()
    if ext not in ALLOWED_EXT:
        return None
    name = uuid.uuid4().hex + ext
    fs.save(os.path.join(config.UPLOAD_DIR, name))
    return name


def remove_file(name):
    if name:
        try:
            os.remove(os.path.join(config.UPLOAD_DIR, os.path.basename(name)))
        except OSError:
            pass


def read_form():
    ptype = request.form.get("proftype", "Profile")
    return dict(
        proftype=ptype if ptype in TYPES else "Profile",
        idname=request.form.get("idname", "").strip()[:255],
        idlink=safe_url(request.form.get("idlink")),
        details=request.form.get("details", "").strip(),
        mobile=request.form.get("mobile", "").strip()[:50],
        email=request.form.get("email", "").strip()[:255],
    )


def get_profile(serial):
    rows = db.query("SELECT * FROM Profiles WHERE [Serial] = ?", [serial])
    if not rows:
        abort(404)
    p = rows[0]
    p["proftype"] = p.get("proftype") or "Profile"
    p["shots"] = db.query("SELECT ShotID, FileName FROM Screenshots WHERE ProfileSerial = ? ORDER BY ShotID", [serial])
    p["links"] = db.query("SELECT LinkID, PostUrl FROM PostLinks WHERE ProfileSerial = ? ORDER BY LinkID", [serial])
    p["cats"] = db.query("SELECT c.CatID, c.CatName FROM ProfileCategories pc "
                         "INNER JOIN Categories c ON pc.CatID = c.CatID "
                         "WHERE pc.ProfileSerial = ? ORDER BY c.CatID", [serial])
    return p


# ---------- categories: helpers ----------
def all_categories():
    return db.query("SELECT CatID, CatName FROM Categories ORDER BY CatID")


app.jinja_env.globals.update(all_categories=all_categories)


def chosen_from_form():
    """Category ids ticked on the form, ignoring anything that is not a real category."""
    valid = {c["catid"] for c in all_categories()}
    picked = set()
    for x in request.form.getlist("categories"):
        if x.isdigit() and int(x) in valid:
            picked.add(int(x))
    return picked


def save_categories(t, serial, ids):
    t.execute("DELETE FROM ProfileCategories WHERE ProfileSerial=?", [serial])
    for cid in sorted(ids):
        t.execute("INSERT INTO ProfileCategories (ProfileSerial, CatID) VALUES (?,?)", [serial, cid])


def category_map():
    """{profile serial: [category names]} for every profile."""
    out = {}
    for r in db.query("SELECT pc.ProfileSerial, c.CatName FROM ProfileCategories pc "
                      "INNER JOIN Categories c ON pc.CatID = c.CatID ORDER BY c.CatID"):
        out.setdefault(r["profileserial"], []).append(r["catname"])
    return out


# ---------- profiles: pages ----------
@app.route("/media/<path:name>")
@login_required
def media(name):
    return send_from_directory(config.UPLOAD_DIR, os.path.basename(name))


@app.route("/add", methods=["GET", "POST"])
@login_required
def add():
    if request.method == "POST":
        f = read_form()
        if not f["idname"]:
            flash("ID Name is required.")
            return render_template("form.html", p=None, f=request.form, chosen=chosen_from_form())
        pic = save_image(request.files.get("profile_picture"))
        cover = save_image(request.files.get("cover_photo"))
        cats_sel = chosen_from_form()
        with db.Tx() as t:
            serial = t.insert(
                "INSERT INTO Profiles (ProfType, IDName, IDLink, ProfilePicture, CoverPhoto, OtherDetails, Mobile, Email, AddedOn) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                [f["proftype"], f["idname"], f["idlink"], pic or "", cover or "", f["details"], f["mobile"],
                 f["email"], datetime.now().strftime("%Y-%m-%d %H:%M")])
            for fs in request.files.getlist("screenshots"):
                name = save_image(fs)
                if name:
                    t.execute("INSERT INTO Screenshots (ProfileSerial, FileName) VALUES (?,?)", [serial, name])
            for u in parse_links(request.form.get("links")):
                t.execute("INSERT INTO PostLinks (ProfileSerial, PostUrl) VALUES (?,?)", [serial, u])
            save_categories(t, serial, cats_sel)
        flash("Saved.")
        return redirect(url_for("profile", serial=serial))
    return render_template("form.html", p=None, f={}, chosen=set())


@app.route("/edit/<int:serial>", methods=["GET", "POST"])
@login_required
def edit(serial):
    p = get_profile(serial)
    if request.method == "POST":
        f = read_form()
        if not f["idname"]:
            flash("ID Name is required.")
            return render_template("form.html", p=p, f=request.form, chosen=chosen_from_form())
        old_files = []
        pic, cover = p["profilepicture"] or "", p["coverphoto"] or ""
        new_pic = save_image(request.files.get("profile_picture"))
        if new_pic or request.form.get("remove_pic"):
            old_files.append(pic)
            pic = new_pic or ""
        new_cover = save_image(request.files.get("cover_photo"))
        if new_cover or request.form.get("remove_cover"):
            old_files.append(cover)
            cover = new_cover or ""
        remove_ids = {int(x) for x in request.form.getlist("remove_shot") if x.isdigit()}
        cats_sel = chosen_from_form()
        with db.Tx() as t:
            t.execute("UPDATE Profiles SET ProfType=?, IDName=?, IDLink=?, ProfilePicture=?, CoverPhoto=?, "
                      "OtherDetails=?, Mobile=?, Email=? WHERE [Serial]=?",
                      [f["proftype"], f["idname"], f["idlink"], pic, cover, f["details"], f["mobile"], f["email"],
                       serial])
            for s_ in p["shots"]:
                if s_["shotid"] in remove_ids:
                    t.execute("DELETE FROM Screenshots WHERE ShotID=?", [s_["shotid"]])
                    t.execute("DELETE FROM ShotText WHERE ShotID=?", [s_["shotid"]])
                    old_files.append(s_["filename"])
            for fs in request.files.getlist("screenshots"):
                name = save_image(fs)
                if name:
                    t.execute("INSERT INTO Screenshots (ProfileSerial, FileName) VALUES (?,?)", [serial, name])
            t.execute("DELETE FROM PostLinks WHERE ProfileSerial=?", [serial])
            for u in parse_links(request.form.get("links")):
                t.execute("INSERT INTO PostLinks (ProfileSerial, PostUrl) VALUES (?,?)", [serial, u])
            save_categories(t, serial, cats_sel)
        for name in old_files:
            remove_file(name)
        flash("Saved.")
        return redirect(url_for("profile", serial=serial))
    return render_template("form.html", p=p, f={}, chosen={c["catid"] for c in p["cats"]})


@app.route("/profile/<int:serial>")
@login_required
def profile(serial):
    texts = {r["shotid"]: r for r in db.query(
        "SELECT ShotID, TextBody, Status FROM ShotText WHERE ProfileSerial = ?", [serial])}
    return render_template("profile.html", p=get_profile(serial), texts=texts, ocr_status=ocr.status())


@app.route("/delete/<int:serial>", methods=["POST"])
@login_required
def delete(serial):
    p = get_profile(serial)
    with db.Tx() as t:
        t.execute("DELETE FROM Screenshots WHERE ProfileSerial=?", [serial])
        t.execute("DELETE FROM ShotText WHERE ProfileSerial=?", [serial])
        t.execute("DELETE FROM PostLinks WHERE ProfileSerial=?", [serial])
        t.execute("DELETE FROM ProfileCategories WHERE ProfileSerial=?", [serial])
        t.execute("DELETE FROM Profiles WHERE [Serial]=?", [serial])
    for name in [p["profilepicture"], p["coverphoto"]] + [x["filename"] for x in p["shots"]]:
        remove_file(name)
    flash("Deleted.")
    return redirect(url_for("index"))


# ---------- list: helpers ----------
SORTS = {
    "serial": lambda r, sc, lc: r["serial"],
    "type": lambda r, sc, lc: (r["proftype"] or "").lower(),
    "name": lambda r, sc, lc: (r["idname"] or "").lower(),
    "added": lambda r, sc, lc: r["addedon"] or "",
    "links": lambda r, sc, lc: lc.get(r["serial"], 0),
    "shots": lambda r, sc, lc: sc.get(r["serial"], 0),
}
PER_CHOICES = (10, 25, 50, 100)


def page_window(page, pages):
    """Page numbers to show, with None where a gap (...) goes."""
    nums = sorted({n for n in [1, pages] + list(range(page - 2, page + 3)) if 1 <= n <= pages})
    out, prev = [], 0
    for n in nums:
        if prev and n - prev > 1:
            out.append(None)
        out.append(n)
        prev = n
    return out


def matches(r, q):
    parts = [str(r["serial"]), r["proftype"], r["idname"], r["idlink"], r["otherdetails"], r["mobile"], r["email"]]
    return q in " ".join(x or "" for x in parts).lower()


def counts_by_profile():
    shots = {r["profileserial"]: r["n"] for r in db.query(
        "SELECT ProfileSerial, COUNT(*) AS n FROM Screenshots GROUP BY ProfileSerial")}
    links = {r["profileserial"]: r["n"] for r in db.query(
        "SELECT ProfileSerial, COUNT(*) AS n FROM PostLinks GROUP BY ProfileSerial")}
    return shots, links


@app.route("/list")
@login_required
def listing():
    q = request.args.get("q", "").strip()
    ptype = request.args.get("type", "")
    if ptype not in TYPES:
        ptype = ""
    per = request.args.get("per", 25, type=int)
    if per not in PER_CHOICES:
        per = 25
    sort = request.args.get("sort", "serial")
    if sort not in SORTS:
        sort = "serial"
    direction = "asc" if request.args.get("dir") == "asc" else "desc"
    view = "grid" if request.args.get("view") == "grid" else "table"
    page = max(1, request.args.get("page", 1, type=int))
    cat = request.args.get("cat", 0, type=int)
    if cat not in {c["catid"] for c in all_categories()}:
        cat = 0

    rows = db.query("SELECT [Serial], ProfType, IDName, IDLink, OtherDetails, Mobile, Email, AddedOn, ProfilePicture FROM Profiles")
    for r in rows:
        r["proftype"] = r["proftype"] or "Profile"
    if ptype:
        rows = [r for r in rows if r["proftype"] == ptype]
    if cat:
        in_cat = {r["profileserial"] for r in db.query(
            "SELECT ProfileSerial FROM ProfileCategories WHERE CatID = ?", [cat])}
        rows = [r for r in rows if r["serial"] in in_cat]
    if q:
        rows = [r for r in rows if matches(r, q.lower())]
    shot_counts, link_counts = counts_by_profile()
    rows.sort(key=lambda r: SORTS[sort](r, shot_counts, link_counts), reverse=(direction == "desc"))

    total = len(rows)
    pages = max(1, -(-total // per))
    page = min(page, pages)
    start = (page - 1) * per
    rows = rows[start:start + per]
    return render_template("list.html", rows=rows, q=q, ptype=ptype, cat=cat, cat_map=category_map(), per=per, sort=sort, view=view,
                           direction=direction, page=page, pages=pages, total=total,
                           first=start + 1 if total else 0, last=start + len(rows),
                           nums=page_window(page, pages), shot_counts=shot_counts, link_counts=link_counts)


# ---------- users (admin only) ----------
ROLES = ("admin", "editor")


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def check_new_password(password, confirm):
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if password != confirm:
        return "The two passwords do not match."
    return None


@app.route("/users")
@admin_required
def users():
    rows = db.query("SELECT UserID, Username, Role, CreatedOn FROM Users ORDER BY UserID")
    return render_template("users.html", rows=rows, roles=ROLES)


@app.route("/users/create", methods=["POST"])
@admin_required
def users_create():
    username = request.form.get("username", "").strip()
    role = request.form.get("role", "")
    password = request.form.get("password", "")
    confirm = request.form.get("confirm", "")
    error = None
    if not USERNAME_RE.fullmatch(username):
        error = "Username must be 3-50 characters: letters, digits, dot, dash or underscore."
    elif role not in ROLES:
        error = "Choose a valid role."
    else:
        error = check_new_password(password, confirm)
    if not error and db.query("SELECT UserID FROM Users WHERE Username = ?", [username]):
        error = "This username already exists."
    if error:
        flash(error)
    else:
        with db.Tx() as t:
            t.execute("INSERT INTO Users (Username, PasswordHash, Role, CreatedOn) VALUES (?,?,?,?)",
                      [username, generate_password_hash(password), role,
                       datetime.now().strftime("%Y-%m-%d %H:%M")])
        flash("User \"%s\" created." % username)
    return redirect(url_for("users"))


@app.route("/users/<int:uid>/password", methods=["POST"])
@admin_required
def users_password(uid):
    target = db.query("SELECT UserID, Username FROM Users WHERE UserID = ?", [uid])
    if not target:
        abort(404)
    error = check_new_password(request.form.get("password", ""), request.form.get("confirm", ""))
    if error:
        flash(error)
    else:
        with db.Tx() as t:
            t.execute("UPDATE Users SET PasswordHash = ? WHERE UserID = ?",
                      [generate_password_hash(request.form.get("password", "")), uid])
        flash("Password changed for \"%s\"." % target[0]["username"])
    return redirect(url_for("users"))


@app.route("/users/<int:uid>/delete", methods=["POST"])
@admin_required
def users_delete(uid):
    target = db.query("SELECT UserID, Username, Role FROM Users WHERE UserID = ?", [uid])
    if not target:
        abort(404)
    t_user = target[0]
    if uid == g.user["id"]:
        flash("You cannot delete the account you are logged in with.")
    elif t_user["role"] == "admin" and len(db.query("SELECT UserID FROM Users WHERE Role = ?", ["admin"])) <= 1:
        flash("At least one admin must remain.")
    else:
        with db.Tx() as t:
            t.execute("DELETE FROM Users WHERE UserID = ?", [uid])
        flash("User \"%s\" deleted." % t_user["username"])
    return redirect(url_for("users"))


# ---------- categories ----------
@app.route("/categories")
@login_required
def categories():
    rows = all_categories()
    counts = {r["catid"]: r["n"] for r in db.query(
        "SELECT CatID, COUNT(*) AS n FROM ProfileCategories GROUP BY CatID")}
    return render_template("categories.html", rows=rows, counts=counts)


@app.route("/categories/add", methods=["POST"])
@login_required
def categories_add():
    name = request.form.get("name", "").strip()
    if not name or len(name) > 100:
        flash("Category name must be 1-100 characters.")
    elif any(c["catname"] == name for c in all_categories()):
        flash("This category already exists.")
    else:
        with db.Tx() as t:
            t.execute("INSERT INTO Categories (CatName) VALUES (?)", [name])
        flash("Category \"%s\" added." % name)
    return redirect(url_for("categories"))


@app.route("/categories/<int:cid>/delete", methods=["POST"])
@admin_required
def categories_delete(cid):
    target = db.query("SELECT CatID, CatName FROM Categories WHERE CatID = ?", [cid])
    if not target:
        abort(404)
    with db.Tx() as t:
        t.execute("DELETE FROM ProfileCategories WHERE CatID = ?", [cid])
        t.execute("DELETE FROM Categories WHERE CatID = ?", [cid])
    flash("Category \"%s\" deleted. Profiles keep their other categories." % target[0]["catname"])
    return redirect(url_for("categories"))


# ---------- screenshot text (OCR) ----------
@app.route("/profile/<int:serial>/ocr", methods=["POST"])
@login_required
def profile_ocr(serial):
    p = get_profile(serial)
    have = {r["shotid"] for r in db.query("SELECT ShotID FROM ShotText WHERE ProfileSerial = ?", [serial])}
    todo = [s for s in p["shots"] if s["shotid"] not in have]
    if not todo:
        flash("Every screenshot already has text. Edit it below if needed.")
        return redirect(url_for("profile", serial=serial))
    try:
        found = [(s["shotid"], ocr.read_image(os.path.join(config.UPLOAD_DIR, s["filename"]))) for s in todo]
    except ocr.OCRError as exc:
        flash(str(exc))
        return redirect(url_for("profile", serial=serial))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db.Tx() as t:
        for shot_id, text in found:
            t.execute("INSERT INTO ShotText (ShotID, ProfileSerial, TextBody, Status, UpdatedOn) "
                      "VALUES (?,?,?,?,?)", [shot_id, serial, text, "ocr", now])
    flash("Text read from %d screenshot(s). Check it and correct anything wrong, then Save text." % len(found))
    return redirect(url_for("profile", serial=serial))


@app.route("/profile/<int:serial>/shottext", methods=["POST"])
@login_required
def profile_shottext(serial):
    p = get_profile(serial)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db.Tx() as t:
        for s_ in p["shots"]:
            key = "text_%d" % s_["shotid"]
            if key not in request.form:
                continue
            body = request.form.get(key, "").strip()
            t.execute("DELETE FROM ShotText WHERE ShotID=?", [s_["shotid"]])
            if body:
                t.execute("INSERT INTO ShotText (ShotID, ProfileSerial, TextBody, Status, UpdatedOn) "
                          "VALUES (?,?,?,?,?)", [s_["shotid"], serial, body, "edited", now])
    flash("Screenshot text saved.")
    return redirect(url_for("profile", serial=serial))


# ---------- classifier: suggestions only, the user ticks what to apply ----------
MAX_CLASSIFY_ROWS = 300


def profile_text_index():
    """{profile serial: all text we know about it} used by the classifier."""
    index = {}
    for r in db.query("SELECT [Serial], IDName, IDLink, OtherDetails FROM Profiles"):
        index.setdefault(r["serial"], []).extend([r["idname"] or "", r["idlink"] or "", r["otherdetails"] or ""])
    for r in db.query("SELECT ProfileSerial, TextBody FROM ShotText"):
        index.setdefault(r["profileserial"], []).append(r["textbody"] or "")
    for r in db.query("SELECT ProfileSerial, PostUrl FROM PostLinks"):
        index.setdefault(r["profileserial"], []).append(r["posturl"] or "")
    return {k: " \n ".join(v) for k, v in index.items()}


@app.route("/classify")
@login_required
def classify_page():
    cat = request.args.get("cat", 0, type=int)
    cats = all_categories()
    by_name = {c["catname"]: c["catid"] for c in cats}
    valid = {c["catid"] for c in cats}
    applied = {}
    for r in db.query("SELECT ProfileSerial, CatID FROM ProfileCategories"):
        applied.setdefault(r["profileserial"], set()).add(r["catid"])
    index = profile_text_index()
    rows = []
    for p in db.query("SELECT [Serial], ProfType, IDName FROM Profiles ORDER BY [Serial] DESC"):
        for catname, n, hits in classifier.classify(index.get(p["serial"], "")):
            cid = by_name.get(catname)
            if not cid or cid in applied.get(p["serial"], set()):
                continue
            if cat and cat != cid:
                continue
            rows.append({"serial": p["serial"], "idname": p["idname"], "proftype": p["proftype"] or "Profile",
                         "catid": cid, "catname": catname, "hits": hits[:5], "n": n})
    total = len(rows)
    rows = rows[:MAX_CLASSIFY_ROWS]
    return render_template("classify.html", rows=rows, total=total, cats=[c for c in cats if c["catid"] in valid],
                           cat=cat, keywords=classifier.CATEGORY_KEYWORDS)


@app.route("/classify/apply", methods=["POST"])
@login_required
def classify_apply():
    valid_cats = {c["catid"] for c in all_categories()}
    valid_serials = {r["serial"] for r in db.query("SELECT [Serial] FROM Profiles")}
    existing = {(r["profileserial"], r["catid"]) for r in db.query("SELECT ProfileSerial, CatID FROM ProfileCategories")}
    added = 0
    with db.Tx() as t:
        for item in request.form.getlist("pick"):
            parts = item.split(":")
            if len(parts) != 2 or not all(x.isdigit() for x in parts):
                continue
            s_, c_ = int(parts[0]), int(parts[1])
            if s_ in valid_serials and c_ in valid_cats and (s_, c_) not in existing:
                t.execute("INSERT INTO ProfileCategories (ProfileSerial, CatID) VALUES (?,?)", [s_, c_])
                existing.add((s_, c_))
                added += 1
    flash("%d category link(s) added." % added if added else "Nothing new was ticked.")
    return redirect(url_for("classify_page", cat=request.form.get("cat", type=int) or None))


# ---------- search across everything ----------
@app.route("/search")
@login_required
def search_page():
    q = request.args.get("q", "").strip()[:200]
    ptype = request.args.get("type", "")
    if ptype not in TYPES:
        ptype = ""
    cat = request.args.get("cat", 0, type=int)
    results, total = [], 0
    if q:
        results, total = finder.search(finder.load_profiles(db), q, ptype, cat)
    return render_template("search.html", q=q, ptype=ptype, cat=cat, results=results, total=total,
                           searched=bool(q))


# ---------- print view and PDF ----------
def _report_options():
    return (request.args.get("contact", "1") == "1", request.args.get("shots", "1") == "1")


@app.route("/profile/<int:serial>/print")
@login_required
def profile_print(serial):
    contact, shots = _report_options()
    return render_template("report_print.html", p=get_profile(serial), contact=contact, shots=shots)


@app.route("/profile/<int:serial>/pdf")
@login_required
def profile_pdf(serial):
    contact, shots = _report_options()
    try:
        data = report.build_pdf(get_profile(serial), include_contact=contact, include_shots=shots)
    except FileNotFoundError as e:
        flash(str(e))
        return redirect(url_for("profile", serial=serial))
    return send_file(io.BytesIO(data), mimetype="application/pdf", as_attachment=True,
                     download_name="profile-%d.pdf" % serial)


# ---------- reports (PDF by choosing a profile) ----------
@app.route("/reports")
@login_required
def reports():
    raw_q = request.args.get("q", "").strip()
    q = raw_q.lower()
    ptype = request.args.get("type", "")
    if ptype not in TYPES:
        ptype = ""
    rows = db.query("SELECT [Serial], ProfType, IDName, IDLink, OtherDetails, Mobile, Email "
                    "FROM Profiles ORDER BY [Serial] DESC")
    for r in rows:
        r["proftype"] = r["proftype"] or "Profile"
    if ptype:
        rows = [r for r in rows if r["proftype"] == ptype]
    if q:
        rows = [r for r in rows if matches(r, q)]
    return render_template("reports.html", rows=rows, q=raw_q, ptype=ptype)


@app.route("/reports/pdf")
@login_required
def reports_pdf():
    serial = request.args.get("serial", type=int)
    if not serial:
        flash("Choose a profile or page first.")
        return redirect(url_for("reports"))
    contact = "1" if request.args.get("contact") else "0"
    shots = "1" if request.args.get("shots") else "0"
    return redirect(url_for("profile_pdf", serial=serial, contact=contact, shots=shots))


if __name__ == "__main__":
    try:
        from waitress import serve
        print("Open http://%s:%s" % (config.HOST, config.PORT))
        serve(app, host=config.HOST, port=config.PORT)
    except ImportError:
        app.run(host=config.HOST, port=config.PORT)
