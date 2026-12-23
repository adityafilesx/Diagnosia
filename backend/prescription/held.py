"""What the Prescription Analyzer answers while medicine times and reminders are held for patient safety.

The rules that turn a prescription's words into days, times and lengths have known faults that can put
a medicine on the wrong days or miss doses. Until they are rebuilt from exact phrases a doctor has
approved, the switch in Settings starts off (settings_store.reminders_on) and the patient gets the
prescription's own words instead. The answers here are built from a list of fields that may leave the
server, never by deleting the ones that may not, so something new added to the full answer stays out.
"""
import re
import unicodedata
from typing import List

from backend.prescription.compare import MEDICINE_FIELDS
from backend.prescription.crosscheck import ENGLISH, HINDI

# Draft wording. A doctor and a Hindi speaker must approve it before real use.
MESSAGE = {
    "en-IN": (
        "Curai doesn't set medicine times or reminders for now. Take each medicine only the way your doctor explained. "
        "If you aren't sure, ask your doctor or pharmacist before the next dose. "
        "Don't stop or change a medicine because of this page."
    ),
    "hi-IN": (
        "Curai अभी दवाइयों का समय या रिमाइंडर तय नहीं करता। हर दवा सिर्फ़ वैसे ही लें जैसे आपके डॉक्टर ने समझाया है। "
        "कुछ साफ़ न हो तो अगली खुराक से पहले अपने डॉक्टर या फार्मासिस्ट से पूछें। "
        "इस पेज की वजह से कोई दवा बंद न करें और न ही बदलें।"
    ),
}

READING_KEYS = ("is_prescription", "follow_up_date", "doctor_notes", "names_checked", "read_twice", "differing_fields")
MEDICINE_KEYS = (*MEDICINE_FIELDS, "match", "confirmable", "differs", "only_in_one_reading")


def reading(result: dict) -> dict:
    """What was read, without the "that means" line worked out from it."""
    return {
        **{key: result[key] for key in READING_KEYS if key in result},
        "medicines": [{key: medicine[key] for key in MEDICINE_KEYS if key in medicine} for medicine in result["medicines"]],
    }


def explanation(medicines: list, entries: List[dict], language: str) -> dict:
    """Each confirmed medicine in the prescription's own words, with what the AI says it is for.

    The name is the prescription's, never the AI's, and a medicine the AI left out is still here."""
    purposes = _purposes(medicines, entries)
    return {
        "held_message": MESSAGE.get(language, MESSAGE["en-IN"]),
        "guidance": {
            "medicines": [
                {
                    "name": medicine.name.value,
                    "purpose": purpose_only(purpose),
                    "written": {key: getattr(medicine, key).model_dump() for key in MEDICINE_FIELDS if key != "name"},
                }
                for medicine, purpose in zip(medicines, purposes)
            ]
        } if medicines else None,
    }


def _purposes(medicines: list, entries: List[dict]) -> List[str]:
    """The AI's purpose for each medicine, by name. A name it respelled is matched by its place, and only
    when every medicine then has exactly one answer, as crosscheck.check_guidance does."""
    unused = list(entries)
    found: List[str] = []
    missing: List[int] = []
    for index, medicine in enumerate(medicines):
        match = next((entry for entry in unused if entry["name"].strip().lower() == medicine.name.value.strip().lower()), None)
        found.append(match["purpose"] if match else "")
        if match:
            unused.remove(match)
        else:
            missing.append(index)
    if len(entries) == len(medicines):
        for index, entry in zip(missing, unused):
            found[index] = entry["purpose"]
    return found


# --- a purpose may say what a medicine is for, never how to take it ---------------------------------


def _simple(text: str) -> str:
    """One spelling for each word: lower case, no nukta or joiners, one kind of nasal mark."""
    text = unicodedata.normalize("NFKC", text or "").lower().replace("\u0901", "\u0902")
    return re.sub("[\u093c\u200b-\u200d\u2060\ufeff]", "", text)


