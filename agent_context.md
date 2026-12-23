# Agent context: Curai

Read this first. It tells you what this project is, how it's built, what you must never
break, and what's still unfinished. Where it disagrees with the code, trust the code and fix
this file.

## What it is

**The project is called Curai.** It was first called Diagnosia, renamed Curai in November 2026,
renamed back to Diagnosia on the `iiitd` branch, and named Curai again in December 2026 (branch
`feature/rename-to-curai`). The domain is curai.in and the public contact support@curai.in.
Settings are `CURAI_*` (the `DIAGNOSIA_*` names are no longer read), the default database is
`backend/storage/curai.db`, and the session cookie is `curai_session`. Use "Curai" in everything new.
The GitHub repository is still named `Diagnosia`.

Curai is an AI-powered healthcare platform for India that brings patient records, medical
history and clinical tools together in one place. It helps doctors make better-informed decisions
and manage their workflows more efficiently, so care is more connected, organised and intelligent.
It started as a school project in 2023 and is being launched as a startup. India has too few
doctors, so consultations last about two minutes; every tool saves the doctor time or gives them
a fuller picture.

Six tools share one patient record, in the order of a visit:

| When | Tool | Who uses it | What it does | Status |
|---|---|---|---|---|
| Before | **DiagnoFast** | Doctors; patients answer | Interviews the patient by voice in their own language while they wait, fills the doctor's specialty form, adds past records from ABHA, and writes a one-page report | Built and tested live. ABHA is **simulated** |
| During | **ClinScribe** | Clinicians | Turns a consultation into a draft note the clinician checks and signs | Pilot |
| During | **LabLens** | Patients and clinicians | Reads lab reports into results a person confirms | Pilot, synthetic layouts only |
| After | **Prescription Analyzer** | Patients | Reads a photo of a prescription and says in Hindi or English, with audio, what each medicine is commonly used for, beside the doctor's own words. Plain directions, schedules and reminders are held (off) | Built and tested live |
| After | **ReferralLoop** | Doctors and specialists | Follows a referral from request to returned outcome | Pilot |
| After | **DischargeCare** | Hospital teams and families | Turns a discharge plan into a family checklist and team tasks | Pilot |

**Skin Cancer Detection and OptiKinesis were removed** as a product decision: they didn't fit one
shared patient record. Old CareFlow events from the skin tool stay readable through
`contract.RETIRED_MODULES`, but no new ones can be recorded. Don't bring either back without a
product decision. OptiKinesis lives on in its own repo, <https://github.com/HimalGarg/OptiKinesis>.

Removed tools (Talkie, Curl Counter, BMI Calculator, DocFinder, the old Symptom Checker and
Prescription Generator) and the sidelined VisionTrack were deleted along with the `archive/`
folder. They remain in git history if anyone needs to look at them.

More background: `PROJECT_DESCRIPTION.md` (the product, in plain language), `README.md` (setup),
`pitch/` (pitch statistics with sources, video script, slides).

## Repo layout

```
web/        The public site. The ONLY folder served to visitors.
            Webflow-style HTML + css/ js/ images/ icons/. No build step.
backend/    One FastAPI app: accounts and one folder per tool.
  app.py            Wires everything together and serves web/
  auth.py           Sign-up, login, sessions (Argon2, HttpOnly cookie)
  db.py             SQLite schema (users, sessions, intakes)
  migrations.py     Numbered schema changes for existing databases
  safety.py         Pilot readiness checks and signoffs
  private_files.py  Owner-only files and folders, on Linux, macOS and Windows
  settings_store.py Models, tool switches and defaults, set in the app
  operator_cli.py   Command-line setup, keys, backups, first administrator
  llm.py            Groq and Gemini calls, with fallback. ask(system, content, schema, tool)
  speech.py         Groq transcription/WAV speech; Edge neural question playback; optional Sarvam
  images.py         Upload checks (JPG/PNG, size)
  ratelimit.py      Limits on the public and costly routes, counted in SQLite
  addons.py         Whether each hackathon add-on may run (switch, key, sign-off, made-up patients only)
  opd/              OPD bookings, queue numbers, demo SMS outbox, slot QR login (behind DiagnoFast add-on switches)
  synthetic/        Made-up test data: seed_accounts.py (logins), diagnofast_data.py and diagnofast_eval.py (labelled
                    interviews and a scorer), diagnofast_links.py (waiting interview links for manual testing)
  config.py         Settings from environment / .env
  prescription/     analyzer.py, held.py (the answers while reminders are off), shorthand.py, intervals.py, medicines.py, routes.py
  diagnofast/       agent.py, red_flags.py, abha.py, recordings.py, routes.py, forms/*.json,
                    guidance.py + graph/ (question graph seed, prompt examples), graph_sync.py (Neo4j copy)
  records/          The shared patient record, access gate, audit, encrypted documents
  clinscribe/ lablens/ referralloop/ dischargecare/ reminders/   One folder per tool, each with its schema.sql
  careflow/         Activity timeline: event contract, outbox, delivery, routes
  integrations/     Optional Meko, YugabyteDB and Neo4j (graph.py) adapters, and AI run records
  patient_pack/     One searchable view of a patient's records, on Meko: render, sync, access, brief, routes
  tests/            pytest suite (no API keys needed)
pitch/      Pitch material.
datasets/, backend/storage/   Not in git (see below).
```

