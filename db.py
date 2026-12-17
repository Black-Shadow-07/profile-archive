"""Database layer for Profile Archive V2 (Microsoft Access through pyodbc).

Tables: Profiles, Screenshots, PostLinks, Users.
The field layout matches the first version, so the structure is kept.
"""
import os

import config

ACCESS_DDL = {
    "Profiles": (
        "CREATE TABLE Profiles ("
        "[Serial] COUNTER PRIMARY KEY, ProfType TEXT(20), IDName TEXT(255), IDLink MEMO, "
        "ProfilePicture TEXT(255), CoverPhoto TEXT(255), OtherDetails MEMO, "
        "Mobile TEXT(50), Email TEXT(255), AddedOn TEXT(30))"
    ),
    "Screenshots": (
        "CREATE TABLE Screenshots ("
        "ShotID COUNTER PRIMARY KEY, ProfileSerial LONG, FileName TEXT(255))"
    ),
    "PostLinks": (
        "CREATE TABLE PostLinks ("
        "LinkID COUNTER PRIMARY KEY, ProfileSerial LONG, PostUrl MEMO)"
    ),
    "Users": (
        "CREATE TABLE Users ("
        "UserID COUNTER PRIMARY KEY, Username TEXT(100), PasswordHash MEMO, "
        "Role TEXT(20), CreatedOn TEXT(30))"
    ),
    "Categories": (
        "CREATE TABLE Categories ("
        "CatID COUNTER PRIMARY KEY, CatName TEXT(100))"
    ),
    "ShotText": (
        "CREATE TABLE ShotText ("
        "ShotID LONG PRIMARY KEY, ProfileSerial LONG, TextBody MEMO, Status TEXT(10), UpdatedOn TEXT(30))"
    ),
    "ProfileCategories": (
        "CREATE TABLE ProfileCategories ("
        "PCID COUNTER PRIMARY KEY, ProfileSerial LONG, CatID LONG)"
    ),
}

# Starting categories, written only when the Categories table is first created.
DEFAULT_CATEGORIES = [
    "চট্টগ্রাম শহর",
    "পার্বত্য চট্টগ্রাম (সিএইচটি / পাহাড়)",
    "রাজনীতি",
    "ঢাকা শহর",
    "অপরাধ ও সহিংসতা",
    "প্রশাসন ও আইন-শৃঙ্খলা",
    "দুর্নীতি",
    "প্রতারণা ও আর্থিক ইস্যু",
    "গুজব বা ভুয়া তথ্য",
    "ধর্ম ও সম্প্রদায়",
    "অর্থনীতি ও ব্যবসা",
    "অন্যান্য",
]


def connect():
    import pyodbc
    conn_str = "DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ=%s;" % config.DB_PATH
    return pyodbc.connect(conn_str, autocommit=False)


def _create_access_file():
    """Create an empty .accdb file with ADOX (needs pywin32 and the Access Database Engine)."""
    import win32com.client
    cat = win32com.client.Dispatch("ADOX.Catalog")
    cat.Create("Provider=Microsoft.ACE.OLEDB.12.0;Data Source=%s;" % config.DB_PATH)
    cat.ActiveConnection.Close()


def init_db():
    """Create the database file and any missing tables. Safe to run on every start."""
    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
    if not os.path.exists(config.DB_PATH):
        try:
            _create_access_file()
        except Exception as exc:
            raise SystemExit(
                "Could not create the database file (%s).\n"
                "Open MS Access, create a blank database and save it as:\n  %s\n"
                "then start the program again." % (exc, config.DB_PATH))
    con = connect()
    try:
        cur = con.cursor()
        existing = {r.table_name.lower() for r in cur.tables(tableType="TABLE")}
        created = []
        for name, sql in ACCESS_DDL.items():
            if name.lower() not in existing:
                cur.execute(sql)
                created.append(name)
        if "Categories" in created:
            for cname in DEFAULT_CATEGORIES:
                cur.execute("INSERT INTO Categories (CatName) VALUES (?)", [cname])
        con.commit()
    finally:
        con.close()


def query(sql, params=()):
    """Run a SELECT and return a list of dicts with lower-case keys."""
    con = connect()
    try:
        cur = con.cursor()
        cur.execute(sql, params)
        cols = [c[0].lower() for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        con.close()


class Tx:
    """Several statements that succeed or fail together."""

    def __enter__(self):
        self.con = connect()
        self.cur = self.con.cursor()
        return self

    def execute(self, sql, params=()):
        self.cur.execute(sql, params)

    def insert(self, sql, params=()):
        """Run an INSERT and return the new AutoNumber."""
        self.cur.execute(sql, params)
        self.cur.execute("SELECT @@IDENTITY")
        return int(self.cur.fetchone()[0])

    def __exit__(self, et, ev, tb):
        try:
            if et:
                self.con.rollback()
            else:
                self.con.commit()
        finally:
            self.con.close()
