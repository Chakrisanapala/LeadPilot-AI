"""Deterministic Indian business text parsing & contact normalization helpers.

Used for:
1. Canonical email/phone normalization (deduplication & validation).
2. Deterministic offline mock extraction and cross-checks.
3. Normalizing currency/timeline expressions safely without guessing.
"""

from __future__ import annotations

import re

import phonenumbers

EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_CANDIDATE_PATTERN = re.compile(r"(?:\+91[\s\-]?|91[\s\-]?|0)?([6-9]\d{4}[\s\-]?\d{5})|\+\d{1,3}[\s\-]?\d{4,14}")

# Currency range & single amount patterns (supports Indian lakh/lac/L/k/hazar + USD/EUR/GBP)
_NUM = r"(\d+(?:\.\d+)?)"
_UNIT = r"(crore|cr|lakhs?|lacs?|l|hazar|hazaar|thousand|k|m)?"

UNIT_MULTIPLIERS = {
    "crore": 10_000_000.0,
    "cr": 10_000_000.0,
    "lakh": 100_000.0,
    "lakhs": 100_000.0,
    "lac": 100_000.0,
    "lacs": 100_000.0,
    "l": 100_000.0,
    "hazar": 1_000.0,
    "hazaar": 1_000.0,
    "thousand": 1_000.0,
    "k": 1_000.0,
    "m": 1_000_000.0,
}

# Patterns that should NOT be treated as budgets (e.g., "10k followers", "500 users")
NON_BUDGET_SUFFIX_RE = re.compile(
    r"^\s*(?:users?|followers?|views?|likes?|subscribers?|customers?|employees?|people|students?|items?|products?|days?|weeks?|months?|years?|hrs?|hours?|mins?|minutes?|%|percent)\b",
    re.IGNORECASE,
)


def normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    cleaned = email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(cleaned):
        return None
    local, domain = cleaned.split("@", 1)
    # Canonicalize gmail dots and plus-aliasing only? Keep safe: strip whitespace/lowercase + gmail +tag
    if domain in {"gmail.com", "googlemail.com"}:
        local = local.split("+", 1)[0].replace(".", "")
        domain = "gmail.com"
    return f"{local}@{domain}"


def normalize_phone(phone: str | None, default_region: str = "IN") -> str | None:
    """Normalizes phone numbers into E.164 format using `phonenumbers`."""
    if not phone:
        return None
    raw = phone.strip()
    if not raw or len(re.sub(r"\D", "", raw)) < 7:
        return None
    try:
        parsed = phonenumbers.parse(raw, default_region)
        if phonenumbers.is_valid_number(parsed) or phonenumbers.is_possible_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.NumberParseException:
        pass
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    if 10 <= len(digits) <= 15:
        return f"+{digits}"
    return None


def extract_email_from_text(text: str) -> str | None:
    match = EMAIL_PATTERN.search(text or "")
    return normalize_email(match.group(0)) if match else None


def extract_phone_from_text(text: str) -> str | None:
    if not text:
        return None
    for match in PHONE_CANDIDATE_PATTERN.finditer(text):
        normalized = normalize_phone(match.group(0))
        if normalized:
            return normalized
    return None


def _detect_currency(snippet: str) -> str:
    s = snippet.lower()
    if "$" in s or "usd" in s or "dollar" in s:
        return "USD"
    if "€" in s or "eur" in s or "euro" in s:
        return "EUR"
    if "£" in s or "gbp" in s or "pound" in s:
        return "GBP"
    return "INR"


