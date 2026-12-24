# Curai Studio

Studio lives at `/studio/`. The original site is still at `/`. The two interfaces use
the same accounts, permissions and data. Use the synthetic server and fictional
records. This design review does not validate medical performance.

## Phase 1 · Audit

The baseline is the Studio implementation on `main` at `fda7b47`. Paths below
start at the repository root. The observations combine source inspection with
desktop and phone captures. They are design findings, not clinician interview data.

| Screen and source | Frontend finding | Workflow consequence |
| --- | --- | --- |
| Shared styles · `web/studio/public.css`, `web/studio/studio.css`, `web/css/tokens.css` | Platform-dependent fonts, non-standard weights, heading tracking down to −0.068em and several conflicting mobile heading rules. The inherited faint token #6b7d79 is below 4.5 on white. | Focused headings look like links. Identifiers, dates and names lack distinct typography. The faint color should never carry critical information. |
| Home · `web/studio/index.html`, `public.css`, `landing.js`, `art.js` | nth-child selects pastel backgrounds. The canvas redraws thousands of points on a timer. Measured scroll targets also move. Disabling motion removes minimum heights, jumping the page. The cards have no stagger. | Visitors see an abstract shape before they understand the clinical task. Opening a card immediately requests sign-in. Mobile navigation loses links. |
| Sign-in · `web/studio/login.html`, `signin.js`, `web/js/login.js` | A large animated panel competes with the form. Switching to registration focuses first name before role. The busy state lacks a status label. The guest profile probe returns 401. | Staff can miss the account type selector. A waiting user has no explanation for a disabled button. |
| Dashboard · `web/studio/care.html`, `workspace.js`, `web/js/care/home.js` | Small, nested queue tiles, duplicated search affordances and little numeric hierarchy. Failed counts and zero counts both lack a number. | A failed lookup can be confused with a quiet waiting room. Search, patient context and urgent work must remain visible. |
| DiagnoFast · `web/studio/workspace.js`, `web/js/care/diagnofast.js` | New interview targets the last layout child. Simulation is only a placeholder. The form is one long column. | Adding a sibling can break navigation. Typing hides the simulated status of ABHA. |
| ClinScribe · `web/studio/studio.css`, `web/js/care/clinscribe.js` | The title, artwork, jumps, two banners and step pills stack above setup. The initial heading says to start recording when the action only opens a session. | Users have difficulty distinguishing setup from microphone activation and service readiness. |
| LabLens · `web/studio/workspace.js`, `web/js/care/lablens.js` | Navigation depends on section text and upload availability. The two empty sections have the same weight as the upload panel. | Read-only users need access to reports and trends. Values that still need review should stand out. |
| Prescription Analyzer · `web/studio/studio.css`, `web/studio/workspace.js`, `web/js/care/prescription.js` | A shortcut called Add photos only jumps to an input. Step layout, warning and file form compete for the first screen. | People may expect the picker to open or miss the medicine-list warning. A change of photos must still reset consent. |
| ReferralLoop · `web/studio/workspace.js`, `web/js/care/referrals.js` | Unconditional closing of the composer and wrapped tracking pills. Lists load after the heading. | A user reviewing a response needs the selected view and count to remain obvious. A new referral should not obscure pending work. |
| DischargeCare · `web/studio/workspace.js`, `web/js/care/discharge.js` | Going to has only a temporary hint. Starting a plan has the treatment of a secondary action. | The destination must remain clear after entry. Review of existing discharges should remain separate from plan creation. |
| Guides · `web/studio/guide.html`, `guide.js` | Repeated oversized tinted diagrams and early hash positioning. | On a phone, the next step can be pushed below the fold or shift after fonts load. |
| Intake and booking · `web/studio/intake.html`, `slot.html`, `booking.js` | Mixed-language prompts lack consistent language tags and all booking states start hidden. | A slow lookup can appear blank. Assistive software needs language cues. |

## Phase 2 · Implementation

- `web/studio/system.css` supplies the Studio tokens. Plus Jakarta Sans headings use
  −0.02 to −0.03em tracking. Inter body text uses 1.58 line height. IBM Plex Mono
  identifies dates, short IDs and counts. Noto Sans Devanagari covers Hindi.
  Local WOFF2 files and their SIL licenses come from Fontsource. No remote font requests.
- The light theme uses #F5F7FB canvas, white surfaces, #101E38 ink, #43536D
  secondary text and #164BD4 actions. Dark mode pairs #142138 surfaces with
  #F4F7FF text and #A1C2FF actions. Green, amber and red carry status with text.
  A one-pixel rule, 18 px card radius and two low-opacity shadows separate tasks.
- `consultation.webp` and `instruments.webp` are generated illustrations for this
  interface. The consultation depicts fictional people. The voice sample is
  decorative. It never reads a microphone, record or upload.
- `landing.js` batches scroll updates with requestAnimationFrame. It measures
  stationary wrappers, moves the photo and example in opposite directions and
  scales a progress line. IntersectionObserver reveals tools in 75 ms steps.
  Three scenes drive the sticky example. Only transforms and opacity animate.
  The pause control leaves document height intact. Reduced motion starts paused.
- `studio.css` replaces the previous Studio overrides. The shared clinical CSS
  continues to supply the structural rules for clinical controls and print.
  Studio disables inherited loops. `workspace.js` preserves the real forms,
  permissions, clinical alerts, review and recording handlers. New controls
  target actual fields and named regions. Explicit empty count messages map to
  zero. Unrecognised status messages get a dash.
- `GET /api/auth/session` returns one boolean for initial routing. It uses the
  existing session dependency. The profile and every clinical API remain
  protected. Studio permits only local workspace destinations after sign-in.
  The original frontend files are unchanged.

## Phase 3 · Reproduce

From the repository root with dependencies installed, run
`python -m backend.synthetic.serve --port 3000`. Visit `/studio/` on this server.
Use a seeded clinician with a selected fictional patient, then a patient account.
No microphone, provider key or real record is needed to explore the initial pages.

Run the following in a second shell with the same Python environment. The browser
test needs Playwright and Chromium.

```sh
python -m pytest backend/tests --ignore=backend/tests/browser -q
CURAI_STUDIO_URL=http://127.0.0.1:3000/studio/ python -m backend.tests.browser.check_studio
```

The browser script checks scroll progress, parallax, all three story states in
both directions, card visibility, filters, pause, reduced motion, mobile focus,
account switching, return routes, the six tools, file clearing and consent reset.
It stops on browser errors and horizontal document overflow. Static tests check
entry points, CSP, direct links, opt-in routing and session status.

For visual QA use 1440 and 390 px viewports. Check both workspace themes,
expanded guides, empty lists, file selections, disabled actions, menu navigation
and focus. A 320 px check covers narrow reflow. Review populated clinical cases
and real devices separately. CareFlow is a separate shared module. Its existing
non-admin operations request can return 403. No admin permission is added here.
