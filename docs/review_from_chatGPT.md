# Phoneme Project Planner | Senior QA review

**Recommendation** — Keep the planner in supervised use until scope, attribution and draft preservation pass the checks below. The main risk is handing a developer a polished document that confidently specifies the wrong product.

## Test basis

Read PROJECT, PRD, TECHNICAL, TESTING and DECISIONS in docs plus AI.md at repository root. Those were the six reference files found, five inside docs. Used the live app at http://localhost:5174/ in isolated headless Chrome with the configured AI, one workflow at a time. Checked desktop at 1440 px and simulated narrow layout at 390 px. No load tests. UI conclusions use rendered text, interaction, measured geometry and CSS. A single model run is evidence of possible outcomes, not their frequency.

**Repeatable fixture** — One librarian records a loan with title, borrower and loan date, marks returns, and views loans overdue after 14 calendar days. No payments. No email. No notifications. Competitors off. Reiterate the constraints in chat and correct the understanding before framing. Retain the generated oddities during the test to check downstream effects.

## Fix first

### 1. High · R13–R18 · Preserve scope and ownership

- Opening discussion asked three questions (users, tasks, constraints), including information already supplied. R13 caps questions at two. The understanding kept the 14-day rule but described the absence of notifications, email and payments as a pain point. It also assumed a manual process.
- After I edited the understanding to specify only the requested operations, framing returned 14 rows including a literal “Feature name”, individual Book Title, Borrower Name and Loan Date rows, Borrower Profile, Overdue Alerts and Overdue Books Export. No title clearly represented marking a return. I removed Export and added two manual rows. PROJECT.md reported 15 of 15 from the user and zero from AI. It even mentioned automated overdue reminders. A suggestion appearing in research or surviving review does not establish user authorship.
- In backend/app/services/planner.py separate confirmed user statements, exclusions and research suggestions. Keep the small local model. Parse a bounded array of questions, reject headers and empty descriptions, and group fields under the operation they support. Compare the final list with required actions before enabling generation. Show missing actions and conflicts for review. Treat alerts, reminders and notifications as related terms and distinguish an on-screen overdue list from outbound reminders. Apply exclusions to enhancements and all generated text as well.
- Default uncertain origins to AI with an evidence link. Require a positive user statement for User attribution. Keep acceptance separate from origin. Add a review strip showing requested, suggested and unresolved counts. Let the owner reject suggestions in bulk.
- **Pass** when a fixed model fixture returning these exact bad rows yields no header, at most two questions, explicit coverage of loan, return and overdue, no excluded behavior in positive scope and matching provenance in Features, PROJECT and PRD. Add date-boundary tests for day 14, day 15 and a returned loan. Repeat once through the actual gateway.

### 2. High · R15–R16 · Keep historical requirement IDs unique

Browser reproduction — R16 was “View overdue loans”. Removing the highest row left R15. Adding “Register returns” and reopening showed R16 assigned again. The prior document version still referred to the old R16. This breaks traceability even when the coverage table looks complete.

The implementation of _next_code takes the maximum of surviving rows plus one. Framing also allocates from a new list. Store a per-project monotonically increasing counter, allocate in the feature transaction, and preserve its high-water mark on copy and reframe. Existing projects should account for codes in historical versions. Test deletion of the highest code, deletion of every row, reframe and independent copy. A retired code must never identify unrelated work in a later PRD.

### 3. High · R19 · Unsaved Markdown disappears silently

Open PROJECT.md, choose Edit, append a unique line, switch to PRD.md and return to PROJECT.md → Edit. The line disappeared without warning. A saved edit did produce v2 and regeneration asked for confirmation. Version history cannot recover text never saved.

In frontend/src/pages/Project.jsx the keyed DocViewer remount resets its text. Store dirty drafts above it keyed by project and kind. Before tab, version, stage, project or regeneration changes offer Save, Discard and Stay, or preserve the draft with explicit status. Keep the editor open if saving fails. Check for stale base versions before replacing text. Add a browser regression test covering a round trip, cancellation and a failed save.

### 4. Medium · R22 · Deployment validation is duplicated and incomplete

With SQLite selected, submit the empty form. Two identical “I still need” banners list five fields. SQLite database file path is one of them but lacks the required star because the JSX checks strict true and the field definition uses the string sqlite. Derive required state from the selected database on both sides. Render one error summary, connect field-level messages with aria-describedby and move focus to the first invalid field. Verify PostgreSQL no longer requires the SQLite path.

### 5. Medium · R17 and R21 · Explain decisions and failed downloads

“AI proposal: SQLite” was correct for this project but the documented implementation uses a scale rule. Use “Recommended database” with the reason and a visible confirmed choice. In Project.jsx ZIP errors currently end in an empty catch. Surface the error with Retry, retain the active document and show which files are incomplete or stale before export. This error path is a code observation, not a simulated network failure.

### 6. High · R20–R22 · Obsolete deployment script remains available

Generate a script for SQLite with /var/lib/atlas/app.db. Change the database in Documents to PostgreSQL and wait for the selection to persist. TECHNICAL and AI correctly become stale. Reopen Deploy. The old script still contains the SQLite path with no warning. A user could rely on a backup step for the wrong database.

Track the database and configuration revision used for each script. On mismatch, clearly mark the preview historical and prevent copying, downloading or bundling it as current. Require regeneration and explain the backup method for the chosen database. Test both switch directions and config edits without generation. Keep prior versions readable.

## Interface and interaction priorities · R25

### High · The signed-in layout overflows on phones