Pages: `index.html` (the public site, one catalogue of all 6 tools), `care.html` (the workspace,
where every tool runs), `*_hiw.html` info pages, the patient-facing `intake.html` and `slot.html`
(find an OPD booking from its QR code), neither needing an account, `privacy.html` and `login.html`.
`diagnofast.html`, `prescription_analyzer.html` and `dashboard.html` only redirect into the workspace.

The tool list has one source: `web/js/care/catalogue.js`, in the order of a visit. The rail and Home
read it. `index.html` repeats it by hand, and `test_site.py` checks that both agree.

## Run it

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
copy .env.example .env        # add the keys, see below
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload
.\.venv\Scripts\python.exe -m pytest backend\tests
```

Open <http://127.0.0.1:8000>. `python -m backend.operator_cli setup-local` creates demo accounts, and
`./start_local.sh` (macOS/Linux; makes the venv, installs, then runs the next command) or
`python -m backend.synthetic.serve` seeds 14 staff and 60 patient records (30 with logins) if they
aren't there yet, then starts the server (`seed_accounts` alone only seeds).
Data sources and the plan for a labelled test set: `docs/DATA_SOURCES_AND_EVAL_PLAN.md`.
The audit register and the ordered fix plan (issues I-xx, work items WI-xxx): `docs/AUDIT_AND_REFINEMENT_PLAN.md`.
Pick work from it, write the failing test first, and update its status table.
Staff accounts are **not** self-declared: a doctor stays pending until an organization administrator
verifies them, and the first administrator is only created from the command line.

Without keys the site still runs and the tools show a friendly error. The tests use fakes, so
they never need keys or network access.

**Keys:** a free `GROQ_API_KEY` and `GEMINI_API_KEY`, each in Settings or in `.env` (git-ignored). One is enough. Ask the project owner
for it. Never put a key in code, a test, a doc, a commit or a chat message.

## How the tools work, and why

### Prescription Analyzer (`backend/prescription/`)
**Medicine times, schedules and reminders are held for patient safety** (24 Dec 2026), behind the Settings switch
`features.prescription_reminders`, off by default. `settings_store.reminders_on()` is the only place that decides, and
it says no with real patient data, and in judge mode, whatever the switch says. An administrator of a verified
organization can turn the switch on, except in judge mode, where the server refuses it for everyone: the seeded
administrator's password is published, so any visitor can sign in as one. Off, `held.py` builds the `/read` and `/explain` answers
from a list of allowed fields: the prescription's own words, a purpose and one message. **No text the AI writes reaches
the patient:** it picks one code per medicine from a closed list (`held.PURPOSES`) and the page shows Curai's own
sentence. A code that is unknown, missing, repeated or for another name is `not_sure`, and so is every code when the
AI fails, so the doctor's words always show. Never replace this with AI wording and a filter: that was tried and
leaked. The page names every field we couldn't read, and shows the notes before the tick. **No sentence about an unread
field may tell a patient to wait before a dose, or to carry on a certain way** (think of nightly insulin, and of weekly
methotrexate with "how often" unreadable). The planning AI call isn't
made and `/calendar` is a 403. On, the
answers are what they were, faults included. Don't switch it on by default. Before real use, rebuild the schedule from
exact phrases a doctor has approved. The message and the purpose sentences are drafts until a doctor and a Hindi speaker approve them. Everything
below about schedules, days and the AI's "how to take" sentence describes the switch ON; tests of it use the
`reminders_on` fixture.

Handwriting reading is the risky part, so **nothing is explained until the patient confirms it**.
1. `/api/prescription/read` takes up to 4 photos of one prescription (front and back). A vision
   model (Gemini first, then Groq) returns a fixed structure, marking each field `clear`, `unsure` or
   `unreadable`. It's told never to guess. The fourth photo is read separately; `analyzer._merged` keeps both parts'
   overall notes and appointment dates, with the switch on or off.
2. With the switch on, `shorthand.py` decodes OD, BD, TDS, HS, SOS, BBF, `1-0-1`, `x x 1` and so on with plain rules,
   not AI. It returns nothing rather than guessing. A fixed schedule is withheld when the marks
   disagree with the written frequency, and SOS/PRN medicines never get a fixed time.
   `intervals.py` works out which **days** a medicine is for (weekly, alternate days, named days). A medicine
   whose wording it recognises gets a reminder on those days, never a daily one. **Wording it doesn't recognise
   still becomes a daily reminder** (misspellings, unusual phrases, the doctor's overall notes), so this isn't
   finished: see "Known gaps". Most AI sentences that give the wrong days are replaced, but not all.
3. `medicines.py` checks each name against a list of about 250,000 Indian medicines (rapidfuzz).
   Found, close ("Did you mean ...?") or not found. It only flags names. It **never changes** what
   was read. A "clear" name that isn't in the list is downgraded to "unsure". With no list installed
   (`CURAI_MEDICINE_LIST`, default under `datasets/`) every name is `unchecked`: the card says "We could
   not check this name against a list", the tool shows a banner (`medicine_list_ready` in the config,
   `names_checked` on the reading), and `/readyz` lists the warning `medicine_list_missing`. CI runs the
   real checker on `backend/tests/fixtures/medicine_list_fixture.csv`, which holds invented names only.
4. The patient ticks each medicine that matches their prescription, with their own photo beside each
   card (a local object URL, never uploaded again). Unticked or unreadable ones go to "ask your
   pharmacist" and **never reach the explanation step**.
5. `/api/prescription/explain` explains only the confirmed medicines, in the patient's language.
   It never changes a dose or suggests a substitute.

**The explanation is checked by rules** (`prescription/crosscheck.py`). Every number in the AI's "how to
take" sentence (digits in either script, fractions, English and Hindi number words) must be one the
prescription gives: an amount, a dose, times a day, or the course length. A sentence with any other
number is replaced by the prescription's own words (`directions_rejected`), and the rule-decoded
directions are shown beside every sentence. It compares numbers, not what each one counts, so it
catches a number nobody wrote, not a right number in the wrong place. An explanation for a medicine
nobody confirmed is dropped. **No course length is ever filled in:** with none written, the reminder
repeats with no end and says "No end date written, ask your doctor".

**One schedule.** `analyzer.build_schedule` is the only schedule: the explain response's `schedule` holds
the times of day, the as-needed and unscheduled lists and a plain `.ics` built from the same stretches.
`/calendar` returns the same thing for other reminder times. There are no links to a calendar site.

**The server never trusts the page for what was read.** `/read` keeps the reading for 24 hours
(`prescription_readings`, no photo, no doctor's notes) and returns a `reading_id` and, per medicine,
`confirmable`: the one readability rule (`analyzer.is_explainable`), which the page uses instead of a
rule of its own. `/explain`, `/save` and `/calendar` take `reading_id` and `confirmed` (the ticked
positions) and rebuild the medicines from the stored reading (`analyzer.confirmed_from`); a tick on a
medicine that isn't confirmable is a 422. Each explain and save stores the ticked set, `APP_VERSION`
(`backend/version.py`) and the models in `prescription_confirmations`. Don't add a route that takes
medicines from the browser.

The photo isn't stored. A consent box says it goes to outside AI services, and each agreement is stored in
`consent_records` with the version of the words (`backend/records/consent.py`).

### DiagnoFast (`backend/diagnofast/`)
- Six specialty forms live in `forms/*.json`: general medicine, dermatology, cardiology, orthopedics, ENT and pediatrics (no form builder).
- Reception creates a **one-interview link** for each patient. The patient needs no account. The
  link stops working when the interview ends, after 24 hours unopened, or 2 hours after it starts
  (`CURAI_DIAGNOFAST_LINK_HOURS`, `CURAI_DIAGNOFAST_INTERVIEW_HOURS`). Only a hash of each link is stored.
  A reload carries on at the current question. An answer is saved only if its question is still
  open, and the page's `answer_key` makes a retry return the stored reply instead of saving twice.
- `intake.html` without a token opens the self-service specialty grid when
  `DIAGNOFAST_KIOSK_DOCTOR_ID` names a verified doctor. New visits go only to that doctor;
  public callers cannot attach a chart, choose a doctor or fetch ABHA records. The kiosk is
  unavailable when unconfigured or when that doctor loses verification, except in demo mode,
  where it falls back to the first verified doctor. The kiosk and the patient routes are
  rate-limited (`ratelimit.py`).
- The patient chooses a language first, then reads three consent lines and taps "I agree". ABHA records
  are a separate yes or no. `/start` needs the current wording's version and stores the consent. The
  words live in `backend/records/consent.py`: change the words, change the version.
- The interview is a **controlled loop**, not a free-running agent. `agent.advance` runs each
  answer. The AI picks the next question and extracts fields. `agent.apply_turn` keeps the rules in
  code: only fields on the form are kept, required fields must be filled, and there's a maximum of
  12 questions. The AI never diagnoses.
- **Medicines and allergies are always asked.** The code keeps the last questions for them
  (`agent.HIGH_RISK_FIELDS`) and stores the patient's own words if the AI records nothing.
- **With the AI down the form finishes the interview**: `agent.advance` falls back to the form's own
  required questions in order and keeps each answer as said. The report then fails and the doctor reads
  the answers. A failure the patient can't fix shows a plain message and a "Tell reception" button,
  which marks the visit "Asked for help" in the queue (`POST /patient/{token}/help`).
- Urgent symptoms (chest pain, trouble breathing and similar) end the interview at once and send
  the patient to reception. Two layers check for them. First `red_flags.screen` runs plain rules on
  the answer in English, Hindi and romanised Hindi, skipping clearly negated symptoms; a match stops
  the interview without calling the AI, so it works even when the AI is down. If the rules find
  nothing, the AI's `urgent_symptoms` still can. The rules deliberately skip words that usually
  describe history (stroke, heart attack, epilepsy, food poisoning) and leave those to the AI.
  They score 100% on the frozen v1 set (`docs/BASELINES.md`), which only proves v1's own phrasings
  are handled. Tune on the dev split only, and never edit v1.
- An urgent stop tells the patient to go to the reception desk now (no word about seriousness), holds
  that screen for a minute, and alerts staff: a notification for the interview's doctor and the patient's
  clinicians, which every staff screen polls every 5 seconds (`GET /api/diagnofast/alerts`) and shows as
  a banner until someone marks it seen. "Tell reception" raises the same kind of banner.
- Voice: Edge neural voices read questions in Indian English (Neerja) and Hindi (Swara).
  `CURAI_NEURAL_TTS=0` disables this service. After an 8-second neural timeout, English
  can use Groq WAV and Hindi uses the browser. Browser voice and typing remain fallbacks.
- The two-column interview shows live browser recognition and optional answer chips. Recordings
  stop at 28 seconds. Where live recognition is unavailable or incomplete, Groq prepares a
  transcript preview. Patients edit and confirm before sending. Confirmed text wins over audio
  recognition; original audio is retained only when encryption is configured. Gemini is preferred
  for the next-turn field normalization, with the normal configurable provider fallback.
- A link can belong to a patient record. Its report then appears in that patient's chart for the
  care team, through the normal access gate and audit log. Recordings are encrypted with the
  document key ring (`recordings.py`). Without a key ring, no recording is kept.
- `abha.py` has one interface with a simulated version. The records stay flagged
  `is_demo_data`, and the workspace marks them "From ABHA (simulated)". The compact A4 printout doesn't yet.
  Real ABHA access needs ABDM sandbox approval, an exit review and a security audit.
- Doctors see a queue (urgent patients first) and a printable requisition: local intake barcode,
  demographics, reported ROS, provenance-labeled history, investigation suggestions for physician
  review, and a blank physician workspace. H*/L* require supplied measured values and ranges;
  unasked symptoms are never normal. Original answers and recordings remain expandable. Reports print on one A4 page; if entries do not fit, the printout explicitly says it is incomplete
  and directs the doctor to the full report, original answers and transcript on screen. AI output remains unreviewed
  until a doctor presses "Mark as reviewed" (`POST /intakes/{id}/review`, stored as `reviewed_by` and
  `reviewed_at`); the queue and the chart show which reports are reviewed. `diagnofast/validate.py` checks
  each report on view and flags, never changes: a NORMAL row must cite an answer with a negative
  (`evidence_turns`), an H*/L* row needs a number and a printed range, and no investigation may name a
  medicine or dose.

