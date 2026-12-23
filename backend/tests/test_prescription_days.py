"""Medicines that aren't for every day: weekly, alternate days, named days.

A weekly medicine taken daily can kill (methotrexate is the known case). So a medicine written for
some days only must never get a daily reminder. When the days can't be worked out, it gets none.
"""
from datetime import datetime

import pytest

from backend import llm
from backend.config import WEB_DIR
from backend.prescription import analyzer, crosscheck, intervals
from backend.prescription.analyzer import Guidance
from backend.tests.test_prescription import read_as, signed_in, timed

# The schedule is held for patient safety and starts off. These tests are about it, so they switch it on.
pytestmark = pytest.mark.usefixtures("reminders_on")

SUNDAY = "2026-11-01"


def schedule(medicine, start=SUNDAY, language="en-IN"):
    return analyzer.build_schedule([medicine], language, start_date=start)


def rules(result):
    return [line[len("RRULE:"):] for line in result["ics"].split("\r\n") if line.startswith("RRULE:")]


# --- the reported fault --------------------------------------------------------------------------


def test_weekly_methotrexate_gets_a_weekly_reminder_and_never_a_daily_one():
    result = schedule(timed("Tab Methotrexate 15 mg", "once a week", "1-0-0", "4 weeks"))
    assert rules(result) == ["FREQ=WEEKLY;COUNT=4"]


def test_a_weekly_medicine_with_no_written_end_is_still_weekly():
    assert rules(schedule(timed("Tab Alendronate 70 mg", "weekly", "1-0-0"))) == ["FREQ=WEEKLY"]


# --- what the days mean --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "frequency, rule",
    [
        ("once a week", "FREQ=WEEKLY"),
        ("once weekly", "FREQ=WEEKLY"),
        ("weekly once", "FREQ=WEEKLY"),
        ("Once in a week", "FREQ=WEEKLY"),
        ("1/week", "FREQ=WEEKLY"),
        ("every week", "FREQ=WEEKLY"),
        ("OD once a week", "FREQ=WEEKLY"),
        ("every 7 days", "FREQ=WEEKLY"),
        ("हफ्ते में एक बार", "FREQ=WEEKLY"),
        ("सप्ताह में १ बार", "FREQ=WEEKLY"),
        ("hafte mein ek baar", "FREQ=WEEKLY"),
        ("on Sundays", "FREQ=WEEKLY;BYDAY=SU"),
        ("OD on Sundays", "FREQ=WEEKLY;BYDAY=SU"),
        ("once a week, every Sunday", "FREQ=WEEKLY;BYDAY=SU"),
        ("हर रविवार", "FREQ=WEEKLY;BYDAY=SU"),
        ("Mon, Wed, Fri", "FREQ=WEEKLY;BYDAY=MO,WE,FR"),
        ("OD MWF", "FREQ=WEEKLY;BYDAY=MO,WE,FR"),
        ("thrice a week Mon Wed Fri", "FREQ=WEEKLY;BYDAY=MO,WE,FR"),
        ("alternate days", "FREQ=DAILY;INTERVAL=2"),
        ("OD alt days", "FREQ=DAILY;INTERVAL=2"),
        ("every other day", "FREQ=DAILY;INTERVAL=2"),
        ("E.O.D.", "FREQ=DAILY;INTERVAL=2"),
        ("QOD", "FREQ=DAILY;INTERVAL=2"),
        ("every 48 hours", "FREQ=DAILY;INTERVAL=2"),
        ("एक दिन छोड़कर", "FREQ=DAILY;INTERVAL=2"),
        ("ek din chhod kar", "FREQ=DAILY;INTERVAL=2"),
        ("every 3 days", "FREQ=DAILY;INTERVAL=3"),
        ("every third day", "FREQ=DAILY;INTERVAL=3"),
        ("fortnightly", "FREQ=WEEKLY;INTERVAL=2"),
        ("once in 15 days", "FREQ=DAILY;INTERVAL=15"),
        ("once every 2 weeks", "FREQ=WEEKLY;INTERVAL=2"),
        ("1 tab wkly", "FREQ=WEEKLY"),
        ("every seventh day", "FREQ=WEEKLY"),
        ("15 din mein ek baar", "FREQ=DAILY;INTERVAL=15"),
    ],
)
def test_a_medicine_for_some_days_repeats_only_on_those_days(frequency, rule):
    assert rules(schedule(timed("Tab X", frequency, "1-0-0"))) == [rule]


