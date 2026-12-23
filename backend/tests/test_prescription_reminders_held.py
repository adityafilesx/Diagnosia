"""Medicine times and reminders are held for patient safety: a switch that starts off.

Off, nothing Curai works out about when, how often, which days or how long may leave the server. The
sweep below doesn't look for known keys only: every piece of text in every answer must be one of the
prescription's own words or one of Curai's own fixed sentences. The AI only ever picks a code from a
closed list, so nothing it writes can reach the patient. The pages are drawn by Node and read as text.
"""
import json
import logging
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend import deploy_boot, llm, settings_store
from backend.config import WEB_DIR, settings
from backend.db import connect
from backend.patient_pack import render
from backend.prescription import analyzer, crosscheck, held, routes
from backend.prescription.analyzer import Guidance, ReadPrescription, SchedulePlan
from backend.synthetic import seed_accounts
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

    def __init__(self, result, purpose="pain_fever"):
        self.result, self.purpose, self.asked = result, purpose, []

    def __call__(self, system, content, schema, **options):
        self.asked.append(schema)
        if schema is ReadPrescription:
            return self.result.model_copy(deep=True)
        if schema is Guidance:
            return Guidance.model_validate({"medicines": [
                {"name": item.name.value, "purpose": f"Treats the illness. {LEAK}.", "how_to_take": f"{LEAK} for 5 days."}
                for item in self.result.medicines
            ]})
        if schema is held.Purposes:
            sent = json.loads(content[content.index("["):])
            return held.Purposes.model_validate({"medicines": [
                {"index": item["index"], "name": item["name"], "purpose": self.purpose} for item in sent
            ]})
        return SchedulePlan.model_validate({"medicines": [
            {"index": index, "slots": ["morning"], "clear": True} for index in range(len(self.result.medicines))
        ]})


def read(client, monkeypatch, *rows, purpose="pain_fever", **whole):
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
FIXED = {sentence[language] for sentence in held.PURPOSES.values() for language in ("en-IN", "hi-IN")} | set(held.MESSAGE.values())
READ_PATHS = (
    {f".medicines[].{path}" for path in FIELD_PATHS}
    | {".medicines[].match.status", ".medicines[].confirmable", ".is_prescription", ".names_checked", ".reading_id", ".reminders_held"}
    | {f".{key}.{part}" for key in ("follow_up_date", "doctor_notes") for part in ("value", "legibility")}
)
EXPLAIN_PATHS = {f".guidance.medicines[].written.{path}" for path in FIELD_PATHS} | {
    ".guidance.medicines[].name", ".guidance.medicines[].purpose", ".held_message", ".ask_pharmacist[]",
}


def assert_only_written_words(answer, paths, rows, extra=()):
    allowed = {value for row in rows for value in row} | {"clear", "unsure", "unreadable", "unchecked", ""} | FIXED | set(extra)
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
    assert "weekly medicine as daily" in spec["note"]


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


# --- judge mode: anyone can sign in with the published seeded passwords, so the switch is locked off ---


@pytest.fixture
def judging(monkeypatch):
    monkeypatch.setattr(settings, "judge_mode", True)
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "allow_real_patient_data", False)


JUDGE_REFUSAL = "Medicine times and reminders always stay off in judge mode, for patient safety."
JUDGE_REASON = "Always off in judge mode, because visitors can sign in with published passwords"


@pytest.mark.parametrize("already_on", [False, True], ids=["fresh", "switched-on-before-judge-mode"])
@pytest.mark.parametrize("reader", ["doctor01@example.com", "patient007@example.com"])
def test_a_visitor_signed_in_as_the_seeded_administrator_cannot_get_a_schedule(client, monkeypatch, judging, already_on, reader):
    assert deploy_boot.main(patients=8, with_login=8) == 0
    if already_on:
        switch(True)
    login = client.post("/api/auth/login", json={"email": "doctor01@example.com", "password": seed_accounts.PASSWORD})
    assert login.status_code == 200
    listed = client.get("/api/platform/settings").json()
    assert listed["can_edit"] is True  # a real administrator, not a refusal for another reason
    refused = client.put(f"/api/platform/settings/{KEY}", json={"value": True})
    assert (refused.status_code, refused.json()["detail"]) == (403, JUDGE_REFUSAL)
    assert settings_store.reminders_on() is False

    assert client.post("/api/auth/login", json={"email": reader, "password": seed_accounts.PASSWORD}).status_code == 200
    result, ai = read(client, monkeypatch, *PRESCRIPTIONS[:4])
    assert_only_written_words(result, READ_PATHS, PRESCRIPTIONS[:4], (result["reading_id"],))
    assert_only_written_words(explain(client, result["reading_id"], [0, 1, 2, 3]), EXPLAIN_PATHS, PRESCRIPTIONS[:4])
    assert set(ai.asked) == {ReadPrescription, held.Purposes}
    assert calendar(client, result["reading_id"]).status_code == 403