At 390 px the sign-in page fit. Welcome, Idea, Discussion and Features measured 473 px wide. Admin reached 579 px. New project, Delete, Send, the long agreement action and form fields extended past the viewport. The same tested screens fit 1440 px. Reproduce with a long unbroken or sentence-length project title in history and a populated accounts table.

In frontend/src/styles.css replace the narrow .app 1fr track with minmax(0,1fr). Set min-width:0 on the sidebar, history links, titles, flex children and form wrappers. Wrap long names or truncate with an accessible full label. Put wide tables in their own labelled scroll region. Under 900 px replace the 44vh sidebar with a compact header and dismissible project drawer. Replace wrapping step tiles with “Step 2 of 6 · Research & chat” and a stage menu. Keep the active action visible above the keyboard. Test at 360, 390, 768, 1024 and 1440 px with 100-character titles. Require document scrollWidth <= innerWidth and reachable actions without hiding overflow on body.

### Medium · Keyboard focus and primary-button contrast

Open New project with Create disabled and press Tab repeatedly. Focus went from inputs and a button to body, then background buttons and links while the dialog remained open. In components/Common.jsx use native showModal or inert background plus a focus loop. Focus the name field, support Shift+Tab, retain Escape and return focus to the launcher. Test Password and Share with the same harness.

White on the primary #e2531c computes to 3.83:1. Use the existing #c9440f for solid primary controls (4.86:1), reserve bright orange for accents, and add a distinct focus ring against both surfaces. Check active step numbers too. Pair status dots with readable labels.

### Professional visual direction

Keep the navy sidebar, warm accent and restrained white canvas. Establish hierarchy through alignment and typography. Use the existing CSS tokens, an 8 px spacing scale, 16 px body, 14 px labels, 22 px section headings and a 28 px project title. Use sentence case, quiet separators and one primary action per section. Avoid repeating shadows, orange borders and uppercase labels on every row.

| Surface | Recommended change | Acceptance check |
|---|---|---|
| Sign-in and recovery | Keep the split desktop layout. Anchor logo, heading, email, password and recovery link to one vertical line. Keep the form near 400 px wide and show errors next to fields. | Tab order matches visual order and error text stays visible at 200% zoom. |
| Welcome and history | When history exists, lead with Resume, project name, last stage and updated time. Put the six explanatory cards behind “How planning works”. Add history filtering and separate the account footer. | A returning user can continue in one click and identify the active project. |
| Project header | Make rename discoverable with a pencil and saved indicator. Keep Share secondary. Move Delete into More with the project name in confirmation. | Long names leave room for actions and keyboard focus. |
| Idea and research | Add a draft indicator, visible minimum length and a concise example. Show completed research sections beside progress as they arrive. IdeaStage currently shows progress and a skip link when research exists. Distinguish incomplete research from finished discussion. | During section 3/5 the first two sections are readable without guessing where to click. |
| Chat and understanding | Keep the composer visible. Rename the long agreement button “Review understanding”. Show decisions, exclusions and unanswered questions separately. Offer formatted review alongside Markdown editing. | Users can find the agreed scope and correct one section without scrolling through the entire transcript. |
| Features | Group by module with counts. Default to compact rows with ID, title, source and edit affordance. Expand details on demand. Add Undo to immediate removal and show Saving, Saved or Retry on blur. | Reviewing 15 items does not require scanning 15 expanded forms. |
| Documents | Collapse stack settings after confirmation. Keep file navigation, version, saved state and actions visible. Limit prose to about 75 characters per line, with wider tables. Offer a diff before restore. | The selected file and version remain visible deep in TESTING. |
| Deploy | Group repository, service, database and advanced settings. Show required state based on database choice, focus the first error and identify which settings produced the preview. | SQLite path is marked required before submission. Changing database visibly invalidates a mismatched script. |
| Admin | Separate invitation, searchable account list and backup. Use compact status labels and an overflow menu for rare actions. On phones show account cards. | Name, state and actions remain usable with long addresses. |

## Verification record and remaining work

- Sign-in, sign-out, reset form navigation, Welcome, Admin, password and sharing dialogs inspected. New project defaulted to competitors off. History reopened the in-progress document job. Delete cancellation preserved the project. Confirmed deletion removed the disposable QA Atlas 72 entry.
- Ran research, discussion, edited understanding, framing, feature addition and removal, database selection, five document previews, manual save, overwrite warning and cancellation. PRD, TECHNICAL and TESTING contained the same 15 distinct codes R01–R13, R15 and R16. PRD literally included “R01 — Feature name [User]” and TESTING assigned it three cases. Coverage by ID alone misses semantic defects.
- The ZIP download completed before deployment. Archive contents were not inspected. Empty deploy validation and script generation with dummy values were exercised. No script was executed. Switching database marked two documents stale and changing features marked all five stale as expected. The document and deploy screens also measured 473 px at 390 px.
- No real invitations, reset emails, password changes, user deactivation, backup retrieval or sharing to another account. Token setup, cross-account isolation, competitor-on generation, very long chats, version restore, selective regeneration, server restart, actual PostgreSQL, gateway internals and real-device or screen-reader behavior remain unverified in this review. Prior tests in TESTING.md are separate evidence. No source changes or automated suite rerun.
- Suggested implementation order for Claude Code — protect drafts, IDs and deploy artifacts first. Add deterministic model regression fixtures before adjusting prompts. Fix shared layout and dialogs before polishing individual pages. Run backend tests, frontend build and a fresh single-user browser pass through all six steps with the same fixture. Check the semantic quality of PRD and TESTING side by side before accepting the result.