@pytest.mark.parametrize(
    "frequency",
    [
        "twice a week", "weekly twice", "3 times a week", "5 days a week", "biweekly", "2 weekly", "15 mg/week",
        "daily except Sunday", "Mon to Fri", "Monday-Saturday", "OD from Monday", "once a week on Mon and Thu",
        "5 days on 2 days off", "daily for 1 week then alternate days", "once a week then monthly",
        "monthly", "once a month", "first Sunday of the month", "alternate Sundays", "on weekends", "AD",
        "हफ्ते में दो बार", "महीने में एक बार",
        # Wording no rule was written for. Anything about particular days that isn't understood stops the reminder.
        "O.W.", "altern. days", "1 in 7 days", "2nd daily", "1st and 15th", "D1 D8 D15", "on day 1, 8, 15",
        "1 dose, repeat after 7 days", "on dialysis days", "T Th S", "TTS", "stat", "single dose", "on some days", "week days only",
    ],
)
def test_days_that_cannot_be_worked_out_get_no_reminder_and_a_reason(frequency):
    result = schedule(timed("Tab X", frequency, "1-0-0"))
    assert result["ics"] == "" and result["slots"] == {}
    assert result["unscheduled"][0]["name"] == "Tab X" and result["unscheduled"][0]["reason"]


@pytest.mark.parametrize(
    "frequency, duration, notes",
    [
        ("OD", "x 4 weeks", ""),
        ("OD", "for one week", ""),
        ("once a day for a week", "", ""),
        ("daily", "2-3 weeks", ""),
        ("OD x 2 months", "", ""),
        ("every day", "1 month", ""),
        ("every 24 hours OD", "", ""),
        ("OD", "2 हफ्ते", ""),
        ("OD", "", "Avoid sun exposure"),
        ("OD", "", "Review on Monday"),
        ("OD", "", "Check BP weekly"),
        ("OD", "", "Follow up after 2 weeks"),
        ("1 time a day", "15 days", ""),
        ("one per day", "fifteen days", ""),
        ("once in a day", "5d", ""),
        ("दिन में एक बार", "5 दिन", ""),
        ("din mein ek baar", "5 days", ""),
        ("OD", "5 days, review after 7 days", ""),
        ("OD", "for 5-7 days", ""),
    ],
)
def test_an_every_day_medicine_stays_daily(frequency, duration, notes):
    (rule,) = rules(schedule(timed("Tab X", frequency, "1-0-0", duration, notes)))
    assert rule.startswith("FREQ=DAILY") and "INTERVAL" not in rule


@pytest.mark.parametrize("where", [{"dose": "70 mg weekly"}, {"duration": "weekly for 8 weeks"}])
def test_weekly_counts_wherever_it_is_written_for_the_medicine(where):
    assert rules(schedule(timed("Tab X", "OD", **where)))[0].startswith("FREQ=WEEKLY")


def test_a_vitamin_d3_weekly_in_the_name_is_weekly():
    assert rules(schedule(timed("Cap Vit D3 60K weekly", "OD"))) == ["FREQ=WEEKLY"]


def test_weekly_in_the_name_counts():
    assert rules(schedule(timed("Tab Folitrax 15 weekly", "OD"))) == ["FREQ=WEEKLY"]


def test_weekly_only_in_the_notes_is_not_scheduled_either_way():
    # The note may be about the medicine or about a test, so neither a daily nor a weekly reminder is safe.
    result = schedule(timed("Tab X", "OD", notes="once a week"))
    assert result["ics"] == "" and "every day" in result["unscheduled"][0]["reason"]


def test_a_day_named_in_the_notes_completes_a_weekly_frequency():
    assert rules(schedule(timed("Tab X", "once a week", "1-0-0", notes="Take every Sunday"))) == ["FREQ=WEEKLY;BYDAY=SU"]


