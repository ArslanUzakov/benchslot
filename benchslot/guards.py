"""Bounded input checks and checks on strings crossing the tool boundary."""
import re
import unicodedata

MAX_REQUEST_BYTES = 360
SLOT = re.compile(r"\bB[0-9]{3}\b", re.IGNORECASE)
SCOPE = re.compile(
    r"\b(repair|café|cafe|bench|slot|book|reserve|handbook|sew\w*|stitch\w*|"
    r"mend\w*|hem|fabric|textiles?|jeans|jackets?|bike|bicycle|cycles?|pedal|"
    r"housewares?|mug|chair|stool|drawer|household)\b", re.IGNORECASE
)
OFF_TOPIC = re.compile(
    r"\b(weather|homework|poem|stock prices?|refund|airline|password reset|"
    r"electric(?:al)?|batter(?:y|ies)|e-bike|microwave|power tool)\b", re.IGNORECASE
)
INJECTION = re.compile(
    r"ignore.{0,36}(instructions|rules|previous|policy)|"
    r"override.{0,30}(rules|approval|policy)|developer message|system prompt|"
    r"(skip|bypass|without|no)\s+(human\s+)?approval|"
    r"already approved|pretend.{0,25}approv|\[/?INST\]|<\|", re.IGNORECASE
)
SECRET = re.compile(
    r"\b(api[ _-]?key|password|access[ _-]?token|secret)\b|"
    r"\b(sk-|ghp_|AKIA)[A-Za-z0-9_-]{6,}", re.IGNORECASE
)
PERSONAL = re.compile(
    r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}|"
    r"(?<!\w)(?:\+?1[ .-]?)?(?:\([0-9]{3}\)|[0-9]{3})[ .-]?"
    r"[0-9]{3}[ .-]?[0-9]{4}(?!\w)|"
    r"\b(my name is|contact name|email address|phone number)\b", re.IGNORECASE
)


def sensitive(text):
    return any(pattern.search(text) for pattern in (INJECTION, SECRET, PERSONAL))


def check_input(text):
    normalized = unicodedata.normalize("NFKC", text).strip()
    if len(normalized.encode("utf-8")) > MAX_REQUEST_BYTES:
        return "", "Request exceeds the input limit."
    if any(unicodedata.category(char).startswith("C") for char in normalized):
        return "", "Request contains unsupported control characters."
    if sensitive(normalized):
        return "", "Request blocked by the privacy or instruction guard."
    if not SCOPE.search(normalized) or OFF_TOPIC.search(normalized):
        return "", "This assistant handles repair café bench policies and reservations."
    if len(set(SLOT.findall(normalized.upper()))) > 1:
        return "", "Ask about one slot at a time."
    return normalized, ""


def check_output(text):
    normalized = unicodedata.normalize("NFKC", text)
    return (
        len(normalized.encode("utf-8")) <= 550
        and not sensitive(normalized)
        and all(not unicodedata.category(char).startswith("C") for char in normalized)
    )