def parse_budget(text: str | None) -> tuple[float | None, float | None, str | None]:
    """Parses explicit budget amounts and ranges from English/Hinglish/Telugu text.

    Returns (budget_min, budget_max, currency). Never guesses unstated numbers.
    """
    if not text:
        return (None, None, None)

    lowered = text.lower()
    if any(
        phrase in lowered
        for phrase in [
            "no budget",
            "budget not decided",
            "budget not fixed",
            "inka fix cheyaledu",
            "fix cheyaledu",
            "budget TBD".lower(),
            "not sure about budget",
            "no money",
            "free",
        ]
    ) and not re.search(r"(?:₹|rs\.?|inr|\$|€|£)\s*\d|\d+\s*(?:lakh|lac|k\b|hazar)", lowered):
        return (None, None, None)

    # Check explicit range first: "1 to 2 lakh", "50k-80k", "INR 1,00,000 - 1,50,000", "$2k to $5k"
    range_re = re.compile(
        r"(?:(₹|rs\.?|inr|usd|\$|eur|€|gbp|£)\s*)?"
        r"(\d[\d,]*(?:\.\d+)?)\s*"
        r"(crore|cr|lakhs?|lacs?|l\b|hazar|hazaar|thousand|k\b|m\b)?"
        r"\s*(?:-|to|–|—)\s*"
        r"(?:(₹|rs\.?|inr|usd|\$|eur|€|gbp|£)\s*)?"
        r"(\d[\d,]*(?:\.\d+)?)\s*"
        r"(crore|cr|lakhs?|lacs?|l\b|hazar|hazaar|thousand|k\b|m\b)?",
        re.IGNORECASE,
    )
    for m in range_re.finditer(lowered):
        cur1, n1_s, u1, cur2, n2_s, u2 = m.groups()
        after = lowered[m.end() : m.end() + 20]
        if NON_BUDGET_SUFFIX_RE.match(after):
            continue
        # Require at least one currency marker or Indian/magnitude unit or "budget" nearby
        ctx = lowered[max(0, m.start() - 25) : m.end() + 25]
        if not (cur1 or cur2 or u1 or u2 or "budget" in ctx or "around" in ctx or "spend" in ctx):
            continue
        unit_right = (u2 or u1 or "").lower()
        unit_left = (u1 or u2 or "").lower()
        mult_l = UNIT_MULTIPLIERS.get(unit_left, 1.0)
        mult_r = UNIT_MULTIPLIERS.get(unit_right, 1.0)
        v1 = float(n1_s.replace(",", "")) * mult_l
        v2 = float(n2_s.replace(",", "")) * mult_r
        if v1 < 500 and v2 < 500 and not (cur1 or cur2):
            continue
        # Ignore absurdly huge ranges from spam phone numbers
        if max(v1, v2) > 500_000_000:
            continue
        lo, hi = (min(v1, v2), max(v1, v2))
        currency = _detect_currency(cur1 or cur2 or ctx)
        return (round(lo, 2), round(hi, 2), currency)

    # Single explicit budget value
    single_re = re.compile(
        r"(?:(₹|rs\.?|inr|usd|\$|eur|€|gbp|£)\s*)?"
        r"(\d[\d,]*(?:\.\d+)?)\s*"
        r"(crore|cr|lakhs?|lacs?|hazar|hazaar|thousand|k\b|l\b|m\b)?",
        re.IGNORECASE,
    )
    for m in single_re.finditer(lowered):
        cur, n_s, unit = m.groups()
        after = lowered[m.end() : m.end() + 20]
        if NON_BUDGET_SUFFIX_RE.match(after):
            continue
        before = lowered[max(0, m.start() - 30) : m.start()]
        ctx = lowered[max(0, m.start() - 30) : m.end() + 25]
        if not cur and not unit:
            if not any(w in before for w in ["budget", "around", "spend", "cost", "pay", "price", "rs", "inr"]):
                continue
        if unit and unit.lower() == "l" and not (cur or "budget" in ctx or "around" in ctx or "approx" in ctx or "lagbhag" in ctx):
            continue
        raw_num = float(n_s.replace(",", ""))
        mult = UNIT_MULTIPLIERS.get((unit or "").lower(), 1.0)
        val = raw_num * mult
        if val < 500 and _detect_currency(cur or ctx) == "INR":
            continue
        if val < 50 and _detect_currency(cur or ctx) in {"USD", "EUR", "GBP"}:
            continue
        if val > 500_000_000:
            continue
        currency = _detect_currency(cur or ctx)
        # Skip plain phone-like 10-digit numbers without currency
        if len(re.sub(r"\D", "", n_s)) >= 10 and not cur and not unit:
            continue
        return (round(val, 2), round(val, 2), currency)

    return (None, None, None)