## Rules that must not be broken

**Patient safety**
- The AI never diagnoses, never changes a dose, never suggests a substitute medicine, and never
  tells a patient something is or isn't serious.
- Unreadable or unconfirmed medicines are never explained.
- Doctors stay in charge. Every clinical tool assists and never decides.
- The owner removed the page-wide "DEMO DATA" and pilot labels for the demo; only judge mode shows a demo note. ABHA is still simulated and no tool is clinically validated, so bring them back before any real use, and say so when presenting.

**Privacy**
- Use **made-up patients** only. No real patient data until privacy and security are reviewed.
- Never commit prescription photos, audio or databases. `.gitignore` covers `Prescriptions*.jpg`,
  `backend/storage/` and `*.db`. Check before you `git add`.
- Groq receives this data in the United States, with no signed agreement yet. Keep personal details
  out of test photos. See `docs/CLINICAL_GOVERNANCE.md`.
- Sarvam AI (optional, off) receives DiagnoFast audio, confirmed Hindi answers and text read aloud. Where
  it keeps data is unconfirmed (its pages conflict) and its terms train on API data by default. It runs
  only with its switch, a key and the `sarvam_terms` sign-off, and never with real patient data allowed.
  Say "may keep data in India, to be confirmed", never "stays in India".
- Meko has no signed agreement either, and states nothing about compliance. Patient packs stop when
  `ALLOW_REAL_PATIENT_DATA` is on. Don't remove that.