def test_nothing_stored_or_restored_turns_reminders_on_in_judge_mode(client, monkeypatch, reminders_on):
    switch(True)
    assert settings_store.reminders_on() is True
    monkeypatch.setattr(settings, "demo_mode", True)
    assert settings_store.reminders_on() is True  # demo mode alone changes nothing
    monkeypatch.setattr(settings, "judge_mode", True)
    assert settings_store.reminders_on() is False


def test_in_judge_mode_the_switch_can_still_be_turned_off_and_shows_as_off(person, judging, draw):
    staff = person("doctor", "Anil", "Shah")
    path = f"/api/platform/settings/{KEY}"
    assert staff.put(path, json={"value": True}).status_code == 403  # not an administrator, as always
    verified_organization(staff)
    switch(True)
    listed = staff.get("/api/platform/settings").json()
    [shown] = [item for item in listed["settings"] if item["key"] == KEY]
    assert shown["value"] is False and listed["addon_blockers"][KEY] == [JUDGE_REASON]
    page = draw(page="settings", settings={"body": listed})
    assert f"{JUDGE_REASON}." in page["held"]
    assert "On, but not running" not in " ".join(page["held"])
    assert staff.put(path, json={"value": False}).json() == {"key": KEY, "value": False}
    assert settings_store.get(KEY) is False
    assert staff.put("/api/platform/settings/prescription.read_twice", json={"value": True}).status_code == 200  # only this switch is locked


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
    assert_only_written_words(answer, EXPLAIN_PATHS, rows)
    # Neither the planning call nor the one that writes free text is made.
    assert set(ai.asked) <= {ReadPrescription, held.Purposes}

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
    assert_only_written_words(explain(client, result["reading_id"], [0]), EXPLAIN_PATHS, [row])
    assert calendar(client, result["reading_id"], guidance=before["guidance"], plan=before["plan"]).status_code == 403


PLANNED = ("Tab Amoxicillin", "500 mg", "as told", "", "5 days", "")  # needs the planning call for its times


def test_switched_off_while_the_ai_is_answering_gives_nothing(client, details, monkeypatch):
    signed_in(client, details)
    switch(True)
    result, ai = read(client, monkeypatch, PLANNED)

    def answers_late(system, content, schema, **options):
        switch(False)
        return ai(system, content, schema, **options)

    monkeypatch.setattr(llm, "ask", answers_late)
    assert_only_written_words(explain(client, result["reading_id"], [0]), EXPLAIN_PATHS, [PLANNED])
    assert SchedulePlan not in ai.asked  # held by then, so the planning call isn't made


def test_switched_off_during_the_planning_call_gives_nothing(client, details, monkeypatch):
    signed_in(client, details)
    switch(True)
    result, ai = read(client, monkeypatch, PLANNED)

    def plans_late(system, content, schema, **options):
        if schema is SchedulePlan:
            switch(False)
        return ai(system, content, schema, **options)

    monkeypatch.setattr(llm, "ask", plans_late)
    answer = explain(client, result["reading_id"], [0])
    assert SchedulePlan in ai.asked
    assert_only_written_words(answer, EXPLAIN_PATHS, [PLANNED])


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


def purposes(client, monkeypatch, answer, rows=PRESCRIPTIONS[:3], language="en-IN"):
    """Explains with the AI giving exactly this answer, and returns the purpose shown for each medicine."""
    signed_in(client, {"first_name": "A", "last_name": "B", "email": "purposes@example.com", "password": "a-long-password"})
    result, _ = read(client, monkeypatch, *rows)

    def ask(system, content, schema, **options):
        if isinstance(answer, Exception):
            raise answer
        try:
            return schema.model_validate({"medicines": answer})
        except ValidationError as error:  # as llm.ask does with an answer that doesn't fit
            raise llm.AIDeclined("ValidationError") from error

    monkeypatch.setattr(llm, "ask", ask)
    body = explain(client, result["reading_id"], list(range(len(rows))), language)
    assert body["held_message"] == held.MESSAGE[language]
    shown = body["guidance"]["medicines"]
    assert [item["written"]["frequency"]["value"] for item in shown] == [row[2] for row in rows]
    return [item["purpose"] for item in shown]


def picked(*codes, rows=PRESCRIPTIONS[:3]):
    return [{"index": index, "name": rows[index][0], "purpose": code} for index, code in enumerate(codes)]


def sentence(*codes, language="en-IN"):
    return [held.PURPOSES[code][language] for code in codes]


@pytest.mark.parametrize("language", ["en-IN", "hi-IN"])
def test_a_purpose_is_always_curais_own_sentence_for_the_code_the_ai_picked(client, monkeypatch, language):
    shown = purposes(client, monkeypatch, picked("bacterial_infection", "immune_swelling", "not_sure"), language=language)
    assert shown == sentence("bacterial_infection", "immune_swelling", "not_sure", language=language)