# Digits that are part of a name, not an amount: type 2 diabetes, vitamin B12, omega-3.
NAMES_WITH_DIGITS = re.compile(
    r"(?<!\w)(?:(?:type|टाइप|omega|ओमेगा|covid|कोविड)[\s-]*\d{1,2}|विटामिन\s+[ऀ-ॿ]{1,3}-?\d{1,2}|(?:vitamin\s+)?[bdk]-?\d{1,2})(?!\w)"
)
ENGLISH_TIMING = re.compile(
    r"\b(?:\w*days?|daily|\w*night\w*|\w*week\w*|month\w*|year\w*|hour\w*|minutes?|seconds?|morning\w*|\w*noon|evening\w*|dawn|dusk|sunrise|sunset|tomorrow|"
    r"mon|tues?|weds?|thu|thurs?|fri|sat|sun|january|february|march|april|june|july|august|september|october|november|december|"
    r"bed\w*|breakfast|lunch|dinner|supper|meals?|mealtimes?|empty|with (?:food|milk|water)|wak(?:e|es|ing)|"
    r"before|after|until|till|when\w*|while|during|if|only|then|again|repeat\w*|immediately|"
    r"times?|timing\w*|every|each|per|alternate\w*|regular\w*|routine\w*|often|frequent\w*|always|never|sometimes|occasional\w*|"
    r"long|short|lifelong|lifetime|life|forever|permanent\w*|temporar\w*|indefinite\w*|course|duration|period|schedule\w*|intervals?|gap|apart|"
    r"keep (?:\w+ing|on)|slowly|gradual\w*|continu\w*|complete|finish|start|stopped|stopping|(?:not|don't|never) stop|skip\w*|miss|"
    r"dos(?:e|es|age|ages|ing)|tablets?|tabs?|pills?|capsules?|caps?|\w*spoon\w*|drops?|puffs?|sachets?|units?|mg|mcg|ml|iu|grams?|"
    r"take|takes|taken|taking|swallow\w*|use|apply|inject|inhale|chew|drink|give|needed|required|necessary|maximum|minimum|"
    r"single|double|triple|couple|few|quarter|hundred|sixty|sos|prn|od|bd|bid|tds|tid|qid|qds|hs|stat|bbf|"
    # Hindi typed in English letters
    r"roz|roj|rozana|rojana|din|dino|subah|savere|dopahar|dopeher|shaa?m|raat|haft[ae]|mahin[ae]|ghant[ae]|goli|goliyan|khurak|baar|"
    r"lein|lena|lijiye|har|pehle|pahle|baad|jab|tak|zaroorat|zarurat|jarurat|samay|khali|bhar|sirf|do|teen|chaar|paanch)\b"
)
HINDI_STARTS = tuple(map(_simple, (
    "दिन", "रोज़ाना", "प्रतिदिन", "दैनिक", "सुबह", "सवेर", "सबेर", "दोपहर", "रात", "हफ़्त", "सप्ताह", "साप्ताहिक", "पखवाड़", "महीन", "मासिक",
    "घंट", "घण्ट", "मिनट", "गोली", "गोलि", "टैबलेट", "कैप्सूल", "खुराक", "डोज़", "चम्मच", "बूँद", "बूंद", "मात्रा", "नाश्त",
    "सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "गुरूवार", "वीरवार", "बृहस्पतिवार", "शुक्रवार", "शनिवार", "रविवार", "इतवार",
    "ज़रूरत", "जरुरत", "आवश्यक", "लगातार", "नियमित", "छोड़", "डेली", "मॉर्निंग", "इवनिंग", "नाइट", "वीकली", "मंथली", "टाइम",
)))
HINDI_WORDS = set(map(_simple, (
    "रोज़", "शाम", "सोते", "सोने", "साल", "सालों", "सालभर", "वर्ष", "पहले", "बाद", "खाली", "लंच", "डिनर", "जब", "तब", "तक", "हमेशा", "समय", "वक़्त",
    "आज", "कल", "परसों", "हर", "प्रति", "प्रत्येक", "बार", "अगर", "यदि", "सिर्फ़", "केवल", "अवधि", "कोर्स", "भर", "जीवनभर", "आजीवन", "जारी", "शुरू",
    "लें", "लेना", "लेनी", "लेने", "लीजिए", "लीजिये", "लो", "खाएँ", "खाएं", "पिएँ", "पिएं", "पीएं", "निगलें", "चबाएँ", "लगाएँ", "लगाएं", "डालें", "दें", "रहें",
    "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि", "रवि", "ग्यारह", "बारह", "चौदह", "इक्कीस", "सौ", "दोनों", "तीनों",
    *(word for word in HINDI if word != "एक"),  # "एक" is also "a", as in "a painkiller"
)))
HINDI_PHRASES = re.compile("|".join(map(_simple, ("के साथ", "होने पर", r"बंद (?:न|ना|मत|नहीं)(?![ऀ-ॿ])"))))


def _about_taking(sentence: str) -> bool:
    text = NAMES_WITH_DIGITS.sub(" ", _simple(sentence).replace("’", "'"))
    text = re.sub(r"\b(?:[a-z]\.){1,3}[a-z]?(?!\w)", lambda dotted: dotted.group().replace(".", ""), text)  # b.d., t.i.d.
    if re.search(r"\d", text) or ENGLISH_TIMING.search(text) or HINDI_PHRASES.search(text):
        return True
    if any(word in ENGLISH for word in re.findall(r"[a-z]+", text)):
        return True
    return any(word in HINDI_WORDS or word.startswith(HINDI_STARTS) for word in re.findall(r"[ऀ-ॣ०-ॿ]+", text))


def purpose_only(purpose: str) -> str:
    """The AI's purpose without any sentence about when, how often, which days, how long or how much.

    It would rather lose a good sentence than keep a bad one: a purpose is only ever extra."""
    sentences = re.split(r"(?<=[.!?;])(?<!\b[A-Za-z]\.)\s+|(?<=।)\s*|\n+", purpose.strip())
    kept = [sentence for sentence in sentences if sentence and not _about_taking(sentence)]
    return purpose.strip() if len(kept) == len([sentence for sentence in sentences if sentence]) else " ".join(kept)
