"""Medicine times and reminders are held for patient safety: a switch that starts off.

Off, nothing Curai works out about when, how often, which days or how long may leave the server. The
sweep below doesn't look for known keys only: every piece of text in every answer must be one of the
prescription's own words, the fixed message, or a purpose the AI gave that says nothing about taking it.
"""
import itertools
import json

import pytest

from backend import deploy_boot, llm, settings_store
from backend.config import WEB_DIR, settings
from backend.db import connect
from backend.patient_pack import render
from backend.prescription import analyzer, crosscheck, held
from backend.prescription.analyzer import Guidance, ReadPrescription, SchedulePlan
from backend.tests import test_prescription_confirmed as confirming
from backend.tests.conftest import linked_patient, verified_organization
from backend.tests.test_prescription import post_photo, signed_in

KEY = "features.prescription_reminders"
LEAK = "Take one tablet every morning"

# (name, dose, frequency, day_pattern, duration, notes)
PRESCRIPTIONS = [
    ("Tab Amoxicillin", "500 mg", "BD", "1-0-1", "5 days", "after food"),
    ("Tab Methotrexate", "10 mg", "once weekly", "", "4 weeks", ""),
    ("Tab Methotrexate", "10 mg", "wekly", "", "", ""),
    ("Tab Methotrexate", "7.5 mg", "OD", "", "", "every Sunday only"),
    ("Tab Alendronate", "70 mg", "Mon", "", "1 mon", "empty stomach"),
    ("Tab Telmisartan", "40 mg", "OD", "", "1 mon", ""),
    ("Tab Telmisartan", "40 mg", "OD", "1-0-0", "x 1 mon", "come on Monday"),
    ("Tab Thyroxine", "50 mcg", "OD", "Mon-Fri", "", "BBF"),
    ("Tab Paracetamol", "650 mg", "SOS", "", "", "for fever"),
    ("Tab Paracetamol", "650 mg", "SOS/BD", "", "3 days", "if fever"),
    ("Tab Zolpidem", "5 mg", "HS", "x x 1", "10 days", ""),
    ("Tab Amlodipine", "5 mg", "", "१-०-१", "१० दिन", "खाने के बाद"),
    ("Tab Folic Acid", "5 mg", "रोज", "", "", "मंगलवार छोड़कर"),
    ("Tab Methotrexate", "", "सात दिन में एक बार", "", "", ""),
    ("Tab Prednisolone", "40 mg", "OD x 5 days then 20 mg OD x 5 days", "", "10 days", "taper"),
    ("Tab Prednisolone", "10 mg", "2-0-0 x 3d, 1-0-0 x 3d, stop", "", "", ""),
    ("Tab Vitamin D3", "60000 IU", "once a week", "", "8 weeks", "with milk"),
    ("Tab Azithromycin", "500 mg", "alternate days", "", "6 days", ""),
    ("Tab Levocetirizine", "5 mg", "every 7-10 days", "", "", ""),
    ("Tab Cefixime", "200 mg", "every 8 hours", "", "1 week", ""),
    ("Inj Insulin", "10 units", "TDS", "10-8-6", "", "AC"),
    ("Tab Warfarin", "5 mg", "M W F", "", "", "3 mg other days"),
    ("Tab Aspirin", "75 mg", "1/2 tab BD", "½-0-½", "2 mths", ""),
    ("Syp Ambroxol", "5 ml", "QID", "", "3 days", "shake well"),
]


def text_field(value="", legibility="clear"):
    return {"value": value, "legibility": legibility}


def as_read(row, name_legibility="clear"):
    fields = dict(zip(analyzer.FIELDS, map(text_field, row)))
    fields["name"]["legibility"] = name_legibility
    return fields


def reading(*rows, follow_up="", doctor_notes=""):
    return ReadPrescription.model_validate({
        "is_prescription": True,
        "medicines": [row if isinstance(row, dict) else as_read(row) for row in rows],
        "follow_up_date": text_field(follow_up),
        "doctor_notes": text_field(doctor_notes),
    })


