"""Works out which days a medicine is for, with plain rules, not AI.

Most medicines are for every day. Some are not: methotrexate is usually once a week, and taking it
daily can kill. So wording recognised here as something other than every day gives a DayRule. If it is
recognised but the days can't be worked out, the rule is `unclear` and no reminder is set. Wording that
isn't recognised still counts as every day, and some is misread ("1 mon" as Monday), which is why
reminders are switched off by default (settings_store.reminders_on).
"""
import re
import unicodedata
from datetime import date, timedelta
from typing import List, NamedTuple, Optional, Set, Tuple

CODES = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")  # in the order of date.weekday()
NAMES = {
    "en-IN": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
    "hi-IN": ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"),
}

UNKNOWN_DAYS = "This may not be an every-day medicine, and we can't tell which days to take it."
IN_THE_NOTES = "The notes may mean this isn't for every day. Ask which days to take it."
CHECK_DAYS = "Check which days to take it"


class DayRule(NamedTuple):
    """Every so many days, or on named days of the week. `unclear` holds the reason when neither is certain."""

    every: int = 0
    weekdays: Tuple[int, ...] = ()
    unclear: str = ""

    def label(self, language: str = "en-IN") -> str:
        hindi = language == "hi-IN"
        if self.unclear:
            return CHECK_DAYS
        if self.weekdays:
            names = [NAMES["hi-IN" if hindi else "en-IN"][day] for day in self.weekdays]
            joined = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {'और' if hindi else 'and'} {names[-1]}"
            return f"केवल {joined} को" if hindi else f"Only on {joined}"
        if self.every == 7:
            return "हफ्ते में एक बार, रोज़ नहीं" if hindi else "Once a week, not every day"
        if self.every == 2:
            return "एक दिन छोड़कर, रोज़ नहीं" if hindi else "Every other day, not every day"
        if self.every % 7 == 0:
            weeks = self.every // 7
            return f"हर {weeks} हफ्ते में एक बार, रोज़ नहीं" if hindi else f"Once every {weeks} weeks, not every day"
        return f"हर {self.every} दिन में एक बार, रोज़ नहीं" if hindi else f"Once every {self.every} days, not every day"

    def rrule(self) -> str:
        if self.weekdays:
            return f"FREQ=WEEKLY;BYDAY={','.join(CODES[day] for day in self.weekdays)}"
        if self.every % 7 == 0:
            return "FREQ=WEEKLY" if self.every == 7 else f"FREQ=WEEKLY;INTERVAL={self.every // 7}"
        return f"FREQ=DAILY;INTERVAL={self.every}"

    def first(self, start: date) -> date:
        """The first day to take it, on or after the start date."""
        if not self.weekdays:
            return start
        return next(day for day in (start + timedelta(days=n) for n in range(7)) if day.weekday() in self.weekdays)

    def count(self, start: date, days: int) -> int:
        """How many of these days fall inside a course of this many days."""
        if not self.weekdays:
            return len(range(0, days, self.every))
        return sum((start + timedelta(days=n)).weekday() in self.weekdays for n in range(days))


NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10, "once": 1, "twice": 2, "thrice": 3,
    "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "tenth": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "ek": 1, "do": 2, "teen": 3, "char": 4,
}
N = r"(\d+|one|two|three|four|five|six|seven|ten|एक|दो|तीन|चार|पांच|पाँच)"
HINDI_N = r"(\d+|एक|दो|तीन|चार|पांच|पाँच|ek|do|teen|char)"
WEEK = r"(?:week|wk)"
HINDI_WEEK = r"(?:हफ्ते|हफ्ता|सप्ताह|\bhaft[ea]y?\b|\bhapt[ea]\b|\bsaptah\b)"
HINDI_MONTH = r"(?:महीने|महीना|माह|\bmahin[ea]\b)"
HINDI_IN = r"(?:में|मे|\bme(?:in|n)?\b|\bmai?n\b)?"
HINDI_EVERY = r"(?:हर|प्रति|\bhar\b)"