ONE, TWO, THREE = picked("bacterial_infection", "immune_swelling", "immune_swelling")


@pytest.mark.parametrize("answer, codes", [
    ([ONE], ("bacterial_infection", "not_sure", "not_sure")),  # two left out
    ([ONE, TWO, THREE, {**TWO, "purpose": "diabetes"}], ("bacterial_infection", "not_sure", "immune_swelling")),  # answered twice
    ([ONE, {**TWO, "purpose": "Stop it as soon as the fever goes."}, THREE], ("bacterial_infection", "not_sure", "immune_swelling")),  # not a code
    ([{**ONE, "index": 1}, {**TWO, "index": 0}, THREE], ("not_sure", "not_sure", "immune_swelling")),  # the wrong medicine
    ([{**ONE, "name": "Amoxicillin every morning"}, TWO, THREE], ("not_sure", "immune_swelling", "immune_swelling")),
    ([ONE, TWO, THREE, {"index": 9, "name": "Warfarin", "purpose": "blood_clots"}], ("bacterial_infection", "immune_swelling", "immune_swelling")),
    ([{"index": 0}], ("not_sure",) * 3),
    ([], ("not_sure",) * 3),
], ids=["missing", "repeated", "unknown", "swapped", "renamed", "extra", "broken", "empty"])
def test_an_answer_that_does_not_fit_is_not_sure(client, monkeypatch, answer, codes):
    assert purposes(client, monkeypatch, answer) == sentence(*codes)


@pytest.mark.parametrize("error", [llm.AIUnavailable("down"), llm.AINotConfigured("no key"), llm.AIRateLimited("limit"), llm.AIBudgetReached("budget"),
                                   llm.AIDeclined("Stop taking it"), KeyError("Stop taking it")], ids=lambda error: type(error).__name__)
def test_with_the_ai_down_the_doctors_words_still_show(client, monkeypatch, error):
    assert purposes(client, monkeypatch, error) == sentence("not_sure") * 3


@pytest.mark.parametrize("error", [None, llm.AIUnavailable("Stop taking it"), KeyError("Stop taking it")], ids=["answered", "down", "bug"])
def test_the_record_says_whether_the_ai_answered(client, details, monkeypatch, caplog, error):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[0])
    recorded = []
    monkeypatch.setattr(routes.events, "emit_separately", lambda module, event, *args, **options: recorded.append((event, options.get("used_ai"))))

    def ask(system, content, schema, **options):
        if error:
            raise error
        llm._answered_by.set("groq/made-up")
        return schema.model_validate({"medicines": []})

    monkeypatch.setattr(llm, "ask", ask)
    with caplog.at_level(logging.DEBUG):
        explain(client, result["reading_id"], [0])
    assert recorded == [("prescription.explained", error is None)]
    db = connect()
    assert db.execute("SELECT explain_model FROM prescription_confirmations").fetchone()[0] == ("" if error else "groq/made-up")
    db.close()
    assert "Stop taking it" not in caplog.text


@pytest.mark.parametrize("fails", [True, False])
def test_an_earlier_models_name_never_stands_in(monkeypatch, fails):
    def ask(system, content, schema, **options):
        if fails:
            raise llm.AIUnavailable("down")
        return schema.model_validate({"medicines": []})

    monkeypatch.setattr(llm, "ask", ask)
    llm._answered_by.set("groq/earlier")
    assert held.purposes([analyzer.ConfirmedMedicine.model_validate(as_read(PRESCRIPTIONS[0]))]) == (["not_sure"], "")


def test_with_the_ai_down_the_real_refusals_stay(client, details, monkeypatch):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[0], as_read(PRESCRIPTIONS[1], "unreadable"))

    def down(*args, **options):
        raise llm.AIUnavailable("down")

    monkeypatch.setattr(llm, "ask", down)
    assert post_photo(client).status_code == 503  # nothing was read, so there is nothing to show
    assert post_photo(client, consent="false").status_code == 422
    for confirmed in ([1], [7], [0, 0]):
        body = {"reading_id": result["reading_id"], "confirmed": confirmed, "language": "en-IN"}
        assert client.post("/api/prescription/explain", json=body).status_code == 422