class LeakyAI:
    """Gives timing everywhere it can, and records which jobs it was asked to do."""

    def __init__(self, result, purpose="Treats the illness."):
        self.result, self.purpose, self.asked = result, purpose, []

    def __call__(self, system, content, schema, **options):
        self.asked.append(schema)
        if schema is ReadPrescription:
            return self.result.model_copy(deep=True)
        if schema is Guidance:
            return Guidance.model_validate({"medicines": [
                {"name": item.name.value, "purpose": f"{self.purpose} {LEAK}.", "how_to_take": f"{LEAK} for 5 days."}
                for item in self.result.medicines
            ]})
        return SchedulePlan.model_validate({"medicines": [
            {"index": index, "slots": ["morning"], "clear": True} for index in range(len(self.result.medicines))
        ]})


def read(client, monkeypatch, *rows, purpose="Treats the illness.", **whole):
    ai = LeakyAI(reading(*rows, **whole), purpose)
    monkeypatch.setattr(llm, "ask", ai)
    response = post_photo(client)
    assert response.status_code == 200
    return response.json(), ai


def explain(client, reading_id, confirmed, language="en-IN", **fields):
    response = client.post("/api/prescription/explain", json={"reading_id": reading_id, "confirmed": confirmed, "language": language, **fields})
    assert response.status_code == 200
    return response.json()


def calendar(client, reading_id, confirmed=(0,), **fields):
    return client.post("/api/prescription/calendar", json={"reading_id": reading_id, "confirmed": list(confirmed), "language": "en-IN", **fields})


def switch(value):
    db = connect()
    db.execute("INSERT OR REPLACE INTO platform_settings (key, value, updated_by, updated_at) VALUES (?, ?, 1, '')", (KEY, json.dumps(value)))
    db.commit()
    db.close()