**Licences**
- **Never commit** the medicine dataset. It lives in git-ignored `datasets/`.
- The medicine dataset repo is MIT, but the data looks scraped from pharmacy sites, so its
  upstream permission is unconfirmed. Fine for a demo. Replace it before selling.

**Security**
- All SQL uses parameters. Passwords are Argon2. Session tokens are stored hashed.
- Every answer carries a content-security-policy (`backend/app.py`): strict for `care.html` and
  `intake.html`, and for the public pages each inline script is allowed by the hash of its text, worked
  out at start-up. Don't add inline event handlers, `<object>` tags or scripts from other sites. HSTS is
  sent when `CURAI_HTTPS=1`.
- A session ends after 30 idle minutes (`CURAI_SESSION_IDLE_MINUTES`, sliding, migration 14). The
  workspace marks requests made with no recent input as background (`X-Curai-Background`), so timed
  refreshes don't keep a session alive; a new timed request that is real use passes `active: true` to `api()`.
- Page text from patients and from the AI goes in with `textContent`, never `innerHTML`.
- Only `web/` is served. Don't add routes that serve other folders.
- Never log keys, patient text or full AI answers.

## Conventions

- Python 3.11. Match the style of the surrounding code, which is plain, with short comments that
  say **why**.
- New AI behavior goes behind a small function with a Pydantic schema, called through `llm.ask`.
  New speech behavior goes through `speech.py`.