def test_the_request_asks_for_a_code_and_holds_no_directions(client, details, monkeypatch):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, ("Tab Marked", "7 mg", "FREQ-X", "MARK-X", "LENGTH-X", "NOTE-X"))
    asked = []

    def ask(system, content, schema, **options):
        asked.append((system, content, schema, options))
        return schema.model_validate({"medicines": []})

    monkeypatch.setattr(llm, "ask", ask)
    explain(client, result["reading_id"], [0], doctor_notes="WHOLE-X")
    [(system, content, schema, options)] = asked
    assert "Tab Marked" in content
    for word in ("FREQ-X", "MARK-X", "LENGTH-X", "NOTE-X", "WHOLE-X"):
        assert word not in content
    assert "how_to_take" not in system + content + json.dumps(schema.model_json_schema())
    shape = llm.strict_schema(schema)["properties"]["medicines"]["items"]["properties"]
    assert shape["purpose"]["enum"] == list(held.PURPOSES)  # the provider is held to the list too
    assert options["timeout"] <= 30  # the doctor's words don't wait minutes for the AI


def test_the_purpose_sentences_are_general_and_say_nothing_about_taking_it():
    assert len(held.PURPOSES) <= 31
    for code, words in held.PURPOSES.items():
        assert set(words) == {"en-IN", "hi-IN"}
        if code != "not_sure":
            assert words["en-IN"].startswith("Commonly used for ") and "आमतौर पर" in words["hi-IN"]
        assert not re.search(r"\d|\b(you have|your|day|week|month|morning|night|dose|tablet|take|stop|until|when|before|after|long)", words["en-IN"].replace("Ask your pharmacist", "")), code
        assert not re.search(r"\d|आपको|दिन|हफ|सप्ताह|सुबह|रात|शाम|खुराक|गोली|बंद|पहले|बाद |जब |तक ", words["hi-IN"]), code
    assert held.PURPOSES["not_sure"]["en-IN"] == "We aren't sure what this is for. Ask your pharmacist."
    gout = held.PURPOSES["joints_muscles"]  # both languages name the same illness
    assert "gout (uric acid)" in gout["en-IN"] and "गाउट (यूरिक एसिड)" in gout["hi-IN"] and "गठिया" not in gout["hi-IN"]


def test_a_field_that_was_hard_to_read_says_so(client, details, monkeypatch):
    signed_in(client, details)
    fields = {**as_read(PRESCRIPTIONS[0]), "dose": text_field("500 mg", "unsure")}
    result, _ = read(client, monkeypatch, fields)
    [shown] = explain(client, result["reading_id"], [0])["guidance"]["medicines"]
    assert shown["written"]["name"] == text_field("Tab Amoxicillin")
    assert shown["written"]["dose"] == {"value": "500 mg", "legibility": "unsure"}


def test_the_message_says_what_it_must_in_both_languages():
    english, hindi = held.MESSAGE["en-IN"], held.MESSAGE["hi-IN"]
    for words in ("doesn't set", "times or reminders", "the way your doctor", "ask your doctor or pharmacist today", "Don't stop or change"):
        assert words in english
    for words in ("रिमाइंडर", "डॉक्टर", "फार्मासिस्ट", "आज ही", "बंद न करें"):
        assert words in hindi
    assert "before the next dose" not in english and "अगली खुराक से पहले" not in hindi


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


# --- what a person sees and hears ------------------------------------------------------------------

LENGTH = {
    "en-IN": "Check your paper prescription and ask your doctor or pharmacist how long to take it.",
    "hi-IN": "अपना काग़ज़ का पर्चा देखें और अपने डॉक्टर या फार्मासिस्ट से पूछें कि इसे कब तक लेना है।",
}
NOTE = {
    "en-IN": "Check your paper prescription and ask your doctor or pharmacist today what it says.",
    "hi-IN": "अपना काग़ज़ का पर्चा देखें और आज ही अपने डॉक्टर या फार्मासिस्ट से पूछें कि उसमें क्या लिखा है।",
}
HOW_TO_TAKE = {
    "en-IN": "Don't guess. Ask your doctor or pharmacist today how to take it.",
    "hi-IN": "अंदाज़ा न लगाएँ। आज ही अपने डॉक्टर या फार्मासिस्ट से पूछें कि इसे कैसे लेना है।",
}
NO_DATE = {"en-IN": "We couldn't read the date. Ask the clinic.", "hi-IN": "हम तारीख नहीं पढ़ पाए। क्लिनिक से पूछें।"}
ANOTHER_REASON = {
    "en-IN": "Your doctor may be giving a medicine for another reason. Don't stop it without asking.",
    "hi-IN": "हो सकता है डॉक्टर कोई दवा किसी और वजह से दे रहे हों। बिना पूछे उसे बंद न करें।",
}
PART_MISSED = {
    "en-IN": "We may have missed or misread part of this. Check it against your paper prescription.",
    "hi-IN": "हो सकता है इसका कोई हिस्सा छूट गया हो या ग़लत पढ़ा गया हो। इसे अपने काग़ज़ के पर्चे से मिलाएँ।",
}
# Nothing may tell a patient to wait before a dose, nor to carry on in a certain way. "Don't skip a dose" would
# make a weekly medicine daily when what we couldn't read says "every Sunday only".
WAIT_OR_CARRY_ON = ("before you take", "before the next dose", "keep taking", "Don't skip", "लेने से पहले", "खुराक से पहले", "लेते रहें", "खुराक न छोड़ें")


