r"""PERFORMANCE CHECK. Times the main lookups on the real database (test data only).

Run from the Profile_Archive-V2 folder:
  venv\Scripts\python perf_check.py --make     adds 1000 TEST entries first, then times
  venv\Scripts\python perf_check.py            only times what is already in the database
  venv\Scripts\python make_test_data.py --remove   removes the TEST entries afterwards

Each line shows the median of 3 runs. Under 500 ms feels instant; over 2000 ms is slow.
"""
import statistics
import sys
import time

import make_test_data
import db
import app as A  # importing the app creates the database if it is missing
import classifier
import finder


def timed(label, fn, runs=3):
    times, out = [], None
    for _ in range(runs):
        t0 = time.perf_counter()
        out = fn()
        times.append((time.perf_counter() - t0) * 1000)
    print("%-42s %8.0f ms" % (label, statistics.median(times)))
    return out


def main():
    if "--make" in sys.argv:
        make_test_data.add(1000)
    total = db.query("SELECT COUNT(*) AS n FROM Profiles")[0]["n"]
    print("Profiles in database: %d\n" % total)
    if not total:
        print("No profiles yet. Run with --make first.")
        return
    serial = db.query("SELECT MAX([Serial]) AS n FROM Profiles")[0]["n"]

    timed("List: load all profiles", lambda: db.query(
        "SELECT [Serial], ProfType, IDName, IDLink, OtherDetails, Mobile, Email, AddedOn, ProfilePicture FROM Profiles"))
    timed("List: shot and link counts", A.counts_by_profile)
    timed("List: category names", A.category_map)
    timed("Search: one word", lambda: finder.search(finder.load_profiles(db), "sample"))
    timed("Search: two words", lambda: finder.search(finder.load_profiles(db), "sample details"))
    timed("Classify: all profiles", lambda: [classifier.classify(v) for v in A.profile_text_index().values()])
    timed("Profile page data (one profile)", lambda: A.get_profile(serial))
    print("\nLonger times are normal on the first run. Send these numbers back.")


if __name__ == "__main__":
    main()