- **Tests must not need keys or network.** Fake `llm.ask` and `speech` as the existing tests do. Put
  new tests in `backend/tests/` and run the whole suite before opening a pull request.
- The frontend is plain HTML, CSS and JavaScript. No framework and no build step. A new tool is a
  module in `web/js/care/`, one entry in `catalogue.js`, and the renderer in `app.js`. Its text goes
  through `h()`, and its colours come from the tokens in `care.css`. Only `intake.html` and
  `slot.html` still use `tools.css`. The public pages use the Webflow template in `index.css`.
- The browser checks in the repo (`backend/tests/browser/`) cover the microphone, CareFlow and the
  DiagnoFast report. You run them by hand; CI doesn't. After a UI change,
  test it in a real browser at desktop, tablet and phone widths.
- Don't add dependencies without a reason. `backend/requirements.txt` is the app. `backend/requirements.lock`
  pins every package for Linux and Windows and is what CI installs; after changing requirements, regenerate it with
  `uv pip compile backend/requirements.txt --universal --python-version 3.11 -o backend/requirements.lock` and run
  `pip-audit -r backend/requirements.lock`. CI (`.github/workflows/ci.yml`) runs the suite on both systems and the audit.
- A new tool's routes join the sweep in `test_security.py`. Add a real gate, not a list entry.
- Code and tests must work on both Windows and Linux. Protect sensitive files with
  `private_files.py`, because `chmod` does nothing on Windows. Pass `encoding="utf-8"` when reading
  text, because Windows otherwise uses cp1252.

## Hackathon add-ons (IIITD, `iiitd` branch)

`BUILD.md` is the plan; `docs/integrations/SARVAM.md` and `NEO4J.md` hold the sources. Hindi and English
(with Hinglish) stay the only languages. Every add-on is a Settings switch that starts off
(`settings_store.ADDON_SWITCHES`); off means the app behaves exactly as before, and the tests check that
the interview's AI request is byte-for-byte unchanged. Sarvam and Neo4j stop completely when
`ALLOW_REAL_PATIENT_DATA` is on (`addons.py`).

- **Sarvam** (`speech.py`): Saaras v4 speech to text in its `codemix` mode, never `translate` (the
  confirmed text is the record), then Groq Whisper. `question_audio` is Sarvam Bulbul, then Edge (demo
  only), Groq English, the browser. The Hindi voice is `aparna_hi_customer` with pace 0.9 and
  temperature 0.4, chosen as gentler than `ritu_hi_customer` at the owner's request. `translate_to_english` is Mayura on confirmed Hindi, run in the
  report job and shown beside the original, labelled "machine translation". Consent names Sarvam
  (version 2026-11-21) and can be read aloud; the new Hindi line still needs a Hindi speaker (WI-101).
- **Neo4j** (`integrations/graph.py`): one shared driver, named methods only, a fake in
  `backend/tests/fake_graph.py`. SQLite stays the record. `graph_sync.py` queues a reference with the
  change and re-reads SQLite; Neo4j gets IDs and coded terms only, and every word shown is re-read from
  SQLite after the access gate. With Neo4j off or down, the views come from SQLite.
- **Question graph** (`diagnofast/graph/questions_v2.json`, NOT clinically reviewed; one wording per question ID, because Neo4j merges on it): offered to the AI
  after `red_flags.screen`, only while room remains for the form's required questions. Red-flag nodes
  only add screening questions. `apply_turn`'s rules are unchanged.
- **Doctor-like interview**: known context with its source (ABHA is simulated and only ever confirmed),
  probes for vague answers, a Hinglish-aware tone, and examples. A doctor's suggested question becomes an
  example only after `operator_cli feedback-promote`. No fine-tuning until there is reviewed real data.
- **OPD** (`backend/opd/`): bookings with a queue number per doctor per day; a demo outbox that sends
  nothing and stores "[link hidden]"; a slot QR login (segno SVG) where a phone and a one-time code,
  shown on screen only in demo mode, list ONLY that slot's bookings with that number, masked. A name and
  a phone number are never a login. A finished booked link becomes a read-only status page for the day;
  the AI summary appears only after "Mark as reviewed".
- **Walk-ins**: Neo4j suggests a department to staff only; a person confirms before the patient sees one.

- **Referral network** (`referralloop/network.py`, `referrals.network_view`): referral changes queue a
  reference in `graph_items`; SQLite's `_network_scope` decides what is in scope; Neo4j only narrows it.
- **Medicine checks** (`backend/conflicts/`, `conflicts.medicine_checks`): reviewed DiagnoFast reports,
  saved (patient-ticked) prescriptions and active allergies only; exact names; "Possible conflict:
  check", never advice or another medicine. No salt matching: it needs a licensed drug database.
- The Neo4j copy runs on the 5-second delivery loop (`graph_sync.background_pass`); tests replace it.

Known gaps of the add-ons:
- **Hinglish urgent symptoms.** On the new dev-only Hinglish set the rules catch 4 of 20 urgent answers
  (negated, history and ordinary answers are all right). Saaras's `codemix` output mixes scripts, which
  the rules don't read. The AI's own urgent list is the second check. Fixing this means changing
  `red_flags.py`, which needs the owner's decision.