# Each pattern is taken out of the text once read, so what is left can be searched for anything missed.
COUNT_A_WEEK = tuple(re.compile(pattern) for pattern in (
    rf"\b(once|twice|thrice)\s*(?:in|per|/|every|each)?\s*(?:a|one|the)?\s*{WEEK}(?:ly)?\b",
    rf"\bweekly\s*(once|twice|thrice|\d+(?=\s*(?:times?|x)\b))(?:\s*(?:times?|x)\b)?",
    rf"\b{N}\s*(?:(?:x|times?|days?)\s*(?:in|per|/|every|each)?\s*(?:a|one)?|/|per|a)\s*{WEEK}(?:ly)?\b",
    rf"{HINDI_WEEK}\s*{HINDI_IN}\s*{HINDI_N}\s*(?:बार|दिन|\bba+r\b|\bdin\b)",
))
EVERY_WEEKS = re.compile(rf"\b(?:once\s*)?(?:(?:every|each|q)|(?<=once)\s*in)\s*{N}\s*(?:weeks?|wks?|w)\b")
EVERY_DAYS = tuple(re.compile(pattern) for pattern in (
    rf"\b(?:once\s*)?(?:(?:every|each|q)|(?<=once)\s*in)\s*{N}\s*(?:days?|d)\b",
    r"\bevery\s*(\d+|second|third|fourth|fifth|sixth|seventh|tenth)(?:st|nd|rd|th)?\s*day\b",
    # "15 days once", but not the "5 days once" inside "x 5 days once a day".
    rf"(?<!x )(?<!for )\b{N}\s*days?\s*once\b(?!\s*(?:a|per|in|every|/|daily))",
    rf"(?<![a-z\d]){HINDI_N}\s*(?:दिन|\bdin\b)\s*{HINDI_IN}\s*(?:एक|1|\bek\b)\s*(?:बार|\bba+r\b)",
    rf"{HINDI_EVERY}\s*{HINDI_N}\s*(?:दिन|\bdin\b)(?:\s*{HINDI_IN}\s*(?:एक|ek)\s*(?:बार|\bba+r\b))?",
))
EVERY_HOURS = re.compile(r"\b(?:every|q|once\s*in)\s*(\d+)\s*(?:hours?|hrs?|hourly|h)\b")
ALTERNATE = re.compile(
    r"\balt(?:ernate|ernative)?\.?\s*(?:days?|nights?|mornings?)\b|\b(?:eod|qod)\b|\bevery\s*other\s*(?:day|night|morning)\b"
    r"|एक\s*दिन\s*छोड\S*(?:\s*(?:कर|के))?|\bek\s*din\s*chh?o[dr]\w*(?:\s*(?:kar|ke))?|हर\s*दूसरे\s*दिन|\bhar\s*d[ou]+sre\s*din\b"
)
FORTNIGHT = re.compile(r"\bfortnightly\b|\b(?:every|once\s*(?:in|every|per)?\s*a?)\s*fortnight\b")
WEEKLY = re.compile(rf"\b(?:weekly|wkly)\b|\b(?:every|each)\s*{WEEK}\b|\bq1?w\b|\bqwk\b|साप्ताहिक|{HINDI_EVERY}\s*{HINDI_WEEK}")
# Said clearly, but not something a reminder can be set for.
NO_REMINDER = re.compile(
    rf"\bbi[\s-]?(?:weekly|monthly)\b|\bsemi[\s-]?weekly\b|\b(?:[2-9]|1[0-2])[\s-]*weekly\b"
    rf"|\bmonthly\b|\b(?:once|twice|{N}\s*times?)\s*(?:in|per|/|every)?\s*(?:a|one)?\s*month\b|\b(?:every|each)\s*{N}?\s*months?\b"
    rf"|{HINDI_MONTH}\s*{HINDI_IN}\s*{HINDI_N}\s*(?:बार|\bba+r\b)|{HINDI_EVERY}\s*{HINDI_MONTH}"
)

WEEKDAY_WORDS = (
    ("mon", "सोमवार", "somva+r"), ("tue(?:s)?", "मंगलवार", "mangalva+r"), ("wed(?:nes)?", "बुधवार", "budhva+r"),
    ("thu(?:rs?)?", "गुरुवार|गुरूवार|बृहस्पतिवार|वीरवार", "guruva+r|veerva+r"), ("fri", "शुक्रवार", "shukrava+r"),
    ("sat(?:ur)?", "शनिवार", "shaniva+r"), ("sun", "रविवार|इतवार", "raviva+r|itva+r|itwa+r"),
)
# In a note, "sun" is more likely sunlight, so there only the whole word "Sunday" counts.
WHOLE_DAY = tuple(re.compile(rf"\b{en}days?\b|{hi}|\b(?:{roman})\b") for en, hi, roman in WEEKDAY_WORDS)
SHORT_DAY = tuple(re.compile(rf"\b{en}(?:days?|s)?\b|{hi}|\b(?:{roman})\b") for en, hi, roman in WEEKDAY_WORDS)
MWF = re.compile(r"\bm\s*[/,]?\s*w\s*[/,]?\s*f\b")
ANY_DAY = r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*"
DAY_RANGE = re.compile(rf"\b{ANY_DAY}\s*(?:-|–|—|to|through|thru|till|until)\s*{ANY_DAY}\b")
START_DAY = re.compile(rf"\b(?:from|start(?:ing|s)?(?:\s*(?:on|from))?|since|next|till|until|by|before|after)\s*{ANY_DAY}\b")

