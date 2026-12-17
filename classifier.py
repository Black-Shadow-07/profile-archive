"""Keyword-based category suggestions for profiles and pages.

Each category has a list of words (Bangla and English). A profile's name, details,
screenshot text and post links are checked against them. The program only SUGGESTS;
a category is added to a profile only after the user ticks it on the Classify page.

Edit the lists below to change the rules. Keep the category names exactly as they
are in the Categories table, otherwise the suggestion is skipped.
"""
import re

CATEGORY_KEYWORDS = {
    "চট্টগ্রাম শহর": [
        "চট্টগ্রাম নগর", "নগরীর", "চট্টগ্রাম শহর", "চকবাজার", "আগ্রাবাদ", "কোতোয়ালি", "পাহাড়তলী",
        "chattogram city", "chittagong city", "ctg city", "agrabad", "chawkbazar",
    ],
    "পার্বত্য চট্টগ্রাম (সিএইচটি / পাহাড়)": [
        "পার্বত্য", "পাহাড়", "সিএইচটি", "বান্দরবান", "রাঙামাটি", "খাগড়াছড়ি",
        "chittagong hill tracts", "hill tracts", "cht", "bandarban", "rangamati", "khagrachhari", "hill",
    ],
    "রাজনীতি": [
        "নির্বাচন", "ভোট", "সংসদ", "প্রধানমন্ত্রী", "মন্ত্রী", "রাজনৈতিক",
        "election", "politic", "minister", "parliament", "vote",
    ],
    "ঢাকা শহর": [
        "ঢাকা", "রাজধানী", "গুলশান", "মিরপুর", "ধানমন্ডি", "মতিঝিল", "উত্তরা", "dhaka",
    ],
    "অপরাধ ও সহিংসতা": [
        "খুন", "হত্যা", "ধর্ষণ", "ছিনতাই", "ডাকাতি", "গুলি", "মারামারি", "সন্ত্রাস",
        "murder", "killed", "rape", "robbery", "stabbed",
    ],
    "প্রশাসন ও আইন-শৃঙ্খলা": [
        "পুলিশ", "র‍্যাব", "প্রশাসন", "আদালত", "গ্রেফতার", "আইন-শৃঙ্খলা",
        "police", "court", "arrest", "rab",
    ],
    "দুর্নীতি": [
        "দুর্নীতি", "ঘুষ", "অনিয়ম", "লুটপাট", "corruption", "bribe",
    ],
    "প্রতারণা ও আর্থিক ইস্যু": [
        "প্রতারণা", "প্রতারক", "প্রতারিত", "বিকাশ", "নগদ", "লোন", "scam", "fraud",
    ],
    "গুজব বা ভুয়া তথ্য": [
        "গুজব", "ভুয়া", "মিথ্যা", "বিভ্রান্ত", "fake news", "rumor", "rumour", "hoax", "misinformation",
    ],
    "ধর্ম ও সম্প্রদায়": [
        "ধর্ম", "মসজিদ", "মন্দির", "গির্জা", "বৌদ্ধ", "হিন্দু", "মুসলিম", "খ্রিস্টান",
        "religion", "mosque", "temple", "church",
    ],
    "অর্থনীতি ও ব্যবসা": [
        "ব্যবসা", "বাজার", "দাম বাড়", "অর্থনীতি", "শেয়ার", "business", "market", "economy", "price",
    ],
    "অন্যান্য": [],
}

_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")


def normalize(text):
    text = _INVISIBLE.sub("", text or "").lower()
    return re.sub(r"\s+", " ", text).strip()


def _matches(word, text):
    """ASCII words must match whole words (so 'rape' is not found in 'trapeze').
    Bangla words are matched as parts of the text, because Bangla vowel signs break word boundaries."""
    w = normalize(word)
    if not w:
        return False
    if w.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", text) is not None
    return w in text


def classify(text):
    """Return [(category, number of distinct hits, [matched words])], best first."""
    t = normalize(text)
    if not t:
        return []
    out = []
    for cat, words in CATEGORY_KEYWORDS.items():
        hits = []
        for w in words:
            if _matches(w, t) and w not in hits:
                hits.append(w)
        if hits:
            out.append((cat, len(hits), hits))
    out.sort(key=lambda r: -r[1])
    return out