def unread_line(language, advice, *keys):
    start, stop = {"en-IN": ("We couldn't read", "."), "hi-IN": ("हम यह नहीं पढ़ पाए", "।")}[language]
    return f"{start}: {', '.join(LABELS[language][key] for key in keys)}{stop} {advice[language]}"


def unread_line_in_both(advice, *keys):
    return f"We couldn't read / हम यह नहीं पढ़ पाए: {', '.join(BOTH[key] for key in keys)}. {advice['en-IN']} {advice['hi-IN']}"


UNSURE = {"en-IN": "We are not sure we read this correctly. Check it against your paper prescription.", "hi-IN": "हमें पक्का नहीं कि यह सही पढ़ा गया। इसे अपने काग़ज़ के पर्चे से मिलाएँ।"}
LABELS = {
    "en-IN": {"dose": "Dose", "frequency": "How often", "day_pattern": "Marks", "duration": "How long", "notes": "Notes", "doctor_notes": "Your doctor's notes", "follow_up_date": "Next appointment"},
    "hi-IN": {"dose": "खुराक", "frequency": "कितनी बार", "day_pattern": "निशान", "duration": "कितने समय तक", "notes": "नोट", "doctor_notes": "आपके डॉक्टर के नोट", "follow_up_date": "अगली मुलाक़ात"},
}
BOTH = {key: f"{LABELS['en-IN'][key]} / {LABELS['hi-IN'][key]}" for key in LABELS["en-IN"]}
METHOTREXATE = {
    **as_read(("Tab Methotrexate", "1 tab", "", "1-0-0", "", "")),
    "frequency": text_field("", "unreadable"), "duration": text_field("", "unsure"), "notes": text_field("sm squiggle", "unreadable"),
}