NOT_DAILY = re.compile(r"\b(?:not|never)\s*(?:every\s*day|everyday|daily)\b|(?:रोज|हर\s*दिन)\s*नही\S*|\broz(?:ana)?\s*nahi\w*")
DAILY = re.compile(
    r"\bdaily\b|\bevery\s*day\b|\beach\s*day\b|\bevery\s*(?:morning|afternoon|evening|night)\b|\broz(?:ana)?\b"
    r"|रोज|प्रतिदिन|हर\s*(?:दिन|सुबह|शाम|रात|दोपहर)"
)
EXCEPT = re.compile(r"\b(?:except|excluding|skip|omit|other\s*than|off|gap)\b|\bnot\s*on\b|\bno\s*dose\b|छोड")
THEN = re.compile(r"\bthen\b|\bfollowed\s*by\b|\bafter\s*that\b|\bbut\s*not\b")
# How long a course lasts, which says nothing about how often.
LENGTH = re.compile(
    rf"(?<!in )(?<!after )(?<![a-z\d])(?:\d+\s*(?:-|to)\s*)?(?:{HINDI_N}|one|two|three|four|five|six|seven|eight|nine|ten|fourteen|fifteen|twenty|thirty)"
    rf"\s*(?:days?|d|weeks?|wks?|w|months?|fortnights?|{HINDI_WEEK}|{HINDI_MONTH})(?![a-z0-9])"
    r"|\bfor\s*(?:a|the)\s*(?:day|week|month|fortnight)\b"
)
A_DAY = re.compile(r"(?:\b(?:a|the|per|every|each|times?|x)|/)\s*day\b|\beveryday\b")
# Any of these left over means something about the days was written and not understood.
ABOUT_WEEKS = r"week|\bwk|month|altern|fortnight"
MISSED = re.compile(
    rf"{ABOUT_WEEKS}|\balt\b|\bother\b|हफ्त|सप्ताह|महीन|माह|\bhaft|\bmahin|\bad\b|\ba/d\b|\bow\b"
    r"|\bdays?\b|\bd\s?\d+\b|\b\d+(?:st|nd|rd|th)\b|\bt\s*[/,]?\s*t?h?\s*[/,]?\s*s\b|\bstat\b|\bsingle\b|dialysis"
)
ABOUT_A_VISIT = re.compile(r"\b(?:review|follow|visit|come|check|monitor|measure|test|consult|appointment)")


def _without_visits(text: str) -> str:
    """Leaves out the parts about a review or a test, such as "check BP weekly"."""
    return " ; ".join(part for part in re.split(r"[.;,\n।]", text or "") if not ABOUT_A_VISIT.search(part.lower()))


def _plain(text: str) -> str:
    """Lower case, one digit script, E.O.D. as eod, and Hindi without the dot that is often left off."""
    text = "".join(str(unicodedata.digit(char)) if char.isdigit() and not char.isascii() else char for char in text or "")
    text = unicodedata.normalize("NFD", text.lower()).replace("\u093c", "")
    return re.sub(r"(?<=[a-z])\.(?=[a-z]|\b)", "", re.sub(r"\b(?:[a-z]\.){2,}", lambda match: match.group().replace(".", ""), text))


def _number(word: str) -> int:
    return int(word) if word.isdigit() else NUMBERS[word]