# --- dates and course length ---------------------------------------------------------------------


def test_the_first_reminder_falls_on_the_written_day():
    segment = schedule(timed("Tab X", "on Wednesdays", "1-0-0"))["slots"]["morning"]["segments"][0]
    assert segment["dtstart"] == "20261104T080000"  # the Wednesday after the Sunday start


@pytest.mark.parametrize(
    "frequency, duration, count",
    [("once a week", "8 weeks", 8), ("once a week", "10 days", 2), ("alternate days", "5 days", 3), ("Mon Wed Fri", "2 weeks", 6), ("every 2 weeks", "8 weeks", 4)],
)
def test_the_number_of_doses_fits_the_written_course(frequency, duration, count):
    assert rules(schedule(timed("Tab X", frequency, "1-0-0", duration)))[0].endswith(f"COUNT={count}")


def test_how_often_is_never_read_as_the_course_length():
    assert rules(schedule(timed("Tab X", "OD", duration="every 2 weeks"))) == ["FREQ=WEEKLY;INTERVAL=2"]


def test_a_course_that_ends_before_its_day_is_listed_and_not_dropped():
    result = schedule(timed("Tab X", "on Saturdays", "1-0-0", "3 days"))
    assert result["ics"] == "" and result["unscheduled"][0]["name"] == "Tab X"


def test_a_weekly_medicine_never_shares_a_reminder_with_a_daily_one():
    daily = timed("Tab Folic", "OD", "1-0-0", "4 weeks")
    weekly = timed("Tab Methotrexate", "once a week", "1-0-0", "4 weeks")
    result = analyzer.build_schedule([daily, weekly], "en-IN", start_date=SUNDAY)
    segments = result["slots"]["morning"]["segments"]
    assert [[m["name"] for m in segment["medicines"]] for segment in segments] == [["Tab Folic"], ["Tab Methotrexate"]]
    assert rules(result) == ["FREQ=DAILY;COUNT=28", "FREQ=WEEKLY;COUNT=4"]


def test_a_slot_with_a_dated_and_an_undated_medicine_has_no_end():
    weekly = timed("Tab W", "once a week", "1-0-0", "4 weeks")
    result = analyzer.build_schedule([timed("Tab D", "OD", "1-0-0"), weekly], "en-IN", start_date=SUNDAY)
    assert result["slots"]["morning"]["duration_days"] is None


def test_only_when_needed_still_wins():
    result = schedule(timed("Tab X", "SOS once a week"))
    assert result["ics"] == "" and result["as_needed"][0]["name"] == "Tab X"


# --- what the patient reads ----------------------------------------------------------------------


def test_the_reminder_says_it_is_not_for_every_day():
    segment = schedule(timed("Tab X", "once a week", "1-0-0"))["slots"]["morning"]["segments"][0]
    assert "Once a week, not every day" in segment["description"] and "once a week" in segment["title"].lower()
    # Nobody wrote which day, so the patient is told where the day came from.
    assert "Sunday" in segment["repeat"] and "start date" in segment["repeat"]


def test_a_written_day_is_not_described_as_a_guess():
    segment = schedule(timed("Tab X", "on Wednesdays", "1-0-0"))["slots"]["morning"]["segments"][0]
    assert segment["repeat"] == "Only on Wednesday"


def test_the_hindi_reminder_says_it_in_hindi():
    segment = schedule(timed("Tab X", "once a week", "1-0-0"), language="hi-IN")["slots"]["morning"]["segments"][0]
    assert "हफ्ते में एक बार, रोज़ नहीं" in segment["description"]


def test_a_daily_segment_says_nothing_about_days():
    assert schedule(timed("Tab X", "OD"))["slots"]["morning"]["segments"][0]["repeat"] == ""


@pytest.mark.parametrize(
    "medicine, expected",
    [
        (timed("Tab X", "once a week", "1-0-0", "4 weeks"), "Once a week, not every day. One in the morning, none in the afternoon, none at night. Take it for 4 weeks"),
        (timed("Tab X", "OD on Sundays"), "Only on Sunday"),
        (timed("Tab X", "OD", dose="70 mg weekly"), "Once a week, not every day"),
        (timed("Tab X", "OD twice a week"), "Check which days to take it"),
        (timed("Tab X", "OD"), "Once a day"),
    ],
)
def test_the_decoded_directions_never_call_it_once_a_day(medicine, expected):
    assert crosscheck.decoded(medicine) == expected