- **A false urgent stop from the AI.** In two end-to-end runs (22 Nov) a calm fever interview was stopped
  as urgent ("fever") on the turn where Gemini was rate-limited and Groq's `gpt-oss-20b` answered. Six
  replays on Gemini, with and without the add-on guidance, never flagged it. Likely the fallback model;
  unconfirmed (Groq was then rate-limited too). It errs safe but interrupts the patient.
- Sarvam speech to text (Saaras v4 codemix), Bulbul voices and Mayura translation passed a live smoke test
  on 22 Nov 2026 with made-up text. Neo4j 5.26 passed the live check (`backend/tests/live/test_live_neo4j.py`,
  13/13) against a local Docker server on 22 Nov 2026. To run it locally: Docker Desktop, then
  `NEO4J_URI`, `NEO4J_USER` and `NEO4J_PASSWORD` (8+ characters, never the example placeholder) in `.env`,
  `docker compose --env-file .env -f docker-compose.integrations.yml up -d neo4j`, `pip install -r
  backend/requirements-integrations.txt` (the driver), restart the server, turn on the Neo4j switch in
  Settings, then `python -m backend.operator_cli graph-rebuild`. The container has no data volume, so
  the copy goes when the container is removed; rebuild it from SQLite with the same command.
- Live tests are deselected by `pytest.ini`. Run them with `CURAI_LIVE_TESTS=1` and `-m live`.
- `test_patient_pack.py` used to fail now and then: the check for phone numbers also read the record's own random
  ID, and about 1 in 300 looks like a phone number. Fixed in `sync._send`. A record held for that reason before the
  fix stays held until `operator_cli pack-rebuild --patient <id>`.

## Features held for regulatory review

(Medicine times and reminders are held for a different reason, patient safety: see Prescription Analyzer.)

"Investigations to consider" in DiagnoFast and the patient-pack AI brief and questions are behind
Settings switches (`features.*` in `settings_store.HELD_FEATURES`) that start off, until a written
regulatory view arrives. Off means the API refuses them and nothing is stored or shown. Don't switch
them on by default.

## CareFlow

Events go through `backend/careflow/events.py`, never straight to a store. The outbox write shares the
transaction with the change, usually through the audit hook. Events hold no free text, so don't add
any: a new metadata key needs a reason. SQLite stays the record, and nothing flows back from MongoDB,
YugabyteDB or Meko. See `docs/integrations/`.

## Patient packs

One Meko datapack per patient, used as a search index. See `docs/integrations/PATIENT_PACKS.md`.

- A finished record is queued with `sync.enqueue`, in the same transaction. Only finished records go in:
  never a draft, a pending result, a transcript or an unconfirmed medicine.
- SQLite decides access, in `patient_pack/access.py`. Anything shown or given to the AI is read again
  from SQLite. Meko's text never reaches a prompt or a screen.
- Off by default, and stopped by `ALLOW_REAL_PATIENT_DATA`. There's no agreement with Meko, so made-up
  patients only.
- In demo mode every consent is recorded by default, marked `demo_default`, and the workspace has no
  consent panel. `care.consent_by_default` must stay false with real patient data. Before real use, the
  consent panel, the record of who opened a chart and the pilot warnings need bringing back.
- **FHIR export routes are live** (`GET /api/patients/{id}/fhir`, ClinScribe and LabLens exports), behind
  the normal access gate and audit log. Only ClinScribe shows an export button. The output is generic
  FHIR R4, not validated against ABDM profiles. See `docs/FHIR_MAPPING.md`.
- Clinical text never goes in Meko memory or conversations.
- Meko never returns a datapack slot, so live tests must not create them freely.

## Team workflow

- `main` is the shared, working version. **Don't commit to `main` directly.**
- Branch from `main` for each piece of work, one tool or feature per branch, named like
  `feature/lablens-trends` or `fix/intake-timeout`. Open a pull request into `main`.
- Run `pytest backend/tests` before opening it, and say what you tested by hand.
- Pull `main` into your branch often. Likely collision points are `backend/app.py` (router
  registration), `backend/requirements.txt`, `web/css/index.css` and `backend/db.py`.
- **Schema changes are migrations.** New tables go in a tool's `schema.sql`. A change to an existing
  table is a numbered step in `backend/migrations.py`, which runs once at start-up. Never ask anyone
  to delete a database.

## Where things stand (last checked 23 December 2026)

- **`iiitd` was the working branch** for the IIITD hackathon. The owner chose `main` as the base in December 2026, and
  `integration/iteration-1` holds the work waiting for approval to go there. It sits on top of `main` (the Curai rename
  and about 40 hardening changes, then the add-ons above). Until that
  is approved, `main` doesn't have the hackathon work or the fixes after it.
- **The name is Curai** (see "What it is"). The December 2026 rename covered text, `CURAI_*`
  settings, logger names, the cookie, the `X-Curai-Background` header and the logos
  (`web/icons/curai-logo.png` and `web/images/logo_inv.svg`, restored from the first Curai rename, at
  114 by 34). The Render service in `render.yaml` keeps the name `diagnosia` so its address doesn't
  change. Still saying Diagnosia: `BUILD.pdf` and parts of the decks in `pitch/`, which are binary,
  and the GitHub repository name.