@pytest.fixture
def draw(tmp_path):
    """Runs the page's own scripts in Node on the server's own answers."""
    node = shutil.which("node")
    if node is None:
        assert not os.environ.get("CI"), "The page tests need Node, and CI must run them"
        pytest.skip("Node isn't installed")
    scripts = tmp_path / "care"
    shutil.copytree(WEB_DIR / "js" / "care", scripts)
    (scripts / "package.json").write_text('{"type": "module"}', encoding="utf-8")

    def run(**job):
        done = subprocess.run([node, str(Path(__file__).parent / "browser" / "render_page.mjs"), str(scripts)],
                              input=json.dumps(job), capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert done.returncode == 0, done.stderr[-800:]
        return json.loads(done.stdout)

    return run


@pytest.fixture
def shown(client, details, monkeypatch, draw):
    """Reads and explains through the real routes, then gives what the page shows and says."""
    def run(*rows, language="en-IN", purpose="pain_fever", change=None, **whole):
        signed_in(client, details)
        result, _ = read(client, monkeypatch, *rows, purpose=purpose)
        result.update({key: field if isinstance(field, dict) else text_field(field) for key, field in whole.items()})
        ticks = [index for index, medicine in enumerate(result["medicines"]) if medicine["confirmable"]]
        answer = explain(client, result["reading_id"], ticks, language)
        if change:
            change(result, answer)
        return draw(read={"body": result}, explain={"body": answer}, language=language)

    return run


@pytest.mark.parametrize("language", ["en-IN", "hi-IN"])
def test_the_page_shows_the_message_first_and_the_doctors_words(shown, language):
    page = shown(PRESCRIPTIONS[0], PRESCRIPTIONS[3], language=language, doctor_notes="Come on Monday", follow_up_date="after 1 mon")
    assert page["results"][:2] == [held.MESSAGE[language], ANOTHER_REASON[language]] and page["largest"] == 2
    assert page["results"].count(ANOTHER_REASON[language]) == 1  # once on the page, not once per medicine
    for row in (PRESCRIPTIONS[0], PRESCRIPTIONS[3]):
        assert row[0] in page["results"]
        for key, value in zip(analyzer.FIELDS[1:], row[1:]):
            assert not value or f"{LABELS[language][key]}: {value}" in page["results"]
    assert held.PURPOSES["pain_fever"][language] in page["results"]
    assert any(line.endswith("Come on Monday") for line in page["results"]) and any(line.endswith("after 1 mon") for line in page["results"])
    text = " ".join(page["results"])
    for word in ("Your schedule", "That means", "reminders (.ics)", "Only when needed"):
        assert word not in text


@pytest.mark.parametrize("language", ["en-IN", "hi-IN"])
def test_listen_says_what_the_page_shows_and_always_the_message(shown, language):
    page = shown(PRESCRIPTIONS[0], METHOTREXATE, language=language, doctor_notes=text_field("", "unreadable"))
    assert page["spoken"][0] == f"{held.MESSAGE[language]} {ANOTHER_REASON[language]}" and len(page["spoken"]) == 4  # two medicines and the notes
    results = " ".join(page["results"])
    for said in page["spoken"]:
        assert held.MESSAGE[language] in said
        for part in re.split(r"(?<=[.।:])\s+", said):
            assert part.rstrip(".") in results, part
    for said in page["spoken"][1:3]:
        assert ANOTHER_REASON[language] in said
    assert unread_line(language, HOW_TO_TAKE, "frequency") in page["spoken"][2]


def test_ai_text_added_to_an_answer_is_neither_shown_nor_read_aloud(shown):
    def leak(result, answer):
        for item in (answer, *answer["guidance"]["medicines"]):
            item.update({key: LEAK for key in ("how_to_take", "decoded", "plain", "directions", "advice", "warning")})

    page = shown(PRESCRIPTIONS[0], change=leak)
    assert LEAK not in json.dumps(page["results"] + page["spoken"])


@pytest.mark.parametrize("language", ["en-IN", "hi-IN"])
def test_every_unreadable_field_is_named_once_with_one_piece_of_advice(shown, language):
    page = shown(METHOTREXATE, language=language, doctor_notes=text_field("", "unreadable"), follow_up_date=text_field("", "unsure"))
    for line in (unread_line(language, HOW_TO_TAKE, "frequency"), unread_line(language, LENGTH, "duration"), unread_line(language, NOTE, "notes"),
                 unread_line(language, NOTE, "doctor_notes"), f"{LABELS[language]['follow_up_date']}: {NO_DATE[language]}"):
        assert page["results"].count(line) == 1, line
    for line in (unread_line_in_both(HOW_TO_TAKE, "frequency"), unread_line_in_both(LENGTH, "duration"), unread_line_in_both(NOTE, "notes"),
                 unread_line_in_both(NOTE, "doctor_notes"), f"{BOTH['follow_up_date']}: {NO_DATE['en-IN']} {NO_DATE['hi-IN']}"):
        assert page["confirm"].count(line) == 1, line
    assert "squiggle" not in " ".join(page["confirm"] + page["results"])  # a guess at an unreadable word isn't the doctor's word
    assert any(LABELS[language]["day_pattern"] in line and "1-0-0" in line for line in page["results"])


LANTUS = ("Inj Lantus", "10 units", "HS", "", "", "")


@pytest.mark.parametrize("language", ["en-IN", "hi-IN"])
@pytest.mark.parametrize("medicine, whole, advice", [
    (as_read(LANTUS), {"follow_up_date": text_field("", "unreadable")}, NO_DATE),
    ({**as_read(LANTUS), "notes": text_field("", "unreadable")}, {}, NOTE),
    ({**as_read(LANTUS), "duration": text_field("", "unreadable")}, {}, LENGTH),
    ({**as_read(("Tab Methotrexate", "7.5 mg", "OD", "", "", "")), "duration": text_field("", "unreadable")}, {}, LENGTH),
    ({**as_read(("Tab Methotrexate", "7.5 mg", "OD", "", "", "")), "notes": text_field("", "unreadable")}, {}, NOTE),
    (as_read(("Tab Methotrexate", "7.5 mg", "OD", "", "", "")), {"doctor_notes": text_field("", "unreadable")}, NOTE),
    ({**as_read(("Tab Levetiracetam", "500 mg", "BD", "", "", "")), "duration": text_field("", "unreadable")}, {}, LENGTH),
    ({**as_read(PRESCRIPTIONS[0]), "duration": text_field("", "unsure")}, {}, LENGTH),
    ({**as_read(PRESCRIPTIONS[1]), "frequency": text_field("", "unreadable"), "day_pattern": text_field("1-0-0")}, {}, HOW_TO_TAKE),
], ids=["insulin-appointment", "insulin-notes", "insulin-length", "methotrexate-length", "methotrexate-notes", "methotrexate-overall-notes", "epilepsy-length", "antibiotic-length", "methotrexate-how-often"])
def test_an_unread_detail_never_tells_anyone_to_wait_or_carry_on(shown, language, medicine, whole, advice):
    page = shown(medicine, language=language, **whole)
    for lines in (page["confirm"], page["results"], page["spoken"]):
        text = " ".join(lines)
        assert advice[language] in text
        for other in (HOW_TO_TAKE, LENGTH, NOTE, NO_DATE):
            assert other is advice or other[language] not in text
        for phrase in WAIT_OR_CARRY_ON:
            assert phrase not in text


def test_text_nobody_can_see_is_never_a_blank_field(client, details, monkeypatch, draw):
    signed_in(client, details)
    hidden = "\u200b\u2060 \ufeff\u3164"
    row = {**as_read(PRESCRIPTIONS[0]), "dose": text_field(hidden), "notes": text_field(hidden, "unsure")}
    nameless = as_read((hidden, "5 mg", "OD", "", "", ""))
    result, _ = read(client, monkeypatch, row, nameless, doctor_notes=hidden)
    assert [medicine["confirmable"] for medicine in result["medicines"]] == [True, False]
    page = draw(read={"body": result}, explain={"body": explain(client, result["reading_id"], [0])}, language="en-IN")
    text = " ".join(page["confirm"] + page["results"] + page["spoken"])
    assert not set(hidden.replace(" ", "")) & set(text)
    assert not any(line.startswith(("Dose", "Your doctor's notes")) for line in page["results"])
    assert unread_line("en-IN", NOTE, "notes") in page["results"]
    assert "A medicine we could not read" in page["confirm"]


# (photos 1 to 3, photo 4, what the patient gets)
@pytest.mark.parametrize("on", [False, True])
@pytest.mark.parametrize("first, second, merged", [
    (("", "unreadable"), ("", "clear"), ("", "unreadable")),
    (("", "unsure"), ("", "clear"), ("", "unsure")),
    (("", "clear"), ("", "unreadable"), ("", "unreadable")),
    (("come Monday", "clear"), ("stop Folitrax if fever", "clear"), ("come Monday; stop Folitrax if fever", "clear")),
    (("come Monday", "clear"), ("stop Folitrax", "unsure"), ("come Monday; stop Folitrax", "unsure")),
    (("come Monday", "clear"), ("", "unreadable"), ("come Monday", "unsure")),
    (("", "unreadable"), ("come Monday", "clear"), ("come Monday", "unsure")),
    (("come Monday", "clear"), ("", "clear"), ("come Monday", "clear")),
    (("sqig", "unreadable"), ("come Monday", "clear"), ("come Monday", "unsure")),  # a guess is never shown as read
])
def test_four_photos_lose_no_note_and_no_appointment(client, details, monkeypatch, draw, on, first, second, merged):
    signed_in(client, details)
    switch(on)
    parts = []
    for value, legibility in (first, second):
        part = reading(PRESCRIPTIONS[0]).model_dump()
        part["doctor_notes"] = part["follow_up_date"] = text_field(value, legibility)
        parts.append(ReadPrescription.model_validate(part))
    monkeypatch.setattr(llm, "ask", lambda system, content, schema, **options: parts.pop(0))
    result = post_photo(client, photos=4).json()
    assert result["doctor_notes"] == result["follow_up_date"] == text_field(*merged)
    if not on and merged[0] and merged[1] == "unsure":
        page = draw(read={"body": result}, explain={"status": 500, "body": {}}, language="en-IN")
        assert f"{BOTH['doctor_notes']}: {merged[0]} {PART_MISSED['en-IN']} {PART_MISSED['hi-IN']}" in page["confirm"]


def test_a_field_nobody_wrote_is_not_called_unreadable(shown):
    page = shown(("Tab Folic Acid", "5 mg", "OD", "", "", ""))
    assert "couldn't read" not in " ".join(page["results"] + page["confirm"])
    assert not any(line.startswith(("Marks", "How long", "Notes")) for line in page["results"])


def test_an_unsure_field_says_to_check_the_paper(shown):
    page = shown({**as_read(PRESCRIPTIONS[0]), "name": text_field("Tab Amoxicillin", "unsure"), "dose": text_field("500 mg", "unsure")}, doctor_notes=text_field("Come Monday", "unsure"))
    assert f"Dose: 500 mg {UNSURE['en-IN']}" in page["results"]
    assert f"{BOTH['dose']}: 500 mg {UNSURE['en-IN']} {UNSURE['hi-IN']}" in page["confirm"]
    assert sum(UNSURE["en-IN"] in line for line in page["results"]) == 2
    assert f"Your doctor's notes: Come Monday {PART_MISSED['en-IN']}" in page["results"]
    for lines in (page["confirm"], page["results"]):  # an unsure name says so right under it
        assert UNSURE["en-IN"] in lines[lines.index("Tab Amoxicillin") + 1]


def test_the_notes_are_shown_before_the_tick(shown):
    page = shown(PRESCRIPTIONS[3], doctor_notes="Come on Monday")
    note, whole, tick = (next(index for index, line in enumerate(page["confirm"]) if words in line)
                         for words in ("every Sunday only", "Come on Monday", "This matches my prescription"))
    assert note < tick and whole < tick


def test_the_reading_carries_the_overall_notes(client, details, monkeypatch):
    signed_in(client, details)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[0], follow_up="after 1 mon", doctor_notes="Come on Monday")
    assert result["doctor_notes"] == text_field("Come on Monday") and result["follow_up_date"] == text_field("after 1 mon")