def leaves(value, path=""):
    """Every (path, value) in an answer, however deep."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, f"{path}.{key}")
    elif isinstance(value, list):
        for item in value:
            yield from leaves(item, f"{path}[]")
    else:
        yield path, value


FIELD_PATHS = {f"{key}.{part}" for key in analyzer.FIELDS for part in ("value", "legibility")}
READ_PATHS = (
    {f".medicines[].{path}" for path in FIELD_PATHS}
    | {".medicines[].match.status", ".medicines[].confirmable", ".is_prescription", ".names_checked", ".reading_id"}
    | {f".{key}.{part}" for key in ("follow_up_date", "doctor_notes") for part in ("value", "legibility")}
)
EXPLAIN_PATHS = {f".guidance.medicines[].written.{path}" for path in FIELD_PATHS if not path.startswith("name.")} | {
    ".guidance.medicines[].name", ".guidance.medicines[].purpose", ".held_message", ".ask_pharmacist[]",
}


def assert_only_written_words(answer, paths, rows, extra=()):
    allowed = {value for row in rows for value in row} | {"clear", "unsure", "unreadable", "unchecked", ""} | set(extra)
    for path, value in leaves(answer):
        assert path in paths, f"unexpected field {path}"
        if isinstance(value, str):
            assert value in allowed, f"{path} says something the prescription doesn't: {value!r}"
        else:
            assert isinstance(value, bool) or value is None, f"{path} holds a number: {value!r}"
    assert LEAK not in json.dumps(answer, ensure_ascii=False)


# --- the switch ------------------------------------------------------------------------------------


def test_the_switch_starts_off_and_says_it_is_for_patient_safety(client):
    spec = settings_store.SETTINGS[KEY]
    assert spec["default"] is False and settings_store.reminders_on() is False
    assert spec["section"] == "Held for patient safety"
    assert "regulat" not in json.dumps(spec).lower()
    for words in ("wrong days", "miss doses", "made-up patients only"):
        assert words in spec["note"]


def test_real_patient_data_keeps_reminders_off_whatever_the_switch_says(client, monkeypatch):
    switch(True)
    assert settings_store.reminders_on() is True
    monkeypatch.setattr(settings, "allow_real_patient_data", True)
    assert settings_store.reminders_on() is False


@pytest.mark.parametrize("stored", ["true", "false", 1, 0, None, [], "on"])
def test_only_a_stored_true_switches_reminders_on(client, stored):
    switch(stored)
    assert settings_store.reminders_on() is False


@pytest.mark.parametrize("judging", [True, False])
def test_demo_judge_mode_and_the_boot_script_leave_it_off(client, monkeypatch, judging):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "judge_mode", judging)
    monkeypatch.setenv("CURAI_DEMO_PATIENTS", "8")
    assert deploy_boot.main(patients=8, with_login=8) == 0
    db = connect()
    assert db.execute("SELECT COUNT(*) FROM platform_settings WHERE key = ?", (KEY,)).fetchone()[0] == 0
    db.close()
    assert settings_store.reminders_on() is False


def test_an_administrator_can_switch_it_on_and_settings_say_what_is_wrong_with_it(person, monkeypatch):
    staff = person("doctor", "Anil", "Shah")
    path = f"/api/platform/settings/{KEY}"
    assert staff.put(path, json={"value": True}).status_code == 403
    verified_organization(staff)
    assert staff.put(path, json={"value": True}).status_code == 200
    assert settings_store.reminders_on() is True
    listed = staff.get("/api/platform/settings").json()
    [shown] = [item for item in listed["settings"] if item["key"] == KEY]
    assert shown["value"] is True and "miss doses" in shown["note"]
    assert listed["addon_blockers"][KEY] == []
    monkeypatch.setattr(settings, "allow_real_patient_data", True)
    blocked = staff.get("/api/platform/settings").json()["addon_blockers"]
    assert blocked[KEY] == ["Off while real patient data is allowed"]


# --- rule 1: nothing worked out leaves the server --------------------------------------------------


@pytest.mark.parametrize("language", ["en-IN", "hi-IN"])
@pytest.mark.parametrize("rows", [[row] for row in PRESCRIPTIONS] + [PRESCRIPTIONS[:6], PRESCRIPTIONS[6:14], PRESCRIPTIONS],
                         ids=lambda rows: f"{len(rows)}-{rows[0][0][4:12]}-{rows[0][2]}")
def test_no_answer_holds_anything_curai_worked_out(doctor, person, monkeypatch, rows, language):
    account, _record = linked_patient(doctor, person)
    result, ai = read(account, monkeypatch, *rows, follow_up="after 1 mon", doctor_notes="come on Monday")
    whole = ("after 1 mon", "come on Monday")
    assert_only_written_words(result, READ_PATHS, rows, (*whole, result["reading_id"]))

    everyone = [index for index, medicine in enumerate(result["medicines"]) if medicine["confirmable"]]
    answer = explain(account, result["reading_id"], everyone, language, doctor_notes="come on Monday")
    assert_only_written_words(answer, EXPLAIN_PATHS, rows, ("Treats the illness.", held.MESSAGE[language]))
    assert SchedulePlan not in ai.asked  # rule 2: the planning call isn't made

    refused = calendar(account, result["reading_id"], everyone, plan={"0": {"slots": ["morning"]}}, times={"morning": "07:00"}, start_date="2026-12-24")
    assert refused.status_code == 403 and set(refused.json()["detail"]) == {"code", "message", "held"}
    if everyone:
        saved = account.post("/api/prescription/save", json={"reading_id": result["reading_id"], "confirmed": everyone})
        assert saved.json() == {"saved": True, "medicines": len(everyone)}


def test_the_calendar_refuses_whatever_the_body_says(client, details, monkeypatch):
    path = "/api/prescription/calendar"
    assert client.post(path, json={}).status_code == 401  # signed in first, as everywhere
    signed_in(client, details)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[0])
    bodies = [{}, {"reading_id": "none", "confirmed": [0], "language": "en-IN"}, {"reading_id": result["reading_id"], "confirmed": [99], "language": "xx"},
              {"reading_id": result["reading_id"], "confirmed": [0], "language": "hi-IN", "reminders": True, "features": {"prescription_reminders": True}}]
    for body in bodies:
        response = client.post(path, json=body)
        assert response.status_code == 403
        detail = response.json()["detail"]
        assert detail["code"] == "feature_held"
        assert "patient safety" in detail["message"] and "regulat" not in detail["message"]
        assert detail["held"] == held.MESSAGE


def test_a_reading_made_while_it_was_on_gives_nothing_once_it_is_off(client, details, monkeypatch):
    signed_in(client, details)
    switch(True)
    row = PRESCRIPTIONS[0]
    result, ai = read(client, monkeypatch, row)
    assert result["medicines"][0]["plain"]
    before = explain(client, result["reading_id"], [0])
    assert before["schedule"]["ics"]
    switch(False)
    assert_only_written_words(explain(client, result["reading_id"], [0]), EXPLAIN_PATHS, [row], ("Treats the illness.", held.MESSAGE["en-IN"]))
    assert calendar(client, result["reading_id"], guidance=before["guidance"], plan=before["plan"]).status_code == 403


def test_switched_off_while_the_ai_is_answering_gives_nothing(client, details, monkeypatch):
    signed_in(client, details)
    switch(True)
    result, ai = read(client, monkeypatch, PRESCRIPTIONS[0])

    def answers_late(system, content, schema, **options):
        switch(False)
        return ai(system, content, schema, **options)

    monkeypatch.setattr(llm, "ask", answers_late)
    assert "schedule" not in explain(client, result["reading_id"], [0])


# --- rules 3 to 5: what the patient does get -------------------------------------------------------


@pytest.mark.parametrize("language", ["en-IN", "hi-IN"])
def test_each_confirmed_medicine_keeps_the_prescriptions_own_words(client, details, monkeypatch, language):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, *PRESCRIPTIONS)
    offered = [index for index, medicine in enumerate(result["medicines"]) if medicine["confirmable"]]
    answer = explain(client, result["reading_id"], offered, language)
    assert answer["held_message"] == held.MESSAGE[language]
    shown = answer["guidance"]["medicines"]
    assert [(item["name"], *(item["written"][key]["value"] for key in analyzer.FIELDS[1:])) for item in shown] == [PRESCRIPTIONS[index] for index in offered]


def test_a_medicine_the_ai_leaves_out_is_still_shown_as_written(client, details, monkeypatch):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[0], PRESCRIPTIONS[1])
    monkeypatch.setattr(llm, "ask", lambda *args, **options: Guidance(medicines=[]))
    shown = explain(client, result["reading_id"], [0, 1])["guidance"]["medicines"]
    assert [(item["name"], item["purpose"]) for item in shown] == [("Tab Amoxicillin", ""), ("Tab Methotrexate", "")]


def test_a_name_the_ai_rewrote_is_never_shown(client, details, monkeypatch):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[1])
    monkeypatch.setattr(llm, "ask", lambda *args, **options: Guidance.model_validate({"medicines": [
        {"name": "Methotrexate, every day", "purpose": "Calms joint pain.", "how_to_take": LEAK}]}))
    [shown] = explain(client, result["reading_id"], [0])["guidance"]["medicines"]
    assert (shown["name"], shown["purpose"]) == ("Tab Methotrexate", "Calms joint pain.")


def test_a_field_that_was_hard_to_read_says_so(client, details, monkeypatch):
    signed_in(client, details)
    fields = {**as_read(PRESCRIPTIONS[0]), "dose": text_field("500 mg", "unsure")}
    result, _ = read(client, monkeypatch, fields)
    [shown] = explain(client, result["reading_id"], [0])["guidance"]["medicines"]
    assert shown["written"]["dose"] == {"value": "500 mg", "legibility": "unsure"}


def test_the_message_says_what_it_must_in_both_languages():
    english, hindi = held.MESSAGE["en-IN"], held.MESSAGE["hi-IN"]
    for words in ("doesn't set", "times or reminders", "the way your doctor", "ask your doctor or pharmacist before the next dose", "Don't stop or change"):
        assert words in english
    for words in ("रिमाइंडर", "डॉक्टर", "फार्मासिस्ट", "अगली खुराक से पहले", "बंद न करें"):
        assert words in hindi


KEPT = [
    "Treats infection.", "Lowers blood pressure.", "Used for type 2 diabetes.", "Gives your body vitamin B12.", "Vitamin D3 keeps bones strong.",
    "Reduces acid in the stomach.", "Helps you sleep.", "यह एक एंटीबायोटिक है।", "यह बुखार और दर्द कम करती है।", "हड्डियों को मज़बूत रखती है।",
    "पेट का एसिड कम करती है।", "यह शुगर कम करने की दवा है।", "Stops vomiting.", "Thins the blood to prevent clots.", "विटामिन डी3 की कमी पूरी करती है।", "टाइप 2 डायबिटीज़ की दवा।", "खून को पतला रखती है।",
]
DROPPED = [
    "Take it every morning.", "One tablet twice a day.", "Swallow 2 tablets.", "Use only when you have fever.", "It works best before food.",
    "Continue for a month.", "This is a weekly medicine.", "Best on Sundays.", "Have it at bedtime.", "Complete the course.", "Keep going until you feel better.",
    "Usually needed for five days.", "Needed on alternate days.", "Used BD.", "Used as required.", "A long-term medicine.", "Apply a few drops.",
    "Best on an empty stomach.", "Every 8 hours.", "Not to be stopped suddenly.", "Works overnight.", "Used daily for pressure.", "Used once.", "Half is enough.",
    "Used b.d. for infection.", "Twice-weekly injection.", "Keep using it.", "Reduce slowly.", "Best at sunrise.",
    "इसे रोज़ सुबह लें।", "दिन में दो बार।", "खाने के बाद।", "रात को सोते समय।", "हफ़्ते में एक बार।", "पाँच दिन तक।", "ज़रूरत पड़ने पर।", "सोमवार को।",
    "एक गोली काफ़ी है।", "हर ८ घंटे में।", "महीने भर चलेगी।", "खाली पेट असर करती है।", "जब बुखार हो।", "दूध के साथ।", "एक दिन छोड़कर।", "डेली वाली दवा है।", "दर्द होने पर।", "इसे खाते रहें।", "दो-दो।",
    "Roz subah lein.", "Din mein do baar.", "Khane ke baad.", "Hafte mein ek baar.",
]


@pytest.mark.parametrize("sentence", KEPT)
def test_a_purpose_that_says_nothing_about_taking_it_stays(sentence):
    assert held.purpose_only(sentence) == sentence


@pytest.mark.parametrize("sentence", DROPPED)
def test_a_sentence_about_when_how_long_or_how_much_is_not_shown(sentence):
    assert held.purpose_only(sentence) == ""
    ending = "।" if "।" in sentence else "."
    good = "यह संक्रमण ठीक करती है।" if ending == "।" else "Treats infection."
    for mixed in (f"{good} {sentence}", f"{sentence} {good}", f"{good}{sentence}"):
        assert held.purpose_only(mixed) in (good, "")


def test_the_pharmacist_list_and_the_409_stay(client, details, monkeypatch):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[0], PRESCRIPTIONS[1])
    assert explain(client, result["reading_id"], [0])["ask_pharmacist"] == ["Tab Methotrexate"]
    db = connect()
    db.execute("UPDATE prescription_readings SET created_at = '2020-01-01T00:00:00+00:00'")
    db.commit()
    db.close()
    body = {"reading_id": result["reading_id"], "confirmed": [0], "language": "en-IN"}
    assert client.post("/api/prescription/explain", json=body).status_code == 409


@pytest.mark.parametrize("rule", [
    confirming.test_explaining_uses_the_stored_reading_not_fields_sent_by_the_browser,
    confirming.test_ticking_a_medicine_that_cannot_be_confirmed_is_refused,
    confirming.test_an_unticked_medicine_goes_to_the_pharmacist_list_and_is_never_explained,
    confirming.test_every_explain_records_the_confirmed_set,
    confirming.test_the_record_names_the_models,
], ids=lambda rule: rule.__name__[5:])
def test_the_confirmation_rules_hold_while_reminders_are_held(client, details, monkeypatch, rule):
    assert settings_store.reminders_on() is False
    rule(client, details, monkeypatch)


# --- rule 7: what is kept --------------------------------------------------------------------------


def test_saved_records_and_the_patient_pack_hold_only_written_words(doctor, person, monkeypatch):
    account, record = linked_patient(doctor, person)
    result, _ = read(account, monkeypatch, *PRESCRIPTIONS)
    ticked = [index for index, medicine in enumerate(result["medicines"]) if medicine["confirmable"]]
    assert account.post("/api/prescription/save", json={"reading_id": result["reading_id"], "confirmed": ticked}).status_code == 201
    explain(account, result["reading_id"], ticked)
    db = connect()
    kept = db.execute("SELECT id, medicines FROM saved_prescriptions").fetchone()
    for table, column in (("prescription_readings", "medicines"), ("prescription_confirmations", "confirmed")):
        for [stored] in db.execute(f"SELECT {column} FROM {table}"):
            assert not {path.split(".")[-1] for path, _value in leaves(json.loads(stored))} & {"plain", "decoded", "slots", "schedule", "ics"}
    allowed = {value for row in PRESCRIPTIONS for value in row} | {"clear"}
    assert {value for _path, value in leaves(json.loads(kept["medicines"]))} <= allowed
    pack = render.render(db, "item", "prescription", kept["id"])
    db.close()
    for row in (PRESCRIPTIONS[index] for index in ticked):
        assert row[0] in pack
        worked_out = crosscheck.decoded(analyzer.ConfirmedMedicine.model_validate(as_read(row)))
        assert not worked_out or worked_out not in pack
    chart = json.dumps([account.get(f"/api/patients/{record['id']}{path}").json() for path in ("", "/fhir", "/timeline")], ensure_ascii=False)
    assert "One in the morning" not in chart and "in the morning" not in chart


# --- the page and the public words -----------------------------------------------------------------


def test_the_page_shows_the_message_the_written_words_and_clears_an_old_schedule():
    script = (WEB_DIR / "js" / "care" / "prescription.js").read_text(encoding="utf-8")
    assert "data.held_message" in script and "feature_held" in script
    view = script[script.index("function heldView"):script.index("function resultsView")]
    for word in ("schedule", "how_to_take", "decoded", "That means", "innerHTML"):
        assert word not in view
    assert "innerHTML" not in script


def test_settings_show_the_servers_own_reason_beside_the_switch():
    script = (WEB_DIR / "js" / "care" / "settings.js").read_text(encoding="utf-8")
    assert "Held for patient safety" in script and "setting.note" in script


@pytest.mark.parametrize("page, promise", list(itertools.product(
    ("index.html", "prescription_analyzer_hiw.html"),
    ("daily schedule", "scheduled reminders", "schedules and", "dosing instructions", "explains how to take it"),
)))
def test_public_pages_do_not_promise_a_schedule(page, promise):
    assert promise not in " ".join((WEB_DIR / page).read_text(encoding="utf-8").split())