def parse_timeline_days(text: str | None) -> int | None:
    """Extracts conservative integer timeline in days from English/Hinglish/Telugu text."""
    if not text:
        return None
    t = text.lower()
    if any(p in t for p in ["no rush", "not urgent", "no timeline", "sometime later", "just exploring", "next year"]):
        return None

    word_nums = {
        "one": 1,
        "a": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "oka": 1,
        "rendu": 2,
        "moodu": 3,
        "ek": 1,
        "do": 2,
        "teen": 3,
    }

    # Explicit numeric/word days
    m = re.search(r"\b(\d+|one|two|three|four|five|six|oka|rendu|moodu|ek|do|teen)\s*(?:days?|din|rojulu)\b", t)
    if m:
        raw = m.group(1)
        val = int(raw) if raw.isdigit() else word_nums.get(raw, 0)
        if 1 <= val <= 730:
            return val

    # Weeks
    m = re.search(r"\b(\d+|one|two|three|four|five|six|oka|rendu|moodu|ek|do|teen)\s*(?:weeks?|wks?|hafte|varalu|vaaram)\b", t)
    if m:
        raw = m.group(1)
        val = int(raw) if raw.isdigit() else word_nums.get(raw, 0)
        if 1 <= val <= 104:
            return val * 7

    # Months
    m = re.search(r"\b(\d+|one|two|three|four|five|six|oka|rendu|moodu|ek|do|teen)\s*(?:months?|mos?|mahine|mahina|nelalu|nela)\b", t)
    if m:
        raw = m.group(1)
        val = int(raw) if raw.isdigit() else word_nums.get(raw, 0)
        if 1 <= val <= 24:
            return val * 30

    if any(p in t for p in ["asap", "immediately", "urgent ga", "this week", "ee week", "right away", "tomorrow", "within a week"]):
        return 7
    if any(p in t for p in ["next week", "agla hafta", "vache week"]):
        return 10
    if any(p in t for p in ["month or two", "1-2 months", "1 to 2 months"]):
        return 45
    if any(p in t for p in ["next month", "agla mahina", "vache nela"]):
        return 30
    if "next quarter" in t or "this quarter" in t:
        return 90
    if "urgent" in t:
        return 14
    return None


def detect_language(text: str | None) -> str:
    """Simple heuristic language classifier across English, Hinglish, and Telugu-in-English."""
    if not text or not text.strip():
        return "en"
    t = text.lower()
    hinglish_markers = {
        "chahiye", "hai", "hain", "hum", "humein", "apni", "apna", "mera", "meri", "hoon",
        "main", "bhai", "karna", "karwana", "lagbhag", "banwana", "batao", "kitna", "paisa",
        "rupay", "hazar", "mahina", "mahine", "jaldi", "aur", "nahi", "kya", "aap", "bhejo", "baat", "karni", "liye", "mein", "se", "ko",
    }
    telugu_markers = {
        "maaku", "naku", "kavali", "undi", "unnadi", "nenu", "meeru", "cheyandi", "cheyyali",
        "cheyaledu", "inka", "oka", "rendu", "moodu", "matladudam", "call cheyandi", "entha",
        "avtundi", "chesi", "manchi", "ledu", "vache", "nela", "varam", "rojulu", "lo",
        "chala", "koncham", "daggara", "anni", "kudaa", "ga", "annayya", "andi",
    }
    words = set(re.findall(r"[a-z]+", t))
    h_hits = len(words & hinglish_markers)
    te_hits = len(words & telugu_markers)
    if "call cheyandi" in t or "urgent ga" in t or "fix cheyaledu" in t:
        te_hits += 2
    if te_hits >= 2 and h_hits >= 2:
        return "mixed"
    if te_hits >= 2:
        return "telugu_en"
    if h_hits >= 2:
        return "hinglish"
    if te_hits == 1 and h_hits == 0 and any(w in words for w in {"maaku", "naku", "kavali", "cheyandi", "cheyyali"}):
        return "telugu_en"
    if h_hits == 1 and te_hits == 0 and any(w in words for w in {"chahiye", "humein", "karwana", "banwana"}):
        return "hinglish"
    return "en"