def test_two_readings_that_differ_are_never_labelled_daily(client, details, monkeypatch, draw):
    monkeypatch.setitem(settings_store.SETTINGS["prescription.read_twice"], "default", True)
    signed_in(client, details)
    readings = [reading(PRESCRIPTIONS[1]), reading(("Tab Methotrexate", "10 mg", "once weekly", "1-0-0", "4 weeks", ""))]
    monkeypatch.setattr(llm, "ask", lambda system, content, schema, **options: readings.pop(0))
    result = post_photo(client).json()
    assert result["medicines"][0]["differs"] == {"day_pattern": "1-0-0"} and result["read_twice"] is True and result["differing_fields"] == 1
    page = draw(read={"body": result}, explain={"status": 500, "body": {}}, language="en-IN")
    text = " ".join(page["confirm"])
    assert "daily" not in text and 'marks: the other reading said "1-0-0"' in text


def test_a_page_opened_while_it_was_on_is_cleared_when_the_server_refuses(client, details, monkeypatch, draw):
    signed_in(client, details)
    switch(True)
    result, _ = read(client, monkeypatch, PRESCRIPTIONS[0])
    answer = explain(client, result["reading_id"], [0])
    switch(False)
    refused = calendar(client, result["reading_id"])
    page = draw(read={"body": result}, explain={"body": answer}, calendar={"status": 403, "body": refused.json()}, language="hi-IN")
    assert "One in the morning, none in the afternoon, one at night" in " ".join(page["confirm"])  # drawn while on
    assert page["results"] == [held.MESSAGE["hi-IN"]]
    assert "in the morning" not in " ".join(page["confirmAfter"])