- **Open work, in order:**
  1. **Meko memory per patient** (built on the old `main`). **The code is on no branch of this
     repository**, only this description, so get it from whoever built it first. Each finished pack record
     is also saved to the patient's datapack memory with `{"pack_item": id, "source_type": kind}`
     metadata; a question searches memory first, then the knowledge base, and re-reads every named
     record from SQLite; DiagnoFast's confirmed answers go in with the patient's name removed; briefs and
     questions are Gemini-first (`READING_TOOLS["patient_pack"]`). It added `memory_ids` and
     `memory_hash` to `pack_items`. Port it as **migration 21**, never 9: on `iiitd`, 9 is
     `intake_expiry_and_answer_key`, so a database that recorded 9 as `pack_memory` must not be opened
     by `iiitd`. Both branches changed the same files (`meko.py`, `patient_pack/*`, `settings_store.py`,
     `migrations.py`, `pack.js`, their tests), so merge by hand. This reverses the "clinical text never
     goes in Meko memory" rule below, for made-up patients only, at the Meko judges' request.
  2. **Line endings**, fixed by `.gitattributes`: the frozen files under `backend/tests/ai_eval/diagnofast/`
     must keep LF endings on Windows, or `test_the_frozen_files_match_their_recorded_hashes` fails. Never
     change the hashes instead. Checked in a clone with `core.autocrlf=true` on a Mac, not on Windows yet.
     A Windows checkout made before this keeps its old endings after a pull: with no unsaved changes there,
     delete that folder, `start_local.sh` and `scripts/render_start.sh`, then `git checkout --` the same paths.
  3. `docs/integrations/PATIENT_PACKS.md` must be updated with the memory port.
- **Test run time.** The full suite is about 2,200 tests: about 75 seconds on a Mac with 8 or more cores,
  split into four parallel runs. One earlier Windows run took 2.5 hours. Run single files while
  working and the full suite before a pull request.

## Known gaps and open work

- **A patient pack leaves out a prescription's marks and notes.** "OD" with the note "every Sunday only" goes in as "OD".
- **Non-daily medicines can still get a daily reminder when the reminders switch is on** (it is off by default). An independent check (23 December 2026) gave 474
  non-daily phrasings; 198 became daily, such as "wekly", "every 7-10 days", "सात दिन में एक बार" and "once a week"
  written only in the doctor's overall notes. So does methotrexate written only "OD": that needs a doctor-approved
  list of medicines that are normally weekly. **Daily medicines can also become weekly, which the older code
  didn't do:** "1 mon" (one month) is read as Monday, so amlodipine or insulin for "1 mon" is reminded on Mondays only,
  and "OD including Sundays" becomes Sundays only. This must be fixed before the switch is turned on for anyone real. A second, harder
  list of 508 gave 307 daily. A stricter version is on `fix/WI-A3-daily-only-when-understood`, but it failed review after three repairs:
  it can call a regular medicine such as insulin "only when needed", or end reminders early because of an unrelated note.
  Marks in Devanagari digits with no frequency ("१-०-०") give three doses a day, on every version. Don't use the reminders with
  real patients until this is settled.
- **A plain "Yes" with the AI down.** If the form's own urgent question (chest pain, breathlessness,
  fainting) is answered "Yes" or "हाँ", the interview carries on. `red_flags.screen` sees the answer, not
  the question. "I have chest pain" does stop it (I-70, WI-206).
- **No time zone is set.** "Today" is the server's date (`date.today()`, SQLite `localtime`), so on a UTC
  server the OPD day is one behind from 00:00 to 05:30 IST.
- **Older `diagnosia.db` databases aren't picked up.** Installs from `iiitd` or judge mode used that name and
  `DIAGNOSIA_*` settings. After the rename the app starts with an empty `curai.db` and no error, **and falls back to
  the development defaults: demo mode and default consent on, secure cookies off**, even where the old names said
  otherwise. Rename every setting before starting the new code there. Point
  `CURAI_DB` at the old file, or rename it, and rename the settings, above all `CURAI_DOCUMENT_KEY_FILE`:
  without the old key ring, encrypted documents can't be opened.
- **SQLite contention.** One writer at a time. A request that has written anything (an audit row
  counts) holds the lock until it commits, so routes should call `db.release(db)` before a slow outside
  call (AI, speech, Meko). **Not yet done** in DiagnoFast's `start_interview` and `answer`: they make the
  voice after writing and before committing, so with a slow voice service another save can get a 503.
  A lock not had within `CURAI_DB_BUSY_SECONDS` is a plain 503.
  `python -m backend.synthetic.load_test` measures it; the PostgreSQL threshold and numbers are in
  `docs/BASELINES.md`. Do the same in any new route that calls the AI after writing.
- **Hosting.** Netlify can't run this backend. The `Dockerfile` runs it on any container host with
  HTTPS and a disk at `/data`; `docs/DEPLOY.md` has the steps. One instance, one worker.
