# Curai Studio

Studio is an optional frontend at `/studio/`. Use fictional data only. Both interfaces
share the same account, permissions, server and records. Actions in Studio can change
the same data visible at `/care.html`. Use the synthetic server for reviews.

## Try it

1. Follow the repository setup instructions, then run `python -m backend.synthetic.serve`.
2. Open <http://127.0.0.1:8000/studio/>. Filter the cards by visit stage, follow the
   scrolling visit or open `/studio/guide.html` to read about each tool without signing in.
3. Open a tool, sign in with a seeded fictional account and check the selected record.
   For example, a staff member can enter `/studio/care.html#/diagnofast` directly.
   Use a patient account separately to review the patient experience.
4. Return to `/` or `/care.html` at any time. The existing site, emailed or generated
   links and bookmarks continue to work. Some shared links can open the original UI.

## Audit and changes

These observations use Chromium, a fictional staff account with a selected patient,
and reduced motion. Positions are rounded CSS pixels from the top of the page at
390 × 844. They measure layout and discoverability. They do not measure clinical
accuracy, time saved or user satisfaction.

| Page | Observed friction | Studio response |
| --- | --- | --- |
| Home page | The 7,747 px page made the relationship between six tools hard to scan. | Show one workspace action and six cards grouped by visit stage. A skippable fictional visit explains handoffs. The page measured 4,557 px. |
| Sign-in | Main content started 243 px down the screen. | Start at 58 px on mobile, offer password visibility and account creation, focus errors and prevent duplicate submissions. Keep the intended workspace destination through sign-in. |
| Staff home and record | Patient search started near the bottom of the first screen. Narrow layouts could exceed 320 px. | Offer a search shortcut at 246 px. Keep alerts, patient identity and a short record identifier visible. Reflow the patient list and record sections. |
| DiagnoFast | The create-link button was 1,249 px down, after the queue. | Offer queue and new interview shortcuts at 373 px. Keep the form associated with its patient and label simulated ABHA input. |
| ClinScribe | The session action was at 845 px. Recording, history and review competed for space. | Link to the consultation and session history at 373 px. Preserve the recording notice, setup errors and review sequence. |
| LabLens | Empty report and trend sections were difficult to distinguish. | Give each a named shortcut. Identify accepted files and allow local selection to be cleared before sending. |
| Prescription Analyzer | The long upload flow separated photo choice from consent. | Jump to photos at 348 px, keep step labels visible, allow clearing and reset consent when photos change. |
| ReferralLoop | The expanded form pushed the first tracking tab to 1,182 px. | Initially collapse the composer. The first tracking tab starts at 539 px. Keep the patient name on the composer. |
| DischargeCare | The destination field had little guidance and the board was below the form. | Give a destination example and a board shortcut. Preserve the separate family checklist and approval flow. |

Some forms are longer with larger controls and guides. The new shortcuts move focus
to sections without skipping required inputs. In a 320 px viewport the original
staff and patient homes, record overview and ClinScribe overflowed horizontally.
The Studio review found no page-width overflow across 23 views each at 320, 390
and 1,440 px. This only covers the sampled data and states.

## Design and implementation

- The public site uses a point mesh with six moving markers. Each card and guide
  has its own drawing for speech, note composition, lab analysis, prescription
  review, referral exchange or discharge. The artwork uses local Canvas code.
  It never reads the microphone, uploaded files or record.
- Scrolling uses native browser behaviour. Motion can be paused, starts paused
  with reduced motion and stops when the sign-in form has focus. In the chart,
  still drawings keep motion separate from real recording and processing states.
- The new documents load shared authentication, router and clinical modules.
  Studio styles and enhancements are scoped to these documents. Changes to
  shared element classes, IDs or route names should be tested in both UIs.
- Recheck with keyboard, screen readers, long names, populated reports, actual
  mobile devices and supervised staff and patient usability sessions before
  considering a default change. No live AI or clinical validation is implied.

## References

The [NHS task list](https://github.com/nhsuk/nhsuk-frontend/blob/main/packages/nhsuk-frontend/src/nhsuk/components/task-list/template.njk)
informed task grouping and the [GOV.UK password input](https://github.com/alphagov/govuk-frontend/blob/main/packages/govuk-frontend/src/govuk/components/password-input/template.njk)
informed the password control. Three.js examples for
[paths](https://github.com/mrdoob/three.js/blob/dev/examples/webgl_geometry_extrude_splines.html)
and [points](https://github.com/mrdoob/three.js/blob/dev/examples/webgl_points_sprites.html)
informed the original mesh. No new runtime library or external asset is required.

## Regression checks

Run `python -m pytest backend/tests/test_studio.py backend/tests/test_site.py` for
entry points, links, scripts and coexistence. With Playwright for Python and Chromium
installed and the synthetic server running, run
`python -m backend.tests.browser.check_studio`. It uses fictional accounts, checks
mobile and desktop navigation and tests local photo selection without submission.