class _Found:
    """What one piece of text says about days, and what is left of it once that is taken out."""

    def __init__(self, text: str, short_days: bool):
        self.every: Set[int] = set()
        self.a_week: Set[int] = set()
        self.weekdays: Set[int] = set()
        self.unclear = False
        self.text = NOT_DAILY.sub(" ", _plain(text))
        for pattern in COUNT_A_WEEK:
            self.a_week.update(_number(match) for match in self._take(pattern))
        self.every.update(_number(match) * 7 for match in self._take(EVERY_WEEKS))
        for pattern in EVERY_DAYS:
            self.every.update(_number(match) for match in self._take(pattern))
        for hours in map(int, self._take(EVERY_HOURS)):
            if hours > 24 and hours % 24:
                self.unclear = True
            self.every.add(hours // 24)
        if self._take(ALTERNATE):
            self.every.add(2)
        if self._take(FORTNIGHT):
            self.every.add(14)
        if self._take(NO_REMINDER):
            self.unclear = True
        if self._take(WEEKLY):
            self.every.add(7)
        if 1 in self.a_week:
            self.a_week.discard(1)
            self.every.add(7)
        self.a_week.discard(7)
        self.every -= {0, 1}  # every day after all
        if self._take(DAY_RANGE):
            self.unclear = True
        self.start_day = bool(self._take(START_DAY))
        if short_days and self._take(MWF):
            self.weekdays.update((0, 2, 4))
        for day, pattern in enumerate(SHORT_DAY if short_days else WHOLE_DAY):
            if self._take(pattern):
                self.weekdays.add(day)

    def _take(self, pattern: "re.Pattern") -> List[str]:
        found = [next((group for group in match.groups() if group), match.group()) for match in pattern.finditer(self.text)]
        self.text = pattern.sub(" ", self.text)
        return found

    @property
    def any(self) -> bool:
        return bool(self.every or self.a_week or self.weekdays or self.unclear)

    def missed(self) -> bool:
        return bool(EXCEPT.search(self.text) or MISSED.search(A_DAY.sub(" ", LENGTH.sub(" ", self.text))))

    def rule(self) -> Optional[DayRule]:
        if not self.any:
            return None
        if self.unclear or DAILY.search(self.text) or EXCEPT.search(self.text) or THEN.search(self.text):
            return DayRule(unclear=UNKNOWN_DAYS)
        if self.weekdays:
            days = tuple(sorted(self.weekdays))
            counts = self.a_week | {1 if every == 7 else 0 for every in self.every}
            return DayRule(weekdays=days) if counts <= {len(days)} else DayRule(unclear=UNKNOWN_DAYS)
        if len(self.every) == 1 and not self.a_week:
            return DayRule(every=next(iter(self.every)))
        return DayRule(unclear=UNKNOWN_DAYS)


def day_rule(name: str, dose: str, frequency: str, day_pattern: str, duration: str, notes: str) -> Optional[DayRule]:
    """Which days a medicine is for, or None for every day.

    The notes can complete what the other fields say. On their own they might be about a test or a
    visit, so then the medicine is left for the pharmacist and not scheduled either way.
    """
    written = " ; ".join((dose, frequency, day_pattern, _without_visits(duration)))
    found = _Found(written, short_days=True)
    if found.start_day or found.missed():
        return DayRule(unclear=UNKNOWN_DAYS)
    if re.search(ABOUT_WEEKS, name, re.IGNORECASE):  # "Folitrax 15 weekly"
        found = _Found(f"{written} ; {name}", short_days=True)
    in_notes = _Found(_without_visits(notes), short_days=False)
    if not found.any:
        return DayRule(unclear=IN_THE_NOTES) if in_notes.any else None
    found.every |= in_notes.every
    found.a_week |= in_notes.a_week
    found.weekdays |= in_notes.weekdays
    found.unclear = found.unclear or in_notes.unclear
    found.text += f" ; {in_notes.text}"
    return found.rule()


def for_medicine(medicine) -> Optional[DayRule]:
    return day_rule(*(getattr(medicine, key).value for key in ("name", "dose", "frequency", "day_pattern", "duration", "notes")))


def course_text(duration: str) -> str:
    """The duration without how often, so "every 2 weeks" isn't read as a two-week course."""
    return _Found(duration, short_days=True).text


def with_days(decoded: Optional[str], rule: Optional[DayRule]) -> Optional[str]:
    """Puts the days first in decoded directions, and drops "Once a day", which would contradict them."""
    if rule is None:
        return decoded
    return ". ".join([rule.label(), *(part for part in (decoded or "").split(". ") if part and part != "Once a day")])


def sentence_agrees(sentence: str, rule: Optional[DayRule]) -> bool:
    """Whether a sentence written by the AI gives the same days as the prescription."""
    said = _Found(sentence, short_days=False).rule()
    if rule is None or said is None:
        return rule is said
    if rule.unclear or said.unclear:
        return False
    return said == rule or (said.every == 7 and len(rule.weekdays) == 1)