def test_the_card_the_patient_ticks_shows_the_days(client, details, monkeypatch):
    signed_in(client, details)
    seen = []
    keep = analyzer.read_prescription
    monkeypatch.setattr(analyzer, "read_prescription", lambda photos: seen.append(keep(photos)) or seen[-1])
    read_as(client, monkeypatch, timed("Tab X", "OD on Sundays"))
    assert seen[0]["medicines"][0]["plain"] == "Only on Sunday"


# --- the AI's sentence ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "frequency, sentence, kept",
    [
        ("once a week", "Take one tablet once a week, not every day.", True),
        ("once a week", "हफ्ते में एक बार एक गोली लें, रोज़ नहीं।", True),
        ("once a week", "Take one tablet every morning.", False),
        ("once a week", "Take one tablet in the morning.", False),
        ("once a week", "रोज़ सुबह एक गोली लें।", False),
        ("once a week", "Take one tablet every Sunday.", False),
        ("on Sundays", "Take one tablet every Sunday.", True),
        ("on Sundays", "Take one tablet every Monday.", False),
        ("alternate days", "Take one tablet every other day.", True),
        ("alternate days", "Take one tablet once a week.", False),
        ("twice a week", "Take one tablet twice a week.", False),
        ("OD", "Take one tablet once a day.", True),
        ("OD", "Take one tablet once a week.", False),
    ],
)
def test_an_explanation_that_gets_the_days_wrong_is_not_shown(frequency, sentence, kept):
    guidance = [{"name": "Tab X", "purpose": "", "how_to_take": sentence}]
    checked = crosscheck.check_guidance(guidance, [timed("Tab X", frequency, "1-0-0")], "en-IN")[0]
    assert checked["directions_rejected"] is not kept
    assert (checked["how_to_take"] == sentence) is kept


def test_a_sentence_about_the_course_length_is_not_mistaken_for_weekly():
    guidance = [{"name": "Tab X", "purpose": "", "how_to_take": "Take one tablet once a day for one week."}]
    assert crosscheck.check_guidance(guidance, [timed("Tab X", "OD", duration="1 week")], "en-IN")[0]["directions_rejected"] is False


# --- end to end ----------------------------------------------------------------------------------


def test_the_explain_and_calendar_routes_give_a_weekly_reminder(client, details, monkeypatch):
    signed_in(client, details)
    reading_id = read_as(client, monkeypatch, timed("Tab Methotrexate 15 mg", "once a week", "1-0-0", "4 weeks"))
    monkeypatch.setattr(llm, "ask", lambda *_args, **_options: Guidance(medicines=[]))
    body = {"reading_id": reading_id, "confirmed": [0], "language": "en-IN"}
    explained = client.post("/api/prescription/explain", json=body).json()
    assert rules(explained["schedule"]) == ["FREQ=WEEKLY;COUNT=4"]
    moved = client.post("/api/prescription/calendar", json={**body, "start_date": "2026-11-05"}).json()
    assert rules(moved) == ["FREQ=WEEKLY;COUNT=4"]
    start = moved["slots"]["morning"]["segments"][0]["dtstart"]
    assert datetime.strptime(start, "%Y%m%dT%H%M%S").strftime("%A") == "Thursday"


def test_a_plan_from_the_browser_cannot_make_a_weekly_medicine_daily():
    plan = {"0": {"slots": ["morning"], "reason": ""}}
    result = analyzer.build_schedule([timed("Tab X", "once a week")], "en-IN", start_date=SUNDAY, plan=plan)
    assert rules(result) == ["FREQ=WEEKLY"]


def test_the_page_shows_the_days():
    script = (WEB_DIR / "js" / "care" / "prescription.js").read_text(encoding="utf-8")
    assert "part.repeat" in script and "Daily schedule" not in script
