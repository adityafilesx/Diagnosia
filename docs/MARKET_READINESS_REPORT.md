# Curai: market readiness report

> **Update, 24 December 2026.** Weekly and other non-daily doses (row A3) are **held, not fixed**. Medicine times and reminders are
> behind a Settings switch that is off by default and always off with real patient data and in judge mode. The faults remain with it
> on. Pillow 13.1.0, named below as the fix for CVE-2026-137940, was not on PyPI on 23 December. The rest is as first written.

23 December 2026. Research and audit only: no code was changed.

**How to read this.** Each section keeps three kinds of statement apart:

- **Verified in code**: I read the code or ran it. Line numbers refer to `origin/feature/rename-to-curai` (`f494432`) unless a line says `main`.
- **Research**: from outside sources, linked. "Vendor claim" means the company says so and nobody independent has confirmed it.
- **Recommendation**: my judgement.

The regulatory sections are my reading of the published texts, not legal advice.

---

## 1. The short version

**Curai is not ready for real patients.** The engineering is careful for its age, but five things block a pilot. I couldn't find numbers 1, 2 or 5 in your existing audit plan.

| # | Blocker | Why it stops you |
|---|---|---|
| 1 | **Weekly medicines become daily reminders.** "Methotrexate, once a week, 1-0-0, 4 weeks" produces 28 daily reminders. | Taking weekly methotrexate daily [can kill](https://pmc.ncbi.nlm.nih.gov/articles/PMC5871236). The fault is on `main` and on the branch. |
| 2 | **Google's terms forbid clinical use of Gemini.** Both the [Gemini API terms](https://ai.google.dev/gemini-api/terms) and the [Google Cloud terms](https://cloud.google.com/terms/service-terms) say so, and both bar services likely to be used by under-18s. | Five AI steps are pinned to Gemini first, and there is a pediatrics form. Moving to Vertex AI in Mumbai doesn't fix it. |
| 3 | **The Hindi speech engine is close to unusable on real consultations.** Whisper large-v3 had a [71.7% word error rate](https://arxiv.org/html/2512.10967v1) in Hindi on real Indian clinical interviews. | It is the default for DiagnoFast and ClinScribe. |
| 4 | **The safety fixes aren't on `main`.** 64 commits, including server-side medicine confirmation and the stronger note checker, sit on one unmerged branch. | Anyone running `main` runs the older, less safe product. |
| 5 | **A save can fail while the user is told it worked.** The database commit happens after the reply is sent. | I made a commit fail: the client got `200 {"saved": true}` and nothing was stored. |

**On beating competitors:** you won't beat all of them on all six tools, and trying would sink the company. EkaCare already sells a scribe, an EMR and live ABDM exchange, and the [National Health Authority has picked it](https://analyticsindiamag.com/ai-news/nha-selects-ekacare-for-ai-voice-scribe-in-public-health-facilities) for a voice scribe in public hospitals. What I didn't find is a competitor joining both ends of the visit: a voice interview while the patient waits, then a confirmed plain-Hindi explanation of the prescription afterwards. MedAppz advertises the first half.

**Recommendation:** lead with DiagnoFast and the Prescription Analyzer. Keep LabLens and ReferralLoop as supporting tools. Connect to someone else's scribe rather than racing them. Hold DischargeCare until it can handle medicines.

---

## 2. Part 1: what clinics and patients need

### 2.1 Doctors and staff

**Research**

- The "two-minute consultation" is real but thinly evidenced. The [BMJ Open review](https://eprints.soton.ac.uk/433421/) has four Indian data points of 1.5 to 2.3 minutes, none rated good quality, and at least three from public clinics. Say "about two minutes in busy public clinics", not "in India".
- Waiting is the opportunity. One Kolkata teaching hospital measured a mean wait of [98.6 minutes](https://doaj.org/article/eddf9f61ef654d8ea8c61cea48214dd9) against a 6.5-minute mean consultation (one hospital, conference abstract).
- Scribes help, modestly. In a [randomised trial of 238 US doctors](https://pubmed.ncbi.nlm.nih.gov/41497288/), Nabla cut note time by 41 seconds against 18 seconds with no tool. Microsoft DAX showed no significant difference.
- Scribes also err. A preprint audit of three commercial products found a verified failure in [31% of 565 notes](https://arxiv.org/pdf/2608.31017), mostly in allergies, medicines and patient identity.

**Verified in code**

- **Reception doesn't get the urgent alert.** An urgent stop tells the patient to go to reception, but the alert goes only to the interview's doctor and the patient's care-team clinicians (`diagnofast/routes.py:184-200`). A kiosk visit with no chart alerts the doctor alone. A coordinator can have their own verified account (`records/staff.py:26`), but to see the alert they'd have to join the patient's care team, which also opens the clinical record. The tempting shortcut is sharing the doctor's login, which breaks the audit trail.
- Hindi transcripts disable the note checker. Every statement comes back `not_checked` and needs its own tick (`clinscribe/verifier.py:253-257`). In a two-minute clinic, doctors will tick without reading.

### 2.2 Patients

**Research**

- In a Kolkata study of 380 people, [37% understood their prescription poorly](https://medicaldialogues.in/medicine/news/handwritten-prescriptions-pose-barrier-to-patient-understanding-indian-study-finds-150068), although 96% of the prescriptions were legible. **How often to take the medicine** was the least understood part. That is the case for the Prescription Analyzer, and why blocker 1 matters so much.
- Of 4,838 prescriptions at 13 Indian teaching hospitals, [39% were incomplete](https://ijmr.org.in/evaluation-of-prescriptions-from-tertiary-care-hospitals-across-india-for-deviations-from-treatment-guidelines-their-potential-consequences/), such as a missing dose or duration. Your rule of flagging gaps and never guessing is right.
- In one eye-care network, [38% of referred patients never arrived](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0325974). The main barriers were attitudes (60%), not money (12%).
- Across three public hospitals, only [31% of discharge notes held all four key items](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0230438), and only 25% of patients or carers understood them well. The study found **no link between discharge communication and readmission**, so don't promise fewer readmissions.

### 2.3 Regulation: medical device software

**Research.** The final [CDSCO guidance](https://cdsco.gov.in/opencms/export/sites/CDSCO_WEB/Pdf-documents/Guidance-document-on-Medical-Device-Software-under-MDR-2017.pdf) (CDSCO/MD/GD/MDSW/01/2026, 21 July 2026) turns on function, not on disclaimers:

- **Outside the rules:** hospital systems that only register, schedule, bill, or store and transfer patient information, and software that only stores, formats or communicates data.
- **Inside the rules:** software with a medical purpose, and it names triage. "To triage or identify early signs of a disease" counts as *driving clinical management*: Class C in critical situations, B in serious ones, A otherwise.
- Software used by laypeople without professional support in a serious situation may be treated as critical, which raises the class.
- A doctor's sign-off doesn't take software out of the rules. CDSCO's [2021 software list](https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2018/UploadPublic_NoticesFiles/Software.pdf) has Class C tools whose output a clinician must verify. It also puts a diabetes trend tool in Class B, the closest match to LabLens.
- None of your six tools is named in either document.
- Classes A and B are licensed by states, C and D centrally. Class A software that is neither sterile nor measuring needs registration only.

**My reading, tool by tool.** Get this confirmed in writing (your WI-112).

| Tool | Probably outside | Probably crosses the line |
|---|---|---|
| DiagnoFast | Recording answers, filling the form | Urgent-symptom routing (triage, up to **Class C**). "Investigations to consider". NORMAL and H*/L* flags. |
| ClinScribe | Turning speech into a note a doctor signs | Any suggested diagnosis or treatment. The guidance doesn't mention scribes, so ask. |
| LabLens | Reading and storing the lab's own values and range | Critical-value alerts, trend interpretation, plain-language meaning |
| Prescription Analyzer | Showing what was written | Explaining and scheduling medicines for laypeople. Interaction checks (**Class B or C**). |
| ReferralLoop | All of it | Nothing today |
| DischargeCare | Checklists and tasks | Symptom monitoring, readmission risk scores |

**The tension to plan for:** the features that would beat competitors (interaction checks, critical values, symptom monitoring) are the same ones that make Curai a regulated device. Build them behind switches that are off, as you already do for `HELD_FEATURES`.

### 2.4 Privacy: the DPDP Act

**Research**

- The main duties start around **13 May 2027**, 18 months after the [Rules](https://dpdpa.com/DPDP_Rules_2025_English_only.pdf) were notified. A proposal to shorten that was [never enacted](https://emergelegal.in/dpdp-act-tracker/).
- You need a separate, plain consent notice. After any breach, tell each affected person and the Board without delay, with details to the Board within 72 hours.
- Rule 8(3) requires personal data and processing logs to be **kept for at least a year**, then erased. That may clash with your choice to discard prescription photos at once, so ask the lawyer.
- [Penalties](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf) reach ₹250 crore for weak security, and ₹200 crore each for unreported breaches and for child-data violations.
- Sending data abroad is **allowed** under Rule 15, subject to government conditions. Data residency is a buyer's demand and a contract question, not yet a general legal ban.
- Clinics are exempt from verified parental consent when treating a child, but only for the child's health. Whether that covers Curai as a vendor needs a lawyer.

**Verified in code**

| Point | State |
|---|---|
| Consent words and versions stored | Done on the branch (`records/consent.py`) |
| Consent on behalf of a child | **Missing.** A pediatrics form exists, but nothing records which adult agreed, or their relationship. |
| Default consent | On whenever demo mode is on and real data is off (`records/care.py:24`) |
| Real-data switch | Off doesn't stop anyone typing real details. It is a policy, not a barrier. |
| Retention and purge | No purge job for answers, transcripts or reports (your WI-267) |
| Database | Stored in plain text. Only documents and recordings are encrypted. |
| Live speech in the browser | `intake.js:437-470` uses the browser's own recogniser. In Chrome that sends audio to Google, outside your provider list. |

**What each provider's terms say**

| Provider | Position |
|---|---|
| Google Gemini, API or Cloud | **Clinical use prohibited.** Under-18 services prohibited. Your readiness gate asks for a `gemini_agreement` sign-off (`safety.py:27`), but these terms mean an ordinary one won't do. |
| Groq | A [BAA exists](https://console.groq.com/docs/legal/customer-business-associate-addendum), and [zero retention](https://console.groq.com/docs/your-data) can be switched on. Stored data sits in the US. Its terms say output "should not be used for medical… advice", so get written confirmation. |
| Sarvam | Your own code notes that it trains on API data unless you opt out (`backend/addons.py:5`). Its site has described private and on-premise hosting, but the page I read is no longer up, so confirm with them. |
| Microsoft Edge voices | An unofficial endpoint with no agreement. Correctly limited to demo mode. |
| Meko | No agreement. Correctly blocked with real data. |

### 2.5 ABDM and ABHA

**Verified in code**

- `diagnofast/abha.py:24-30` gives **every** patient the same history: diabetes, high blood pressure, metformin and amlodipine. On `main` the doctor's screen has no "simulated" label. The branch restores it.
- `records/fhir.py` produces a `collection` bundle of generic FHIR. ABDM needs `document` bundles in its own profiles, currently [version 6.5.0](https://nrces.in/ndhm/fhir/r4/profiles.html), such as OPConsultRecord, PrescriptionRecord, DiagnosticReportRecord and DischargeSummaryRecord. Practitioner, organisation and medicine resources aren't exported at all.

**Research**

- Going live takes functional testing, a security audit by an approved auditor and committee approval. Third-party guides describe these steps and say 5 to 10 months; I couldn't confirm either officially. A [2022 NHA guideline](https://abdm.gov.in/strapicms/uploads/HIP_HIU_Guidelines_f85df336ec.pdf) lets a certified provider start with PDFs, but requires structured FHIR within a year.
- You don't have to build it. EkaCare [sells ABDM access by API](https://product.eka.care/s/for-developers/abdm-connect-api): a free tier, then ₹50,000 plus GST in prepaid credits. The catch is depending on a competitor.
- Scale is real: [25 crore OPD registrations](https://newsonair.gov.in/national-health-authoritys-scan-share-service-crosses-landmark-milestone-of-25-crore-opd-registrations/) through the hospital QR service by August 2026.

---

## 3. Part 2: the six tools against the market

Prices come mostly from directories and often disagree. Treat them as ranges, and check before quoting them.

### 3.1 DiagnoFast

| Competitor | What it does | Price |
|---|---|---|
| Infermedica | Symptom checking and intake by API, 20+ languages, listed as an EU Class IIb device. Hindi not confirmed. | By quote |
| Ada | Symptom assessment. [71% accuracy against doctors' 82%](https://about.ada.com/?p=1195), by its own account. | Enterprise |
| Phreesia | US check-in, forms, payments | Unpublished; one review says $150 per provider a month |
| Babylon | Collapsed in 2023. Its checker was criticised for unsafe advice and was never regulated as a diagnostic tool. | A warning, not a rival |
| MedAppz | Its site advertises pre-visit summaries, voice check-in calls, a scribe and [offline use](https://medappz.com/compare/eka-care) (vendor claim). The closest Indian overlap I found. | Not checked |
| Indian intake kiosks | MediKiosk and similar claim Hindi voice, ABHA QR and triage. No independent evidence found. | Unknown |

**Your edge:** nobody I found publishes accuracy for Hindi intake. Being first to publish honest numbers would be a real advantage.

**Verified in code**

- **Red-flag rules miss ordinary speech.** I wrote 36 deliberately hard phrases for real emergencies. The rules caught 7. This isn't an accuracy estimate, but the misses fall into patterns:
  - *Read as a denial:* "सीने में दर्द ठीक नहीं हो रहा" (my chest pain isn't getting better), "No relief from chest pain since morning". The negation patterns are too greedy (`red_flags.py:175-191`).
  - *Hinglish:* "mujhe chest me dard hai", "breathing mein problem ho rahi hai".
  - *No rule at all:* bleeding in pregnancy, snake bite, a baby who won't feed, sudden vision loss, black stools, pesticide poisoning.
- Your own baseline says the same: 4 of 20 urgent cases caught in Hinglish. The 100% score covers only the phrases the rules were written for.
- The AI is the second layer, but it stops the interview for **any** text it returns (`agent.py:199`). There's no check on category, and a false stop for "fever" is on record.
- With the AI down, the weak rules are the only safety net.
- 12 questions is tight. Orthopedics and pediatrics each have 10 required fields.
- `validate.py` accepts "NORMAL" if the cited answer contains any negative word, even about something else.
- **An abandoned kiosk stays open.** There's no inactivity timer. If a patient walks away, the next person sees their name and answers, and the link stays in the address bar (`intake.js:610`).
- A slow AI reply can keep a patient waiting 90 seconds: 45 for each of two providers.

**Build to win**

1. Fix the red flags. Only accept a denial directly tied to the symptom, add Hinglish pairs, add the missing categories, and have a doctor sign the list.
2. Limit the AI's urgent stop to a fixed list. Anything else becomes "please check" for staff.
3. Replace the speech engine (section 3.2), and publish error rates by language and noise level.
4. Send alerts to the front desk, and add a kiosk timeout and a guardian step for children.
5. Aim for one number that sells: consultation minutes saved, measured in a pilot.

### 3.2 ClinScribe

| Competitor | Strength | Price |
|---|---|---|
| **EkaScribe** | [10 languages, speaker separation, custom templates, streaming, FHIR output](https://developer.eka.care/docs/scribe/overview.md) | About ₹1,499 a month or ₹19,999 a year |
| NHA Voice Scribe (EkaCare) | Public hospitals, embeds in their systems | No price found |
| HealthPlix HALO | [Built on Sarvam speech](https://www.sarvam.ai/stories/healthplix), inside an established EMR | Bundled |
| Heidi | Very wide language list, strong templates | Free tier; about $40 to $150 a month |
| Freed | Simple, for small practices | [$39 to $119](https://www.getfreed.ai/pricing) a month |
| Nabla | Best trial evidence | About $119 a month |
| Abridge, Dragon Copilot | Deep Epic integration, evidence links | Roughly $200 to $800 a month |

**How speech engines do on Indian clinical audio**

| Engine | Hindi, [independent study](https://arxiv.org/html/2512.10967v1) | Hindi, [EkaCare's test](https://huggingface.co/ekacare/parrotlet-a-2.5-pro) | Hindi medical terms kept (EkaCare's test) |
|---|---|---|---|
| Whisper large-v3 (**your default**) | 71.7% wrong | 52.3% wrong | 47% |
| Sarvam (Saarika 2.5 / Saaras v3) | 39.0% | 21.6% | 77% |
| Gemini (2.5 Pro / 3.1 Pro) | 18.5% | 19.1% | 88% |
| Parrotlet-a 2.5 Pro | not tested | 18.2% | 89% |

"Wrong" means word error rate, which also counts extra words. The two tests use different recordings and scoring, so compare within a column only. The independent audio was psychiatric phone interviews, and EkaCare's results are for its own model. Even so, both put Whisper far behind.

**Verified in code**

- No speaker separation. Someone must pick the speaker by hand, and the default is "unknown".
- **Speaker labels can be wrong.** Audio goes up in 25-second pieces, and each piece takes whichever speaker is selected when it *ends* (`clinscribe.js:74`). A piece with both voices gets one label.
- **A failed upload is lost for good.** The browser drops the audio and asks the doctor to retype it (`clinscribe.js:71-78`). There's no retry and no warning on leaving the page.
- Notes can name the wrong AI model. The configured model is saved, not the one that answered (`clinscribe/routes.py:318`), so a fallback misstates the medico-legal record.
- Two templates only. Notes come out in English, with no patient summary and no addendum after signing.
- **Your real strength** is the checker in `verifier.py`: doses, units, sides, denials and medicine names, each compared with the cited line. After the 31% finding above, that is worth selling. It just doesn't work in Hindi.

**Recommendation: integrate, don't race.** EkaScribe's interface follows an [open scribe protocol](https://developer.eka.care/docs/scribe/protocol/overview.md). Accept transcripts through it, then add what they lack: your checker, and the DiagnoFast interview as context. Fix the lost audio and the model name first.

### 3.3 LabLens

| Competitor | Strength |
|---|---|
| Dr Lal PathLabs [Smart Report](https://lalpathlabs.com/about-smart-report) | Doctor-curated explanations inside health packages |
| PharmEasy [Swasth.AI](https://pharmeasy.in/blog/introducing-swasth-ai-your-personal-ai-assistant-for-smarter-health-insights-on-lab-reports/) | Plain summaries in Hindi and English |
| Tata 1mg | Trend views, from weak evidence |
| [Eka's document parser](https://developer.eka.care/docs/models/medical-document-parsing.md) | PDFs and photos to structured data with LOINC codes |
| Healthians, Apple Health, Guava | I found no reliable evidence on their lab features |

The labs' tools explain their own reports. Reading *any* lab's report into one record is the gap you can fill.

**Verified in code**

- **No critical-value handling anywhere.** A potassium of 7.1 looks like any other high result.
- **Pages are dropped silently**: after page 9 for scans and page 30 for text (`extract.py:28-29`). A missing page looks like a complete report.
- A PDF mixing text and scanned pages is read as text only, so the scans are missed without notice.
- "Registered On" or "Report Date" can be taken as the collection date (`parser.py:52-56`), which bends every trend.
- 49 tests are recognised. LOINC codes are your own proposals, not checked against a release.
- No explanation for patients. Scan accuracy has never been measured on real reports.
- **Done well:** results stay beside the original until a person confirms them, and unread lines are shown.

**Build to win:** never drop a page silently, read mixed PDFs page by page, add a doctor-approved critical list (switched off until reviewed), then plain-Hindi "what this test measures" text written once by a doctor, not generated.

### 3.4 Prescription Analyzer

| Competitor | Strength |
|---|---|
| Tata 1mg, PharmEasy, Apollo | Upload, then a pharmacist checks. Built to sell medicines, not explain them. |
| EkaCare | Handwriting models trained on Indian documents, with [open weights](https://huggingface.co/ekacare/parrotlet-v-2.5-pro) |
| Google Lens, Medisafe | I found no evidence on Indian handwriting or Hindi reminders |

**Research.** The best test available, [RxScribe Bench](https://arxiv.org/pdf/2609.13280), ran 200 real Indian prescriptions through four leading models. **The best scored 58 out of 100 on medicines**, and every model invented 2 to 4 items per prescription. Your 23 out of 23 came from synthetic photos your own notes call "easier than real ones". Expect far worse on real ones.

**Verified in code**

- **Weekly and alternate-day dosing becomes daily (blocker 1).** `resolve_slots` (`analyzer.py:368-389`) trusts "1-0-0" or "OD" and ignores "once a week", "weekly", "on Sundays" and "alternate days". The calendar code only knows `FREQ=DAILY` (`analyzer.py:310`). With no written duration, the branch's reminder **never ends**. I ran this through the full schedule builder on both versions, and no test covers it.
- "2 drops OD" becomes "Once a day". For eye drops, OD can mean the right eye.
- QID, EOD, Q6H, "x 5/7", "1½-0-1" and Hindi digits aren't handled properly.
- A wrong name that happens to be a real medicine is reported as "found". Nothing checks that the strength exists for that brand.
- Read-twice (`compare.py`) is a good idea, but it is off and unmeasured.
- The interaction check (`backend/conflicts/`) compares names, not ingredients. A penicillin allergy wouldn't flag Augmentin. It is staff-only and off.
- The medicine list is scraped with unknown permission. It isn't in the repository, so a fresh install has no name check.
- **Done well:** nothing is explained until the patient confirms it, and on the branch the server enforces that.

**The licensing problem now has a likely answer.** The government launched a [National Drug Registry](https://medicaldialogues.in/news/industry/pharma/health-ministry-launches-drug-registry-to-standardise-medicine-data-174015) in June 2026, with 123,000 brands, 10,000 generics and open interfaces. NRCeS also publishes an [India drug extension](https://www.nrces.in/standards/snomed-ct) for SNOMED CT, under an [affiliate licence](https://www.nrces.in/faqs) that is reportedly free in India. Check the registry's terms, then retire the scraped list. Both tie brands to ingredients, which real allergy and duplicate checks need.

**Build to win**

1. Weekly dosing: recognise it, schedule it weekly on a named day, and show a warning. If unsure, schedule nothing.
2. A pictorial schedule (sun, noon, moon) with audio. Patients in the Kolkata study asked for pictures and local languages.
3. WhatsApp reminders. A utility message costs [about ₹0.115](https://www.business-standard.com/world-news/whatsapp-business-pricing-changes-from-today-what-indian-firms-should-know-126100100165_1.html) before tax.
4. Real handwriting tests before any accuracy claim.

### 3.5 ReferralLoop

| Competitor | Strength | Price |
|---|---|---|
| ReferralMD | Referral tracking, loop-closure analytics | About $100 to $299 per provider |
| Luma Health | Patient messaging with referral features | About $99 to $600 |
| Health Gorilla | US record exchange | Not found |
| Practo Ray | Clinic software; I found no closed-loop referral feature | About ₹1,000 to ₹4,000 a month |

I found no strong closed-loop referral product for small Indian clinics. In one large US system, only [35% of referral attempts](https://pubmed.ncbi.nlm.nih.gov/29532299/) ended in a documented appointment.

**Verified in code**

- **The specialist must already be on Curai.** Otherwise the destination is just typed text (`referralloop/routes.py:71`), with no way to send, reply or upload.
- The first overdue date creates one task (`chase_overdue`, line 208). Nothing repeats or escalates per referral.
- Patients get no automatic reminders.
- The DiagnoFast report, signed note and labs aren't attached automatically.

**Build to win:** a one-time secure link, opened with a code, where any specialist can accept, book and send back an outcome without an account. Add a context packet the referring doctor ticks together, and three patient nudges on WhatsApp. This is a small build, sits outside device rules, and spreads Curai to new doctors.

### 3.6 DischargeCare

| Competitor | Strength |
|---|---|
| SeamlessMD | Post-surgery monitoring. Claims [20% to 67% fewer readmissions](https://seamless.md/blog/kingston-health-sciences-centre-reduces-length-of-stay-readmissions-and-ed-visits-with-seamlessmd) (vendor case studies). |
| [DischargeX](https://www.dischargex.in/), [MedMedha](https://medmedha.com/), Rivara | Indian tools that *write* the summary, quickly and for insurance |
| GetWell, Dina | I found no usable evidence in this research |

Indian tools serve the hospital's paperwork. Nobody I found serves the family afterwards in their own language.

**Verified in code**

- **There are no medicines in it.** No field, no before-and-after comparison, no reconciliation.
- A discharge can be approved with only a problem list, an emergency contact and one instruction (`dischargecare/routes.py:377-385`). It never asks about medicines.
- Everything is typed by hand. Nothing reads a discharge summary, and instructions aren't translated.
- No symptom check-ins after discharge.

**Recommendation:** freeze this tool until it has a medicines list (continue, changed, stopped, new) that must be completed before approval. A discharge tool without medicines is worse than paper, because it looks complete.

---

## 4. Part 3: code audit

### 4.1 Branches

| Branch | State |
|---|---|
| `feature/rename-to-curai` | **64 ahead of `main`, 0 behind.** A clean fast-forward: 169 files, +15,878, −2,307. |
| `iiitd`, `feature/render-judge-mode` | Earlier points on the same line. Fully contained. |
| WI-211 to WI-272 | All contained. WI-263 is there under a different commit. |
| `docs/readme-refresh`, `fix/windows-key-file` | Not contained. Old, and probably superseded. Check, then delete. |

**Test runs today** (no browser or live AI tests)

| | Passed | Failed |
|---|---|---|
| `main` | 1,537 | 0 |
| Branch | 2,076 | **12** |

The 12 failures are a dating problem, not a product fault: `test_slot_login.py` and `test_opd_bookings.py` use fixed dates in November 2026, now past. They will fail CI until fixed.

The booking, Sarvam, Neo4j and judge-mode add-ons come with the merge. They are off by default, which I consider acceptable.

**Already on the `iiitd` line:** OPD slots, bookings, queue numbers, walk-ins, a staff-only department suggestion and a patient status page. The base is good. Missing: SMS sending (codes appear on screen in demo mode only, and otherwise return 503), billing and front-desk access.

### 4.2 Database and scale

| Severity | Finding | Where |
|---|---|---|
| **Critical** | The commit runs after the reply. A failed commit still tells the user it saved. | `db.py:81-88`. `auth.py:79` already works around it for sessions. |
| Medium | While a clinician has any unread notification, each 5-second alert check scans every interview. The join glues text together, so the ID index can't be used. | `diagnofast/routes.py:206-214` |
| High | The doctor's queue is unindexed and has no page limit. | `diagnofast/routes.py:333-339` |
| Medium | 46 foreign keys have no index, including the patient links on notes, labs and allergies. | Measured on a fresh database |
| Medium | Background jobs live inside the web process, so only one worker can run. | `app.py:142-169`, `Dockerfile:34` |
| Medium | Upgrades leave plain-text copies of the whole database and never delete them. | `migrations.py:229` |

Releasing the write lock before AI calls is done well across the routes I checked.

**PostgreSQL:** move when you add a second clinic or a second worker, not before. The queries are hand-written SQL, so budget real effort. Skip YugabyteDB, which solves a problem you don't have.

### 4.3 AI and speech

| Severity | Finding | Where |
|---|---|---|
| **Critical** | Gemini is first choice for five steps, against its terms. | `settings_store.py:36-45` |
| **Critical** | Whisper is the Hindi default. | `settings_store.py:91` |
| High | **No approved Hindi voice exists for real use.** Edge is demo-only, Groq speaks English only, and Sarvam is blocked with real data. That leaves the phone's own voice. | `config.py:155`, `addons.py:24` |
| High | One language is fixed per session, so mixed Hindi and English does badly. | `speech.py` |
| Medium | Transcription isn't counted in the budget. Replies that fail to parse aren't counted either. | `speech.py:166-186`, `llm.py` |
| Medium | The spending cap is off until prices are configured. | `CURAI_AI_PRICES` |
| Medium | Calls block for up to 120 seconds with no streaming, each holding a server thread. | `llm.py:47` |

### 4.4 Security and privacy

| Severity | Finding | Where |
|---|---|---|
| High | **Anyone can exhaust the server's memory.** Only file uploads must state their size. I sent 60 MB of JSON in chunks to the public login route and the server read it all. | `app.py:266-273` |
| High | No two-factor login and no password reset or change. | `auth.py` |
| High | No clinic boundary. Records are protected by care team only, and every clinician on the team gets full access. | `records/access.py` |
| Medium | Ten wrong passwords lock an account, so an outsider can lock a doctor out. | `auth.py` |
| Medium | Sign-up reveals whether an email is registered. | `auth.py:216-220` |
| Medium | The container trusts any forwarded address, so rate limits can be dodged if it is reached directly. | `Dockerfile:16` |
| Medium | Audit rows are guarded inside the app only. Someone with file access could alter them. | WI-286 |
| Medium | Without the encryption key file, lab uploads fail and recordings are quietly dropped. | `CURAI_DOCUMENT_KEY_FILE` |
| Low | Pillow 13.0.0 has CVE-2026-137940, [fixed in 13.1.0](https://security-tracker.debian.org/tracker/CVE-2026-137940). 13.1.0 was not on PyPI on 23 December 2026, so there is nothing to upgrade to yet. It affects `ImageMath`, which you don't use, but it will fail your CI audit. | `requirements.lock:89` |
| Low | No `Permissions-Policy` header, so the microphone isn't restricted by page. | `app.py` |

**Good news on injection:** in the workspace and interview pages I found no place where patient or AI text becomes HTML. Everything goes through text nodes. Cross-site checks, Argon2 and hashed tokens are sound.

### 4.5 Frontend

| Severity | Finding | Where |
|---|---|---|
| High | **Requests never time out.** On weak 3G the patient sees "Please wait" indefinitely. | `care/ui.js:46`, `tools.js:6` |
| High | Kiosk has no inactivity reset. | `intake.js` |
| High | Failed scribe audio is discarded. | `clinscribe.js:71-78` |
| Medium | An expired session jumps straight to login and loses typed text. | `care/ui.js:50-53` |
| Medium | No offline support at all: no service worker, no saved drafts. | `web/` |
| Medium | The public site ships a 900 KB script and 7 MB of images, some over 800 KB each. | `web/js/index.js`, `web/images/organs/` |

**Done well:** a retried interview answer is saved only once, a reload resumes at the same question, focus moves on page change, errors stay until dismissed, and phone layouts exist. I read this in code and didn't run it in a browser.

### 4.6 Testing

- **`needs_key` is broken on `main`:** `test_live_services.py` calls it on lines 36, 42 and 67 but never defines it, so live Groq tests crash. Fixed on the branch.
- No real handwriting, noisy Hindi audio or real multi-page lab PDF is measured anywhere.
- Browser tests exist but don't run in CI. Three scripted journeys would cover most of the risk: an urgent stop, a prescription confirmation and a signed note.
- Tests that use today's date will keep breaking. Fix the clock in tests.

---

## 5. Part 4: what to do, in order

### P0: before any real patient

1. Merge the branch.
2. Stop weekly doses becoming daily.
3. Commit before replying.
4. Take clinical text off Gemini, or get Google's written permission.
5. Replace the Hindi speech engine.
6. Fix the red flags, with a doctor's sign-off.
7. Send urgent alerts to the front desk, and add a kiosk timeout.
8. Limit request sizes.
9. Replace the scraped medicine list.
10. Add two-factor login and password reset.
11. Get the written regulatory view and a data-protection review.

### P1: to beat competitors

| Tool | The one upgrade that matters most |
|---|---|
| DiagnoFast | Published Hindi and Hinglish accuracy, with measured minutes saved |
| Prescription Analyzer | A picture-and-audio schedule, and WhatsApp reminders |
| ReferralLoop | A secure link for outside specialists |
| LabLens | Any lab, every page, nothing silently dropped |
| ClinScribe | Plug in another scribe and check its notes |
| DischargeCare | Medicine reconciliation, or stay frozen |

### P2: add-ons

| Add-on | Verdict |
|---|---|
| WhatsApp and SMS | **Yes, first.** `reminders/adapters.py` already has the slot. Keep the message neutral, with a link and nothing clinical. |
| OPD queue and booking | **Yes.** Mostly built. Finish it with front-desk access. |
| ABDM | **Yes, later.** Start with ABHA lookup, and compare building with buying. |
| Clinic isolation | **Before the second clinic.** |
| Saved drafts on weak networks | **Yes.** Keep a full offline app for later: patient data on shared tablets is its own risk. |
| Billing | **No.** EMRs own it. Integrate instead. |
| Pharmacy and lab partners | **Later.** Selling medicines would undermine the neutral explanation. |
| UHI and e-Sanjeevani | **Not now.** I found no evidence a small clinic needs them. |

---

## 6. Roadmap as pull requests

Size: S is a day or two, M about a week, L several weeks, for one developer. WI numbers point to your existing plan.

### Phase A: consolidate and harden

| PR | Work | Done when | Size |
|---|---|---|---|
| A1 | `fix/opd-test-clock`: fixed clock in the 12 date-bound tests. Pillow to 13.1.0 when PyPI has it. | Branch suite passes on any date | S |
| A2 | Merge `feature/rename-to-curai`. Tag `main` first. Delete contained branches. | `main` passes on Linux and Windows | S |
| A3 | `fix/non-daily-dosing`: weekly, alternate-day, named-day and monthly rules. Unknown means no schedule. | Methotrexate "once a week 1-0-0" gives a weekly reminder and never a daily one | M |
| A4 | `fix/commit-before-reply`: `Depends(get_db, scope="function")` or an explicit commit | A forced commit failure returns 500 | S |
| A5 | `fix/request-size`: count bytes as they arrive, for every type | 60 MB chunked JSON returns 413 early | S |
| A6 | `feature/front-desk-access`: coordinators in the doctor's organization see the queue and alerts, not records | A coordinator gets an urgent alert, and chart access is refused | M |
| A7 | `fix/kiosk-timeout`: warn, then clear. Remove the token from the address bar. | A walk-away shows the start screen within 2 minutes | S |
| A8 | `fix/request-timeouts`: time limits, a retry button, and text kept through login | A stalled network shows a message within the limit | S |
| A9 | `fix/scribe-audio`: hold and retry failed pieces. Label speakers correctly. Record the model that answered. | Dropping the network mid-visit loses no audio | M |
| A10 | `perf/indexes`: foreign keys, queue, alerts. Page the queue. | No full scan in the alert or queue plan | S |
| A11 | `feature/account-security` (WI-281): two-factor, reset, softer lockout | An outsider can't lock a doctor out | L |
| A12 | `chore/backup-hygiene`: encrypt and expire upgrade copies | No plain-text copy after 7 days | S |

**Leave Phase A when** `main` is the only version, all P0 code faults are closed, and a restore has been tested.

### Phase B: clinical and AI quality

| PR | Work | Done when | Size |
|---|---|---|---|
| B1 | `feature/provider-policy`: list what each provider may receive. Refuse Gemini for clinical text. | With real data on, no clinical call can reach Gemini | M |
| B2 | `eval/speech`: 100+ consented or acted clips in Hindi, Hinglish and English, quiet and noisy | Error rates and medicine-name recall published per engine | L |
| B3 | `feature/speech-engine`: add the winner. Try Parrotlet-a on an Indian server and privately hosted Sarvam. | Beats Whisper on B2 and has signed terms | L |
| B4 | `fix/red-flags-v2`: denials, Hinglish, missing categories, fixed AI list | A new blind set, written by a doctor, meets a target they set | M |
| B5 | `eval/prescriptions`: 200 real, de-identified photos with permission. Score invented items separately. | Results published, and read-twice switched on or removed | L |
| B6 | `feature/drug-registry`: National Drug Registry and SNOMED drug data. Drop the scraped list. | Licence on file, and fresh installs check names | L |
| B7 | `fix/lab-pages`: mixed PDFs, no silent drops, correct collection date | A 40-page file says exactly what wasn't read | M |
| B8 | `feature/hindi-note-check`: check numbers, units and medicines across languages | Hindi notes no longer need a tick on every line | L |
| B9 | `feature/guardian-consent`: who agreed, relationship, version | A child's visit can't start without it | S |
| B10 | `ci/browser-journeys`: three journeys on every pull request | A broken urgent stop fails CI | M |

**Before B3:** the Parrotlet-a licence is Google's Health AI terms, not open source, so have it read. Parrotlet-v, the document model, is Apache 2.0 and worth testing in B5 and B7 as the replacement for Gemini.

**Leave Phase B when** every AI step has a measured error rate on realistic Indian data, a doctor has signed the red-flag list, and the regulatory view is in hand.

### Phase C: differentiation and scale

| PR | Work | Done when | Size |
|---|---|---|---|
| C1 | `feature/whatsapp`: templates, opt-in, opt-out, delivery status | A neutral reminder arrives, and "stop" works | M |
| C2 | `feature/visual-schedule`: pictures, Hindi audio, print | Patients in a small test restate their schedule correctly | M |
| C3 | `feature/external-referral-link` and context packet | A specialist without an account returns an outcome | L |
| C4 | `feature/referral-nudges`: patient reminders and repeat escalation | An ignored referral reaches a named person | M |
| C5 | `feature/scribe-import`: accept transcripts through the open protocol | An outside transcript is checked and signed in Curai | M |
| C6 | `feature/discharge-medicines`: continue, change, stop, new | No approval without a completed list | L |
| C7 | `feature/abdm-documents`: version 6.5.0 profiles with an automatic validator | All exports pass in CI | L |
| C8 | `feature/abdm-live` (WI-284): sandbox, security audit, exit | Sandbox exit granted. No ABDM claim before that. | L |
| C9 | `feature/clinic-isolation` with PostgreSQL (WI-280, WI-285) | A cross-clinic access test fails closed | L |
| C10 | `feature/interaction-checks`, off until approved | Penicillin allergy flags Augmentin, and a licensed source backs it | L |

---

## 7. Decisions only you can make

1. **Focus.** Do two tools lead, with the scribe integrated rather than built? The roadmap assumes yes.
2. **Gemini.** Replace it, or ask Google for written permission? I'd replace it.
3. **Regulation.** Do you accept that urgent-symptom routing may make DiagnoFast a licensed device? Removing it would be safer legally and worse for patients.
4. **EkaCare.** Supplier, rival or both? Their ABDM access and open models would save months, but create dependence.

---

## 8. What I didn't check

- **Nothing was run in a browser, and no live AI calls were made.** Interface findings come from reading the code.
- I read CareFlow, patient packs, the Neo4j add-on and most reminder routes lightly or not at all.
- The red-flag test used 36 phrases I wrote to be hard. It shows gaps, not a miss rate.
- Evidence was thin or missing for Healthians, Apple Health, Guava, Medisafe, Google Lens, Health Gorilla, GetWell, Dina and UHI.
- Most competitor prices come from directories. EkaCare, Heidi and Abridge figures conflicted between sources.
- **The market and accuracy evidence had one pass, not three.** The deep-research run put 25 claims through independent checkers, and 23 survived. All 25 were about regulation. I gathered the competitor, clinical and speech findings from the linked sources, but nobody cross-checked them.
- I read the CDSCO text and the Google and Groq terms directly. ABDM steps and the drug registry come from secondary reports.
- Every tool-to-device-class mapping is my inference. Medical record retention periods, the Telemedicine Guidelines and WhatsApp's health-content rules weren't confirmed at source.