def test_the_message_is_not_smaller_than_the_medicine_lines():
    css = (WEB_DIR / "css" / "care.css").read_text(encoding="utf-8")
    assert re.search(r"\.rx-held-message \{[^}]*font-size: var\(--text-md\)", css)
    assert re.search(r"\.rx-written \.muted \{[^}]*font-size: inherit", css)


@pytest.mark.parametrize("stored, real_data", [(False, False), (True, False), (True, True)])
def test_settings_always_show_the_known_faults(person, monkeypatch, draw, stored, real_data):
    staff = person("doctor", "Anil", "Shah")
    verified_organization(staff)
    switch(stored)
    monkeypatch.setattr(settings, "allow_real_patient_data", real_data)
    page = draw(page="settings", settings={"body": staff.get("/api/platform/settings").json()})
    assert "Held for patient safety" in page["held"]
    for words in ("weekly medicine as daily", "wrong days", "miss doses", "made-up patients only"):
        assert any(words in line for line in page["held"])
    assert any("Off while real patient data is allowed" in line for line in page["held"]) is real_data


def test_settings_show_the_servers_own_reason_beside_the_switch():
    script = (WEB_DIR / "js" / "care" / "settings.js").read_text(encoding="utf-8")
    assert "Held for patient safety" in script and "setting.note" in script


def test_the_held_view_uses_none_of_the_worked_out_fields():
    """The browserless checks above need Node. This one doesn't."""
    script = (WEB_DIR / "js" / "care" / "prescription.js").read_text(encoding="utf-8")
    assert "data.held_message" in script and "feature_held" in script and "reading.reminders_held" in script
    view = script[script.index("const HELD_WORDS"):script.index("function resultsView")]
    for word in ("schedule", "how_to_take", "decoded", "That means", "innerHTML"):
        assert word not in view


# --- the public words ------------------------------------------------------------------------------

ROOT = WEB_DIR.parent
PUBLIC = ["web/index.html", "web/prescription_analyzer_hiw.html", "web/js/care/catalogue.js", "web/js/care/prescription.js"]
DOCS = ["README.md", "PROJECT_DESCRIPTION.md", "agent_context.md", "pitch/MVL27_VIDEO_SCRIPT.md", "pitch/MVL27_PITCH_STATS.md"]
PROMISES = ("daily schedule", "scheduled reminders", "dosing instructions", "explains how to take it", "shorthand decoded", "becomes plain language",
            "means one in the morning", "decodes shorthand", "decode shorthand", "shorthand engine", "rules for shorthand", "turns into \"morning",
            "diet card", "dietary guidance", "prescription decoding", "explains it in plain words", "explains prescriptions in plain", "prescriptions in plain", "explain readable instructions")


@pytest.mark.parametrize("page", PUBLIC + DOCS)
def test_nothing_public_promises_plain_directions_or_a_schedule(page):
    text = re.sub(r"[\s│]+", " ", (ROOT / page).read_text(encoding="utf-8")).lower()
    # The documents describe the held feature by name ("schedules and reminders are held"); the pages don't.
    promises = PROMISES + (("schedules and",) if page in PUBLIC[:2] else ())
    assert [promise for promise in promises if promise in text] == []
