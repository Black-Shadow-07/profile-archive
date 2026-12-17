r"""TEST DATA ONLY. Adds or removes sample entries whose names start with TEST.

Run from the Profile_Archive-V2 folder:
  venv\Scripts\python make_test_data.py           adds 60 sample entries
  venv\Scripts\python make_test_data.py --remove  removes every TEST entry
"""
import sys
from datetime import datetime

import db

PREFIX = "TEST"


def add(n=60):
    db.init_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db.Tx() as t:
        for i in range(1, n + 1):
            ptype = "Page" if i % 3 == 0 else "Profile"
            mobile = ("0170000%04d" % i) if i % 2 else None
            email = ("test%d@example.com" % i) if i % 4 == 0 else None
            serial = t.insert(
                "INSERT INTO Profiles (ProfType, IDName, IDLink, OtherDetails, Mobile, Email, AddedOn) "
                "VALUES (?,?,?,?,?,?,?)",
                [ptype, "%s %03d sample" % (PREFIX, i), "https://example.com/test/%d" % i,
                 "Sample details %d" % i, mobile, email, now])
            for k in range(1 + i % 3):
                t.execute("INSERT INTO PostLinks (ProfileSerial, PostUrl) VALUES (?,?)",
                          [serial, "https://example.com/post/%d/%d" % (i, k + 1)])
    print("Added %d TEST entries." % n)


def remove():
    db.init_db()
    rows = db.query("SELECT [Serial] FROM Profiles WHERE IDName LIKE ?", [PREFIX + "%"])
    with db.Tx() as t:
        for r in rows:
            t.execute("DELETE FROM PostLinks WHERE ProfileSerial = ?", [r["serial"]])
            t.execute("DELETE FROM Screenshots WHERE ProfileSerial = ?", [r["serial"]])
            t.execute("DELETE FROM ProfileCategories WHERE ProfileSerial = ?", [r["serial"]])
            t.execute("DELETE FROM ShotText WHERE ProfileSerial = ?", [r["serial"]])
            t.execute("DELETE FROM Profiles WHERE [Serial] = ?", [r["serial"]])
    print("Removed %d TEST entries." % len(rows))


if __name__ == "__main__":
    remove() if "--remove" in sys.argv else add()