- **Judge mode** (`CURAI_JUDGE_MODE=1`, `backend/judge.py`): a public demo for the IIITD judges on
  Render's free tier (`render.yaml`, `docs/DEPLOY_RENDER.md`). `/demo/open?tool=<catalogue id>` starts a
  normal session for a seeded account (doctor07, a verified non-admin GP, for the five staff tools;
  patient007 for the Prescription Analyzer) and lands on that tool with patient007's chart open.
  `web/js/judge.js` points the home page's tool buttons at it. It needs demo mode on and real patient
  data off, or the app refuses to start; off, both routes are 404 / "off". AI limits are keyed per
  account and address while it is on. `backend/deploy_boot.py` seeds in the build (the free disk is
  wiped on every boot) and restores settings and the key ring at boot; the Sarvam sign-off is recorded
  only from `CURAI_SARVAM_SIGNED_OFF_BY`, which the owner sets. A visitor can still sign in by hand as the seeded
  administrator and change other settings, keys kept in Settings and staff accounts until the next restart
  (`docs/DEPLOY_RENDER.md` lists it). Never run it with real data.
- **The microphone needs HTTPS.** Browsers expose it only on `https` or `localhost`. A phone opening the
  laptop's `http://192.168.x.x:8000` gets no microphone at all (this was the "mic not working" report of
  22 Nov). For phones on the Wi-Fi, run `python -m backend.synthetic.serve --host 0.0.0.0 --https`
  (self-signed certificate, accepted once on the phone). The intake page now says why the mic failed.
- **Rate limits and the AI budget.** The kiosk, the patient interview routes, sign-up and login (per
  address), and every signed-in AI route (per account, plus a shared daily quota) are limited
  (`ratelimit.py`, counted in SQLite). `llm.ask` refuses once the deployment's daily tokens
  (`CURAI_AI_DAILY_TOKENS`) or spend (`CURAI_AI_DAILY_SPEND_USD`, priced from `CURAI_AI_PRICES`) are
  used up. Each AI attempt records its token counts; `operator_cli ai-usage --days 7` prints use and
  cost per tool. Speech transcription isn't counted in the token budget yet. Seeding scripts lift the
  limits for themselves with `ratelimit.suspended()`. Behind a reverse proxy,
  run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy>`, or every visitor shares the
  proxy's limit. Patient links can be guessed at only by luck (they're long random tokens).
- **Demo mode opens the kiosk.** With `DIAGNOFAST_KIOSK_DOCTOR_ID` unset, demo mode sends kiosk
  visits to the first verified doctor. Set it, or turn demo mode off, before real use.
- **Prescription reading varies between runs.** The same photo can read `Azu` one time and `Azee`
  the next, and a confident "clear" can still be wrong. The patient confirmation step is the safety
  net. **Read twice** is built as an experiment, off by default (Settings, `prescription.read_twice`):
  a second reading from the other provider, and `prescription/compare.py` marks every field the two
  disagree on as unsure, shows the other reading beside it, and never picks a winner. It doubles the
  reading cost. Measure it with `ai_eval/run_eval.py --twice` before switching it on.
- **Live on both, lightly.** A Hindi interview and a synthetic prescription work on Groq and Gemini.
  Reading quality on real handwriting and real Hindi speech is untested. Run `backend/tests/live/`
  with `CURAI_LIVE_TESTS=1` after changing a model.
- **Five tools use Gemini first** (`settings_store.READING_TOOLS`): prescription reading, explaining and planning the daily times, lab report reading, and the DiagnoFast interview turn, so patient interview answers go to Gemini first by default. Each has its own setting. The photo-reading choice came from a comparison on synthetic photos in `backend/tests/ai_eval/`. Re-run it when models change. `test_docs_match_code.py` fails if `docs/PLATFORM_SETUP.md` states a different count.
- **Model choice.** Each tool's Groq model is a setting, and Gemini has one model for the other tools. A
  failed call goes to the other provider, or providers take turns (`ai.strategy`). With one provider,
  a failed call is retried once. A DiagnoFast question times out at 45 seconds per provider.
- **Languages.** Hindi and English only.
- **ABHA** is simulated. **Regulation:** CDSCO's medical device software guidance (July 2026)
  may apply to clinical decision support. Get a regulatory review before any real use.
- **Cost** (rough, from measured tokens): about Rs 2 per prescription and Rs 2 to 2.50 per
  DiagnoFast intake, measured on the earlier Gemini setup. Re-measure on Groq before quoting prices.
- **Site text.** `terms_of_service.html` hasn't been reviewed for the new tools. The team section
  is owned by the project owner. Leave it.
- The earlier symptom-checker, prescription and BMI features are gone. Don't rebuild them.

## Things that look wrong but aren't

- Many tests patch `llm.ask`, `speech.speak` and the medicine list on purpose.
- `curai.in`, `support@curai.in` and `data-wf-domain="curai.in"` are the project's own domain and contact.
  The owner chose to keep the domain and contact. Don't "fix" them.

## Related

- **OptiKinesis** has its own repo: <https://github.com/HimalGarg/OptiKinesis>.
- Pitch: Mesa Venture League 2027 qualifier (video and optional deck). Material is in `pitch/`.
  Every statistic there has a source, and `pitch/MVL27_PITCH_STATS.md` lists numbers to avoid.
