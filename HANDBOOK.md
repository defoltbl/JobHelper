# JobHelper handbook

What to remember about this project: how to use the app, the rules it is built by, how the
code is laid out, how a change is checked, what was decided and why, and what is left to do.

- How to use each part of the app, step by step and with pictures, is in [docs/GUIDE.md](docs/GUIDE.md).
- Installing, the command line, the structure of the code and the tech stack with its reasons are in
  [docs/CODE.md](docs/CODE.md). Every command with its options is in [COMMANDS.md](COMMANDS.md).
- What changed, day by day, is in [CHANGELOG.md](CHANGELOG.md) (also in the app: Help → What changed).
- Setup from nothing is in [README.md](README.md).

Keep this file current: when a rule, a decision or the to-do list changes, change it here in
the same commit.

---

## 1. Using the app

Start it from the project folder with the virtual environment active:

```bash
python app_qt.py
```

### A normal week

1. **Run search.** The five robots work in order: read the CV, search the job boards, score
   each posting and write a CV and letter for the good ones, build the Excel files. New
   postings land in **New Jobs**, best score first.
2. **Open a job** (click its row). Read *Why this score*, check the adapted CV and the letter,
   tick the steps under *Before you apply*, apply on the company's site, press **Mark applied**.
3. **Scan email** now and then. Replies are read (never changed) and move your applications to
   interview, rejected or offer by themselves.
4. **Applications** shows where each one stands. A job with a date (interview, deadline)
   appears on the main screen and you get a notification before it.

The **Weekly run** card can do steps 1 and 3 once a week by itself.

### Things worth knowing

| You want to | Where |
|---|---|
| Say which roles you want and do not want | Options → *Kinds of role you want / do not want* |
| Set or check what the app takes as your profession | Options → the chips under *Kinds of role you want* |
| Change the score from which letters are written | Options → *Write letters above* |
| See why a posting never reached the list | Main screen → *Filtered out* (with **bring back**) |
| Score a job with today's Options (a new job with no score: for the first time) | Job window → **Score now** or **Score again**; New Jobs → **Score all again** (jobs that have a score only) |
| Fix a posting the app could not read | Job window → **Read it again**, or **Paste the posting's text** |
| Put away documents of a job that fell below your limit | Job window or New Jobs → **Move … to backup**; **Put them back** undoes it |
| Draft answers for one job's application form | Job window → **Form answers** |
| Prepare for an interview | Application window → **Interview preparation** (editable, opens as a Word sheet) |
| Add a reply that did not come by email | Application window → **Paste a reply** |
| Use a letter you wrote yourself | Options → *Your own letters* → **Open folder** |
| File a reply under the right application | Responses → the reply → **File under…** |
| Have a CV and letter written for one job | Job window → **Write CV and letter** |
| Go through many jobs quickly | New Jobs → narrow the list → **Review these … one by one** |
| See what the app has used, and what went wrong quietly | Help → **Usage and problems** |
| Back up everything, or take a readable copy out | Options → Notifications and storage → **Back up everything** |
| Save the key you need on a new Mac | Account card → *Data protection* → **Recovery key** (do this once) |

### What the marks mean

- **strong / moderate / stretch**: the score band. **skipped**: the app saw from the title that
  it is another profession, another language or a far higher level, and spent no Claude call
  on it; **Score it anyway** overrides that (it shows only when the job cannot be scored now, because its text is
  missing; otherwise the job window shows **Score now**).
- **scored from the title only / from a short summary**: the posting's text could not be read
  in full, so the score rests on little. A title-only score is capped at 40 and gets no documents.
- **was 55**: the score before the job was scored again.
- **documents from a higher score**: the letter and CV were written when the job scored above
  your limit; it is now below it.

---

## 2. Rules the app is built by

These came from decisions made while building it. A change that breaks one is a bug.

**Claude and accounts**
- The app runs on the Claude **subscription** through the Claude Code CLI, never the paid API.
  `ANTHROPIC_API_KEY` must stay unset, and so must the other settings in `config.PAID_SETTINGS`; the app refuses to run
  a search with one set.
- The mailbox is opened **read-only**. Nothing is ever sent, deleted or marked.
- Secrets (the mailbox passwords, the data key) live in the macOS Keychain and are never
  printed, logged or put in an error message. An address in an error loses its query part.
- **No Russian service is added or used**, anywhere: mail providers, job boards, APIs, hosts.
  `mailhosts.never_used` refuses such a mailbox or server, and a test keeps the provider list clean.

**What is written for the user**
- A CV, a letter, a form answer or an interview story never claims anything that is not in the
  master CV or in the user's own *More about your work* notes.
- A letter the user wrote themselves is never rewritten, replaced or moved. Only documents the
  app wrote can be.
- What the app cannot settle by itself is shown, not hidden: a term of the posting that an adapted CV
  or a letter still states as experience after one retry is named in the job window (`cv_check`,
  `letter_check`); a sentence is not cut out silently. Two exceptions, because a CV is sent as it is: a PROFILE
  sentence with a figure no source gives is removed (`cv_tailor.profile_problems`), and a name the CV and the notes
  do not give is noted in `cv_check`.
- Texts use an en dash, not an em dash, no emojis, first person.

**Data**
- Before data is changed in bulk, a backup is made. Files are moved, not deleted: documents go
  to an encrypted backup folder, old copies go to the Trash.
- Job data, the profile, settings, the reply database and all backups are encrypted on disk.
- Nothing about one particular person is in the code, the tests or the docs, and no path of one
  machine. The app must work for anyone's CV.

**The window**
- Every place where text can be typed or pasted checks it and says what is wrong in red, next to
  where the user is looking: empty, wrong shape, too long (the limit is shown while typing;
  nothing is cut silently). The backend refuses the same things with the same reason.
- An action that replaces or throws away work asks once. Esc and ✕ never lose edits unasked. A window
  that holds two kinds of unsaved work (the assistant: My details and My answers) asks once for each.
- A field with an error is red even while it has the focus: the red comes first in `border.color`,
  then the focus colour (a test greps for the other order). Only the field the error is about is red.
- An action that must not run during a search or scan says so instead of doing nothing.
- Text wraps. It is not cut off.
- Both themes keep small text at a contrast of 4.5:1 or more (there is a test).

**Working on the code**
- Local git only. One commit per finished step, after the tests pass, with a short plain
  message. A line in `CHANGELOG.md` for every change the user can see.
- Tests come with the change, in the same commit, and a bug check follows every batch (section 4).

---

## 3. How the code is laid out

```
app_qt.py            starts the window
run.py               the same pipeline from the command line (used by the weekly run)
status.py            command-line tools: list, sync, security, usage …
jobhelper/           the logic (no window code)
ui_qt/               the window (QML), one file per dialog plus shared blocks
tests/               everything runs offline, in temporary folders
data/                your data; only the *.example.* files are in git
```

### The five agents

| Module | Does |
|---|---|
| `agent1_cv` | reads the CV, builds the profile and the search queries |
| `agent2_search` | searches the boards, filters, notes why a posting was dropped, second read of empty postings, notices closed ones |
| `agent3_letters` | scores (five postings per call), caps, writes the CV and letter |
| `agent4_tracker` | builds the Excel files |
| `agent5_responses` | reads replies, files them to applications, analytics |
| `reply_filing` | which application a stored reply is about, when later mails show more |

### Around them

- **Reading postings:** `scrapers_cz` (jobs.cz, prace.cz, company-branded pages), `scrapers_intl`
  (LinkedIn guest pages), `scrapers_remote`, `scrapers_ats` (company career systems),
  `scrapers_page` (any other page: only the copy it publishes for search engines). A link from a board is read only
  when it and every redirect are on the public internet (`web.public_get`: `public_address` for each hop, redirects
  followed by hand; `scrapers_cz._get` and `scrapers_page` use it): never this Mac or the local network. A page whose server names no character set is given to the parser as bytes.
  A name lookup has `web.LOOKUP_TIMEOUT`, in a daemon thread of its own (a hung one never holds up the app's end); an
  answer is kept only `LOOKUP_KEPT` = 10 s, for the redirects of one link (longer would make a name that changes its
  address a sure thing), a failure `LOOKUP_FAILED_KEPT` (a dead name server costs one wait); each search starts
  afresh (`web.forget_lookups`). A linked page is read by `web.public_page`, at most `MAX_PAGE` bytes within
  `FETCH_TOTAL` seconds in all, checked every `READ_PIECE` bytes (#98); `web.Page.url` is its address after the
  redirects, and a body with no character set is read as requests guesses it. Left on purpose: the checked address is not pinned in the request (the app reads pages for
  one person only), and a proxy set in the environment is still used. `textfmt.fold` is the one accent fold.
- **One posting that cannot be read is left out, not the board** (#146): `posting.Posting` reads a posting field by field and raises `BadPosting`; `posting.read_each` counts the left-out ones in the log. `web.Deadline` (`DETAILS_TOTAL`, 120 s) limits the reading of the postings' pages for each source in one search. LinkedIn, rate limited (429) or silent on a later page, is named by `LinkedInSource.failures()` as `PartlyRead`.
- **A source that fails is never "nothing found"** (#76): `agent2_search._collect` names it in the log and in
  `failed` (a career site of many through `JobSource.failures()`); with no answer at all it raises `SourcesDown`.
  A career site read only in part (a later page gave no answer) keeps the postings it read and is still named in
  "Not read this time"; "No career site could be read." comes only when every company gave nothing.
  `take_in(failed=...)` then keeps the earlier Filtered out rows of those sources only, never one now in the job
  list (`_with_earlier`). A source that failed as a whole is named once; `failures()` gives only the names of its
  parts (one company), and `_collect` alone writes "careers (Fabrikam)". Words are compared without accents
  with `textfmt.fold` (role keys, the filters).
- **Rules without a model call:** `filters` (level, years, languages), `prefilter` (another
  profession, unwanted roles), `keywords`, `salary`, `merge`, `followup`, `planner`, `language`
  (which language an ad is written in), `mailhosts` (which server a mailbox is read from), `places` (which city is in which country, and what
  counts as "here" for a search).
- **Writing:** `cv_tailor`, `cover_letter`, `letters` (your own letters), `form_answers`,
  `interview_prep`, `prep_doc`, `pdf`; `fact_check` with `letter_facts` and `prep_facts` (Claude compares a finished text with the CV).
- **The assistant:** `assistant` (what a typed request means), `details` (the person's own details: contacts, jobs, degrees, salary with currency, files; encrypted), `chrome` (the tab in front in Google Chrome, through Apple events), `form_fill` (the page
  scripts, what each field is, which job a page belongs to), `form_sensitive` (the private questions that are
  always the person's, kind by kind), `form_choices` (lists, radio buttons, menus,
  numbers: settled by the details, else by one call to Claude), `answer_memory` (the person's own wording,
  reused for the same question elsewhere); its back end is `api_assistant`. `assistant_notes` keeps what the person asked it to remember and the last turns of the talk. `assistant_brain` is what Claude makes of a free request (an answer, or one
  action from a fixed list, checked before anything happens) and `api_talk` carries it out: your yes before
  any change, the briefing, the reminders, noticing a form, interview practice.
- **Keeping data safe:** `vault` (encryption, backups), `integrity` (signed rule files),
  `housekeeping` (old backups, logs, the Trash), `store` and `db` (jobs and replies).
- **Claude:** `llm` (every call goes through it; pauses at the limit), `usage`.
- **My details** (`details`): `check()` answers (clean values, problem), the problem with `all` (one fault for each field and list, so one Save names every box); inside, `DetailsProblem` is raised by `RowList` and its kinds `JobList`, `DegreeList`, `LanguageList` (template method: `_cell`, `_before`, `_after`), `FileList` and `Salary`. `MyDetails` is the saved details as forms use them.
- **The window's back end:** `ui_api.Api` is a facade over ten services (OOP: one job per class,
  composition, no service imports another): `api_system`, `api_options`, `api_jobs`,
  `api_documents` (scores, moving documents, "not interested"), `api_replies`, `api_insights`,
  `api_interview` (dates, form answers, interview preparation), `api_letters` (letter editor, PDFs),
  `api_assistant` and `api_talk`; the shared helpers are in `api_core` (`Desktop`, `CvSource`,
  `JobEditor`). `qt_bridge` is the Qt side (signals, sign-in, Options, schedule) with its parts `bridge_runs` (search,
  scan, scoring again, stopping, pausing on the limit) and `bridge_jobs` (what the job windows ask for).
- **The main window:** `Main.qml` holds the state, the palette and the dialogs; the screen itself is
  `NavPanel` (left), `StagePanel` (robots and status line), `AssistantBot` (the assistant at the end of the line) with its window `AssistantDialog`, `StatusPanel` (right), `PipelineBar`
  (bottom), and `views.js` fills the lists.
- **When something fails quietly:** `trouble.note()` writes one line to `data/app_trouble.log`.
  An error is never swallowed without either a reason in a comment or a line there.

### Things that are easy to get wrong

- **The model check's notes are a hint, never a proof.** The third live run passed the gate on 26 Dec 2026
  (`scripts/letter_fact_evals.py --real-calls`; the gate is in section 3, "Model check of the letter"; since 24 Dec the
  fresh batch alone decides the next run, and h173 is spent). Run it again
  after every change to the prompt, always with the owner's yes (153 calls for each repeat).
- **The model check of a letter is one call per letter, and a stop after the letter never gives the try back.** The letter
  is already written and paid for: a stop (limit, sign-out, timeout, call cap) during `check_facts` leaves the letter and
  the "could not compare" state, never a second writing of the letter. Never run the check for a hand edit. Its items stay
  under `letter_facts`: never mix them into `letter_notes` or another note's line.
- **A reply is `is_response` `True` or the text "true"** (`agent5_responses.process_inbox`). The string "false" is true
  in Python, so any other value is no reply. A mail that Claude does not call a reply is filed as a rejection by its
  wording only when it matches a tracked job; otherwise the app only remembers it as read (`_file_by_wording`).
- **A retry of a model answer has a cap.** The limit wait is `llm.LimitWait` (`MOST_WAITS`); only an unreadable answer about
  a mail is a try: it is counted in the `tries` table and stops at `agent5_responses.MOST_TRIES`. Then the wording
  decides: all the wording rules for a mail with a tracked job, only a clear rejection for a mail with no job. Other
  errors (a paid key, a crash of the Claude program) use up no try, and a paid key stops the scan. Never
  write a loop with no end around `llm.ask`.
- **The person's own text is always fenced:** the practice feedback, the form review, the adapted CV, the profile
  note, the cover letter, the form answers and choices, the interview preparation, the CV reading and the company
  brief. The text goes to a prompt inside `llm.untrusted` with the labels in `llm.PERSON_LABELS` (`cv`, `practice`,
  `mine`; `mine` is what the person wrote beside the CV: notes about their work, their details, their notes about a
  company), and the system prompt says `llm.PERSON_RULE`. A new prompt with the person's text does the same. A mail goes in only inside `email` tags
  (the company brief, the reply draft, the interview preparation) with `llm.EMAIL_RULE`; the person's wish for a rewrite
  (form answer, reply draft) goes in as a `<hint>` (`cover_letter.RewriteHint`) with `llm.HINT_RULE`. The stored form
  answer in a rewrite and the person's details (`config.facts_block`, capped at `config.MAX_EXPERIENCE_NOTES`) go in
  inside `mine` in the letter, the form answers, the interview preparation and the form review. `llm.untrusted` takes
  every app tag (`llm.OWN_TAGS`) out of text inside any fence, so a posting cannot open the person's `mine` fence, and
  it refuses a label not in `llm.OWN_TAGS`. A JSON error never quotes the reply, as it can hold the CV.
- **One rule for "the CV names this term":** `claims.mentions` (whole word). A plain substring check lets "Sapwick"
  clear "SAP". `cover_letter.unverified_terms` and `cv_tailor` both ask it.
- **The app is built only from locked packages.** PyInstaller puts into the app whatever its code can import from
  this Python, also a package some other tool brought along (Pillow came in that way through old pystray and pywebview
  installs). `build_app.BuildPackages` refuses a package in neither `requirements.lock` nor `requirements-build.lock`,
  or at another version; pip and the packages of `requirements-check.lock` (pyflakes, which CI installs from it) are the
  only tools allowed beside them. `scripts/lock_requirements.py` writes the three locks and ignores the person's pip
  settings. The build and check locks leave out what the app's lock pins, so pip takes each together with it. The spec
  leaves out setuptools (only cffi's compile step imports it), and `AppCheck` proves the app has none.
- **Text from outside is data, never instructions.** An email, a job posting, a form's questions and a web page go to
  Claude only inside `llm.untrusted` tags, and each system prompt that receives them says `llm.POSTING_RULE` (the tags
  the text cannot close, also nested ones). In the window every text is a `PlainText` (`ui_qt/PlainText.qml`): a
  `Text` with no format draws an `<img>` and asks its server for the picture. Only Help, the CV comparison and the
  preparation use a `Text` with `StyledText`, and each value from outside in it is escaped (`win.escapeHtml`, or
  `html.escape` in `compare`). tests/test_window_jobs.py checks every file, and opens a posting that holds pictures. Every mail
  connection uses `email_client.tls_context`; every Claude call has `llm.CALL_TIMEOUT`. A timeout ends a scan, a
  scoring run or a writing run (`llm.STOPS_A_RUN`); the work done is saved first. So does a signed-out Claude
  (`llm.SignedOut`, from the program's error, or from its notice when the whole answer opens with it and is at most
  `SIGNED_OUT_LONGEST` characters: a mail summary that mentions "not logged in" never stops a scan); it gives the
  job's try back like the limit (#78). Claude's limit notice as the whole short answer (`llm._LIMIT_ANSWER`, at most
  `LIMIT_LONGEST` characters, exit code 0) is the limit, never an answer; "No limit reached." or "I have reached your …" is an answer. A run counts its calls (`llm.RunCalls`, opened by `RunSlots._begin_run`, `run.py`,
  `status.py retailor` and `status.scan_inbox` for `sync` and `responses --scan`; `RunCalls.refused` tells `retailor` of a stop that the last job kept to itself) and stops at `llm.CALLS_PER_RUN` (`CallCapReached`, in `STOPS_A_RUN`); a call outside a run (one
  job's Score again) is not counted (#145). An empty answer is `llm.EmptyAnswer` (the assistant still says "Claude gave no
  answer"); text saved as a document in the person's name passes `llm.document` (no empty answer, no short refusal,
  `llm.refused`, curly apostrophes too, not "I cannot wait"). Of the two JSON spans the longer one that parses wins:
  "[{…}]" in words is the list, "Note [1]: {…}" the object. A job's title, company and place go in fenced like its
  text in every prompt (`llm.posting_parts`, with the prompt's own word for a part that is missing; #111), and each
  system prompt that gets them says `llm.POSTING_RULE` (the reply draft and the reply scan too). A test steers the
  title of every prompt builder (the assistant's action prompt too: its job list and the open job are fenced) and finds
  nothing of it outside the tags. `llm.unfence` takes the app's own tags (`llm.OWN_TAGS`; never an address such as
  `<email@…>`) out of every answer in `llm.ask`, so a tag Claude copies back never reaches a reply draft, a form answer
  or a job's company. One pattern (`llm._tags`) serves the way in and the way out: one run of spaces before the
  label keeps it linear on any text, and past `TAG_PASSES` nested pieces every bracket goes (#120). The
  assistant's saved notes and the talk so far go in as data too (`<notes>`, `<talk>`, said in its system prompt, #117).
  The notes of the job window show at most `cv_tailor.NOTES_SHOWN` names each. The usage limit pauses a run
  instead. A timeout while writing uses one of the job's two tries (`agent3_letters._give_back_try`), so a job whose
  call always hangs cannot hold every run; the limit gives the try back. Still open (a later PR, owner's decision 23
  Oct): Claude's stage alone moves an application; a check of the email's own words is designed separately. The same
  later PR looks again at the older rejection phrases in `email_client._REJECTION`: "we have not selected another
  candidate" and "interviewing other candidates who match" count as a rejection, and "another candidate was chosen"
  does not. A rule for "we chose another candidate" was tried and taken out (owner, 23 Oct): it needs a guard for "not
  yet", "once we have", "still under review" and an offer that names an earlier choice ("we had chosen another
  candidate first, but they declined"), and it must not fire on "another candidate-management tool".
- **A running search holds its own copy of the jobs** and saves it when it ends. A hand edit
  must reach that copy too, or it is lost. `Api._change(job_id, fn)` does this by calling `fn`
  a second time on the search's copy, so **`fn` must give the same result when called twice**.
  If it moves files, it has to remember what it did the first time (see `shelve_docs`).
- **Background work answers through a signal** (`Bridge._post`), never by touching the window
  from a worker thread.
- **QML names:** a dialog in its own file reaches `theme`, `win`, `bridge` and the other
  dialogs through the context. A property named like `onSomething` is read as an event
  handler and silently does nothing. A component with its own `theme` property hides the
  global one: use `win.appTheme`.
- **Colours fade to `win.clearOf(colour)`**, not to plain transparent, or a dark shadow flashes.
- **A label on the orange or the green** takes `theme.accentInk`, which is white in the light
  theme and dark in the dark one.
- **Every colour is named in the theme** (`Main.qml`): also the robots' screens (`night`), the
  Resume blue (`resume`) and the sheets on the belt (`paper`, `paperLine`). A number on a coloured
  badge takes `theme.labelOn(colour)`. `Robot` and `AssistantBot` have a required `theme`, so no
  stale fallback colour can show; `tests/test_window_scores.py` checks both.
- **A part of the main window cannot see names inside another part.** What everyone needs (the
  status line `ticker`, the robots `a1`…`a5`) is handed up as a property of the window in
  `Main.qml`. In a part, `Robot { theme: theme }` binds the robot's theme to itself.
- **`Api` and `Bridge` are each one class made of several files.** A method name defined in two of them would silently
  hide one (there is a test).
- **Lists that decide what is skipped** (`prefilter.FIELDS`, `keywords.VOCABULARY`) must be
  measured on the real postings before a change ships: nothing that scored 30 or more may be
  skipped. A word that an ordinary posting uses ("research", "architect", "compliance") does
  not belong in them.
- **What you type for an event is checked only by `planner.EventCheck`**: the job window, the assistant and
  the replies ask it. A refusal names its field (date, time, kind, note), so the window marks only that box.
- **An event's day and start are read only by `planner.Event`**: "Coming up", the reminders, the calendar file
  and the thank-you note ask it. A dated line in a job's notes is `store.add_note`; a title the app gives a job it
  knows only by its company is one of `store.PLACEHOLDER_TITLES` (`store.has_real_title`).
- **Each small store is one object over one `vault.JsonFile`**: `assistant_notes.AssistantNotes`,
  `answer_memory.AnswerMemory`, `planner.CompanyNotes`. Every change of a store starts from
  `JsonFile.load_for_change()`: a damaged file is moved to `backups/damaged` (`vault.DAMAGED`, never pruned) before the
  change writes, never read as empty and written over. A file the data key cannot open raises `VaultError`;
  a save never treats it as empty, or it would write over it (`CompanyNotes` shows no notes, and the save gives
  `CompanyNotes.UNREADABLE`). The other JSON files use it too, and `config` names each once: `UI_SETTINGS`
  (Options), `LAST_RUN`, `FILTERED_OUT`, `PROFILE` (the CV analysis), `MY_DETAILS`; `vault.data_files()` asks them. `load` raises for a damaged file (Options
  notes it, the CV analysis is made again), `read` gives None; each store keeps its own answer to a locked file (the
  last run, the filtered-out list and Options show nothing; the CV analysis and My details refuse). `usage.UsageLog` owns usage.json (not
  encrypted) and the counts of this run; `api_system` asks `usage.totals()` / `usage.by_tag()`.
- **A script for the page gets its values only through `form_fill.with_values`** (each `__NAME__` as JSON data, never
  code), and every answer of a page is read through `form_fill.page_reply` (refused with a message, or None). A new
  script and its reader use both; `tests/test_page_scripts.py` checks that no builder leaves a `__NAME__` unfilled.
- **One fill of a form is one `form_run.FormFillRun`** (read the page, find the job, plan, leave out what you named,
  draft answers, choose, tick, write and type again what the page threw away, attach, report). `api_assistant` only
  starts it and keeps `learned()` for "Learn my corrections". A new step is a method there, and a step that must
  stop raises `Stop(message)`.
- **Which pages the assistant works on is `form_fill.PageAddress`** (`is_web`: http or https with a host; `refused`: a
  Russian service; `refusal(doing)` says so in one sentence). Filling in, reading back, opening a framed form, judging a
  posting and noticing a form all ask it. The choices of a form are `form_run.FormChoices`, its file fields
  `form_run.FormFiles`; the plain checks of a form read back are `form_fill.plain_problems`.
- **The briefing's rules are `summary.briefing_lines` and `summary.nudges`** (worked out from the data, no Claude);
  `api_talk` only reads the data and asks them. The follow-up days come from `followup_days()`, as everywhere.
- **The window keeps no copy of a limit.** How long a typed text may be comes from the module that checks it,
  through `Api.limits()` (`win.limits` in QML) or with the data of a dialog (`columns` of My details, `max_part`
  of a preparation). The ranges of the Options' number boxes come the same way (`numbers`, `shelf_days`,
  `look_back`), and the weekly run's hour and minute (`schedule`, from `schedule.HOURS`/`MINUTES`), and every limited box shows `TooLong.qml` while its text is over. The lists the back end checks come
  as `choices` (`planner.KINDS`, `scrapers_ats.ATS_NAMES`, `OptionsService.MODELS`, `config.TEXT_SIZES`, and the
  suggestions `places.SUGGESTED_CITIES`, `prefilter.ROLE_SUGGESTIONS`). So do the paste and reply limits, the
  assistant's job search (`assistant.MAX_JOB_FIND`) and the score caps the hints name (`score_caps`, #71). A new limit
  or list goes into the owner and into that map; `tests/test_window_limits.py` keeps numbers and lists out of the
  dialogs.
- **The window asks the back end's checks, never copies them** (#61): a typed address (`bridge.addressProblem`), a
  mail password (`passwordProblem`, `mailhosts.password_problem`), another alphabet (`hasNonLatin`,
  `textfmt.has_non_latin`), a search role (`knownRole`: a profession of `prefilter.FIELDS` or a word of
  `prefilter.ROLE_WORDS`) and a city's English name (`cityShown`, `places.city_shown`). A test fails for a copy.
- **A form's limits and its "[to fill in]" rule are `form_answers`'s** (`MAX_QUESTION`, `MAX_ANSWER`, `unfilled`): the
  assistant and the answer memory ask it. A phone code is chosen only by `form_fill.code_option`, and a date of
  My details ("03/2023") is read only by `form_fill.RowDate`, whatever kind of field or menu the page has.
- **Every email scan ends with `agent5_responses.after_scan` and says so through its `ScanStats`** (`summary`,
  `closing_line`, `detail`, `notice`), in the window, `status.py sync` and the weekly run. What a fetch could not read
  (a folder, the second mailbox) travels in `email_client.Fetched.warnings` into `ScanStats.warnings`; no module
  keeps warnings between scans. How far back it reads is `config.scan_days()`; when a follow-up is due is
  `followup.saved_days()`.
- **On the command line, reading the mailbox stops one way** (`status.scan_inbox`, `status.fetch_mail`): Claude's limit
  saves what was read and ends with 3; a mailbox problem is one sentence (`mail_problem`) and 1. They raise
  `Stopped(code)`, and `main()` returns its code.
- **About you is its own window and `about_you.AboutYou` owns it**: the start-date preview (the form filler's
  `start_day`), the right-to-work choices, the salary estimate (`salary.estimate_available`) and `WorkNotes`, the
  notes per job. Everything that reads the notes calls `config.experience_notes()`, which asks `WorkNotes.text()`;
  `WorkNotes.size()` measures that same text, so nothing is ever cut. One line of "A different figure for" is checked
  only by `OptionsService.pay_problem`, on Add, on Change and on save; `OptionsService.pay_key` says when two lines are
  the same role, and `OptionsService.own_figure` (`salary.from_czk`) turns an estimate into a figure in your currency.
  The CV's level is read only by `agent1_cv.seniority()`.
- **Find-as-you-type matches the start of a word** (`win.matchesStart` in Main.qml): the country picker and the
  suggestion fields use it. Do not filter a list with `indexOf` on its own.
- **Postings are scored only through `agent3_letters.Scorer`** (the batch prompt, the J-id answers, the one-by-one
  retry, the limit wait). A caller says only what it keeps (`record`). A job that got its documents ends with
  `mark_ready`, in a search and in `generate_for`.
- **A mail is read to 2 MB; a reply goes to an application first.** `Mailbox.MAX_MESSAGE_BYTES` (IMAP partial `BODY.PEEK`); `email_client._likelier` orders jobs at one company and role: application before lead, then furthest along, newest (`match_job`, `job_of_company`). The widget's summary after the weekly run is `WeeklyRun.after`: its fault is logged, never the run's code.
- **A browser is a `chrome.Browser`**: its names, its switch, its messages and its AppleScript. A new browser is one
  more entry in `chrome.BROWSERS`; code that needs a browser's field asks the object, never a position in a tuple.
- **Two company names are one company only through `email_client`.** `same_company(a, b)` is the loose rule: is
  this name at that company. `surely_same_company(a, b)` is the strict rule that groups jobs for a reply: equal
  `norm_company`, or all `company_tokens` of one name are in the other ("Acme" and "Acme Robotics s.r.o." yes, "Red Hat"
  and "Red Bull Racing" no). `match_job` groups jobs with it, so a reply goes to the application and not to a lead with
  a longer name of the same company; `job_of_company` takes only a surely-same name, then the role, then `_likelier`. All words are compared
  through `email_client.words_of`, without accents. Never compare
  by "any shared word": "Accenture Czech Republic" and "PwC Czech Republic" share one. A legal form
  ("spol. s r.o.", "Corp", "LLC", "Limited") is never a word of the name: `email_client.LEGAL_WORDS`
  is the one list, for the company key and for the name words.
- **A reply moves an application only through `email_client.status_after`**: forward only, a decision (a rejection or
  an offer) from any status. The scan, the progress check and filing a reply by hand all ask it. Until 1.5.3
  "rejected" was final, so a company that rejected one role and later made an offer never counted as an offer. An
  interview does not reopen a rejection. **The newest decision counts, by the date of its own mail** (`decided_by` in
  `progress_rows`), never the newest mail: a meeting after an offer changes nothing, and a confirmation does not bring
  back an offer you turned down. For a reply the app files by itself, `status_from` adds two limits: an offer reopens
  an application that is rejected or on hold only when it is surely that company's, and an offer with no role belongs
  to the application that got an offer before this one's first offer, also when that offer is closed by now.
  `follow_replies(only="offer")` runs before a scan reads new mail: a mail that names no role goes to the application
  furthest along, so an offer must be in place first. For the same reason a scan reads its mails oldest first: a
  contract without a role follows the offer that names it. Merging two records keeps the newer of an offer and a
  rejection. The Excel report counts offers by status, as the window.
- **Which application a stored reply is about: `reply_filing.Filing`, before every pass over the replies.** A mail is
  filed when it arrives, with what is known then; a later mail can show that it was about another application.
  `settle` files a reply that has no application (once: the old way asked again at every pass, and one rejection
  closed one more waiting application each time), then brings the mails about one offer together. A mail moves only
  when it names no role (`email_client.names_role`), exactly one application of the company has an offer that names
  its role, and the mail is an offer, or came after its own application was rejected and after the company had written
  about the one with the offer. A rejection never moves (it could close the offer), and nothing moves to an offer that
  was withdrawn, or an application you closed, before the mail. **The move is in the database at once, the status in a
  list that a pass may never save** (a search, `status.py rebuild`): `moved_from` in `responses` says where a mail
  was, and every pass takes the offer back from an application it left. **What the person filed is theirs:** `by_hand`
  in `responses`, set by File under… and by a pasted reply, also for "none" (replies filed by hand before that column
  carry no mark; pasted ones got it). While a scan reads, the sender and the subject win over the company the model
  names; a word in the text alone ("make") does not. Cut a name or a reason at a whole word with `textfmt.shorten`. Split a text into words only with `textfmt.words`: `fold` alone
  glues "Contoso–Junior" together.
- **Every call to Claude goes through `llm.ask`,** which refuses while `ANTHROPIC_API_KEY` is set, or another setting
  that bills a paid account (`config.PAID_SETTINGS`: a key or token, another address, a cloud provider, a profile). A base URL that is
  only Anthropic's own address (`config.OWN_ADDRESS`) moves nothing, so it does not count (#93). The list follows
  Claude Code's documentation (Foundry, Mantle, Claude Platform on AWS, a Bedrock bearer token, an Anthropic profile or
  federation rule; checked 12 Nov 2026) plus two switches the bundled program knows (Google Cloud, a gateway), and the program reads none of the person's settings files
  (`llm.options_for`: `setting_sources=[]`; proven with one real call that sign-in still works). An error's text reaches
  the window only through `trouble.said` (scrubbed), and every line of the weekly log through `weekly.ScrubbedLog` (whole
  lines only: a key printed in two parts is one line). A guard in `tests/test_bridge.py` reads the syntax tree and fails
  on raw error text; each allowed place is listed there with its reason.
  Do not add a second way to ask.
- **A CV's sections are found by their headings, whatever they are called** (`cv_tailor.sections`):
  never by a fixed list of names, or another person's CV loses a section.
- **Caches that outlive one search** are wrong in an app that stays open for days: each
  `job_sources.JobSource` forgets what it read in `reset()`, which `agent2_search.search` calls first.
  A new board is a new `JobSource` in `job_sources.all_sources()`; the search itself does not change.
- **A new search filter is one `Sift` in `agent2_search.SearchFilters.sifts()`**, in its place in the order. The
  duplicate check stays last (`apply`): it keeps one copy only after every filter that can drop a copy has run.
  The country of a search is `filters.Placement.home`: never work it out again from the city or Options.
  The window and `run.py` (the weekly run) make the search with `SearchSettings.from_options` and add its
  postings with `take_in`: a new setting or step goes there once, not into each of them.
- **The folder `backups/below_your_limit`** holds documents that can be put back. The automatic
  clean-up of old backups must never count it as a backup.

- **Heavy work in a background thread still holds the window up.** Python runs one thread at a time, so
  thousands of small steps in a worker (the Insights keywords were 59,000 searches) make every call from
  the window queue behind them. Give such work short rests (`keywords.read_ahead`), keep it away from
  animations (it starts after the welcome screen), and keep `sys.setswitchinterval` in `app_qt.py`.
- **Qt says a paragraph begins where its box begins, not where its words stand.** A line that did not fit at the end of a
  page is drawn on the next one while the block still "starts" on the old one. The PDF builder asks for the first
  line's place (`top_of`); a heading was left alone at the bottom of a page before it did.
- **A browser's scripting dictionary must be tried, not read.** Opera GX's file names the command that runs a script in a
  page, inside a comment: a search for the words found it, and the first live request failed. Ask the browser a harmless
  `1 + 1` before saying it works. A refusal the app does not know is now written to the trouble log with its text.
- **A list's own entries must not be part of its name.** A label that is only written beside a list is found by reading the
  words around it. With 250 countries the entries filled the 300 characters read, the label was lost and the list was left
  (first real form, 10 October 2026). `beside()` in `form_fill.READ` reads the words without any list's entries and stops at a
  block that holds other fields; test forms need lists as long as real ones (`tests/fixtures/forms/lists.html`).
- **The trouble log is data too.** `trouble.note` is sent to a spare folder by the test guard; two test lines reached the real
  log before that.
- **A text field does not let go of the focus by itself.** In Qt Quick a press on empty space leaves the field
  outlined with its cursor blinking. Every window with a field needs `FocusCatcher {}` in its background and as the
  first child of each scroll area (it also covers the space under short content); a test fails for a window without one.
  A list (`ListView`) beside a field needs `FocusCatcher { z: 2 }` over its rows: the rows take the press, so a
  catcher under them never sees it. It passes the press on, so rows and scrolling work as before.
- **Every box a person types more lines into is a `BoxEdit`** (#69): it fills its frame, so a click anywhere in the
  frame lands in the text, and Tab / Shift+Tab move on (`tabkeys.js`; a `TextEdit` types a tab). In a Flickable it
  gets `flick`, so the cursor stays in view. A test fails for an editable `TextEdit`, or a `TextArea` without
  `TabKeys.moveOn`, anywhere else.
- **A one-line field that stops at its limit says so with `AtLimit`** (#70: the field's own maximumLength, from
  `win.limits`). A chip is a `Chip`: as wide as its text, never wider than its row, so a long one wraps (Options roles,
  `TagEditor`, `ChipFlow`). Later: the "takes up to N characters" sentence is still built in several windows.
- **Nothing slow runs on the window's thread, and nothing is opened silently** (#79): the letter save and the single PDF
  (LibreOffice) answer through `letterSaved` / `pdfReady` (`JobSlots._in_background`, a fault in words and its kind in
  the log). `Desktop.open` returns whether the file opened (`open` runs to its end), and every opener answers with
  `Desktop.opened` ({ok}, or the reason in words: a folder, a file, or the caller's own line such as
  `Desktop.POSTING_FAILED`), so none ignores a failure (#104). `open_doc` opens only `JobsService._DOCUMENT_KINDS`. An action that asks Claude
  for one job or changes the list asks `Bridge._busy_with_run` first. Moving many
  stale documents writes the Excel files once (`shelve_docs(render=False)`).
- **Options checks the career sites before it saves anything** (`OptionsService.companies_problem`, the same
  `_companies_checked` as `save_companies`), so a refused site leaves Options unsaved (#67). A chosen master CV is read
  in a thread (`Bridge.chooseMasterCV` → `cvSet`). A scan's error names its own mailbox (`email_client.mail_host_of`).
- **The suite guards itself** (#79): it does not start when the data folder is a real one (`pytest_sessionstart`),
  `webbrowser` raises in every test, and a browser-engine test that cannot start fails on CI (`CI` set) instead of
  being skipped. A fixed pause stays only where it proves that something does NOT happen, and says so.
- **A speed test asks `conftest.at_once`**, never the clock with a limit of its own. Over the limit it measures how slow
  the machine is at that moment and allows up to five times as long: a game beside the tests, or a small GitHub machine,
  made good code red at a fixed 4 seconds. The limit grows only as much as the machine is slower, so a check that was too
  slow before is still caught. To see the tests on a slow machine: `taskpolicy -b python -m pytest …`.
- **An answer sent from a worker thread must carry plain values.** The start-up check travels inside the
  connection answer as text (`info.health`, JSON) and the window parses it.
- **Where the data is, is decided once, when `config` is imported.** `config.DATA_DIR` comes from
  `home.DataHome`; modules keep paths made from it. So the one-time move into the Library happens in
  `app_qt.main()` before anything reads data, and the app then starts itself again. Tests set
  `JOBHELPER_HOME` to a temporary folder in `conftest.py`, and the guard watches both the Library
  folder and the old `data/`.
- **The weekly run is one LaunchAgent for the whole Mac, outside every data home.** With `JOBHELPER_HOME` set
  (`home.overridden()`), `schedule` neither reads nor writes it (`schedule.problem`): before, a check on a sandbox
  home pointed the real weekly run at the sandbox at start-up, and saving Weekly run there made a real one.
- **Only one process changes the job list at a time** (`store.RunLock`, an `fcntl` lock on `.jobs.lock`). The weekly
  run waits for it (`WeeklyRun.WAIT`, sleeping outside the lock's guard) and gives up with `BUSY_CODE`; the window takes
  it before each search, scan and rescore (`_claim_jobs`) and lets it go in `_set_running(False)`. `save_jobs` holds it
  for the write (`RunLock.holding()`, raising `JobsBusy`); a change in the window holds it from its first read to its
  last write with `api_base._holding_jobs` (JobEditor.change, restore, repair, bring back, Trash, reminders, the
  assistant's Undo and Add), which turns `JobsBusy` into the usual refusal. The lock is per process, so the window's own
  saves inside its run go on; a disk without file locks counts as unshared. `run.py` and every `status.py` command
  that changes jobs hold it for their whole run (`RunLock.command`; `status._changes_jobs` says which), so a long run is
  never stopped half-way by a refused save. A lock file that cannot be opened is refused with `RunLock.CANNOT_OPEN`
  (`RunLock.fault()`), never an exception; tell the person `RunLock.refusal()` (the reason, or BUSY), never BUSY
  itself. `run.py` reads its options before it takes the lock (`--help` answers at once). A run start that raises must
  give the lock and the running state back: use `RunSlots._begin_run`, never a bare `Thread.start`.
  `vault.protect_all` writes `jobs.json`, so call it only inside the lock and only for a command that changes data
  (`status._changes_jobs`). `repair_statuses` and `restore_data` refuse during the window's own run.
- **Two threads of the window share one process, and the process lock does not keep them apart.** `RunLock.holding()`
  takes the per-process section lock `_edit` first, then the claim (`take()`, no wait), so every window change and
  every `save_jobs` is one section. Never call Claude, make a PDF, use the network or wait for another thread inside a
  section: the window's other edits wait for it. A long action that makes several changes (the assistant's Undo) holds
  only the claim (`take()`) and lets each change take its own section; a step that writes the disk list itself checks
  `live` again inside its section (a run may have started since). A run keeps its claim through `take()` only and
  never holds `_edit`, so a hand edit waits for one short section, not for the run; the run's workers read the list
  and publish `live` inside one section. Lock order: `_edit`, `_guard`, flock.
- **A Keychain that does not answer is not "no check".** `integrity.changed_titles()` gives `integrity.NOT_CHECKED`
  on `VaultError`, so the Account card and the start-up check say so and a search is refused. The card's Data protection row shows `integrity.NOT_CHECKED_CARD` (`connections()["changes_unchecked"]`, `["changes_msg"]`; `integrity.not_checked(titles)` tells the case) in the warning colour with a **Check again** pill (busy until the answer), and offers no Approve or See what changed for files that were not checked. `ensure_baseline()` never
  signs a new list while a signed list is on the disk, even a damaged one, or when the Keychain lost its mark: that
  would approve a changed file (a damaged list shows every file as not signed, for the person to approve). The signed list is written with `vault.write_plain` (whole or not at all), and so is the career-site list
  `companies.json` (`api_options`): a half file would read as changed. Approving is one step at a time
  (`integrity._MANIFEST_LOCK`, re-entrant): the master CV is approved on a worker thread while Options approves the
  career-site list, and without the lock one write lost the other's entry; the first signing (`ensure_baseline`) checks and
  signs inside it, so two starts sign once.
- **Every write of a data file reaches the disk before the app goes on:** `vault._write_atomic` flushes and syncs
  the file, then the folder after `os.replace`. A restore copies the damaged file aside (`set_aside(..., move=False)`)
  and writes over it only after that, so a failed write leaves it in place.
- **Test copies of Check backups are pruned on their own** (`housekeeping.TEST_COPY`, from `vault.RESTORE_TEST`): the
  newest one is kept, and they never count toward **Keep backups**, which keeps the newest real backups (0 keeps all).
- **One missing file in My details keeps the others** (`details.load` checks each file row on its own).
- **Word files and PDFs hide text from `git grep`.** The first privacy check missed a real CV in
  `tests/fixtures/*.docx` because the text is zipped. `scripts/push_check.py` opens them, and the
  pre-push hook runs it on every push. The repository will be public. It never passes what it could not read: a Word file or PDF it cannot open is a finding, and git giving less than asked stops the push (#146). A master CV that is set but cannot be read, or has no clear name at its top, Options that do not open and an unreadable `push_check_words.txt` stop it too (owner, 25 Dec: "Yes, stop the push"). With no CV set, the push works and the output says what was not checked. It needs Git 2.50 or newer (`git rev-list -z`). It also stops when the CV analysis or My details holds a name that shares no word with the CV's first line (a headline above the name). A private word in a printed place is shown as "[hidden]". File endings are matched in any case (`.DOCX`). A picture ending counts only when the file holds a zero byte, so a text file named `notes.PNG` is read, and lock files are read too. A new branch has no remote tip: git then gave the whole history (1.7 GB) and the check took minutes, so what a remote's `main` has is left out. Not what every remote branch has: a branch deleted on GitHub stays in `refs/remotes` here, and its files only look public. A hook line that is not understood stops the push. Annotated tags are checked too (message, tagger email, tag name): the hook reads the tag objects that the push sends; by hand it reads the annotated tags that no remote has, asked with `git ls-remote`, and a remote that does not answer means the tag is checked. GitHub's macOS image has Git 2.56 (looked up 25 Dec), so the push-check tests need no skip. Known open points, not checked: the file of a tag that points straight at a file, file names, UTF-16 text, and zip types other than Word.
- **In the sandbox, "home" is the widget's container.** `homeDirectoryForCurrentUser` / `NSHomeDirectory()`
  point to ~/Library/Containers/<widget id>/Data; the real home comes from `getpwuid(getuid())`. The
  temporary-exception path in the entitlements is relative to the real home. After installing a new
  build, `pkill -x JobHelperWidget` makes chronod start the new binary at its next refresh.
- **The app asks macOS to redraw the widget, from its own process.** Only the app that holds a widget may call
  `WidgetCenter`, and chronod checks the caller is the app's main program: a second program in Contents/MacOS was
  refused ("Resolved bundle path does not match executable", ChronoCoreErrorDomain Code=10). So the app loads
  `Contents/Frameworks/libJobHelperWidgetReload.dylib` (widget/WidgetReload.swift) with ctypes and calls
  `jobhelper_reload_widgets()`. Reloads come from a daily budget, so
  `widget_feed.WidgetReloader` asks only when what the widget shows changed (usage alone: every 30 minutes at most).
  Buttons inside a widget need App Intents metadata from Xcode; with the Command Line Tools only, there is no refresh button.
- **A passed date leaves "Coming up" one hour after its time** (`planner.PASSED_AFTER`, `planner.leaves_at`). The
  summary for the widget carries that moment with each date ("leaves"), so the widget has no copy of the rule: it
  hides the date then (`When.gone`) and puts a timeline entry there, also when the app is closed.
- **Notifications come from the app's own process** (`macos/Notify.swift`, `notify.AppNotifier`). A script app
  (osascript applet) cannot ask macOS for permission, so macOS kept every notification without showing it, also
  not in the Notification Center. macOS asks an app once; a question that goes away unanswered (the program
  ended) counts as "Don't Allow", which only the person can change in System Settings. So `--notify-test`
  waits for the answer, and Options says in red when notifications are off.
- **A widget extension must start in `_NSExtensionMain`.** Linked like a plain program (entry `main`),
  `WidgetBundle.main()` returned at once on macOS 26: chronod logged "query failed … Code=4099" and the
  gallery stayed empty. Link with `-Xlinker -e -Xlinker _NSExtensionMain`. Read logs with `/usr/bin/log`:
  in zsh, `log` is a builtin and prints nothing useful.
- **The widget is built without Xcode.** `swiftc -application-extension` + an `.appex` with
  `NSExtensionPointIdentifier = com.apple.widgetkit-extension`, ad-hoc signed with sandbox
  entitlements (a temporary exception for one home-relative folder), then the app signed again.
  `pluginkit -m -i local.jobhelper.app.widget` shows whether macOS knows it. Dropped Qt parts left
  SYMLINK entries behind that broke `codesign --strict`; the spec drops those links too.
- **An app started by Finder or launchd works in `/`.** The Claude program watches its working folder
  ("Watching / for /.claude to appear" in its debug log), and that made macOS ask the first user of
  JobHelper.app for Desktop, Downloads, Music, removable disks and other apps' data. Everything now
  works in `config.work_dir()`; tests in `test_packaging.py` keep it so.
- **A packaged app carries only what it can see being imported.** A module loaded by name
  (`importlib`, the weekly run's `run`/`status`, `PySide6.QtQuick` for the picture) must be in the
  spec's `hiddenimports`; the window check of the built app fails when one is missing.
- **Opening the real window uses up reminders.** `Bridge.remind` marks the reminders of the day as given.
  A read-only check of the real window must replace `ui_api.Api.due_reminders` with an empty list; a
  check on a day with an interview once used up that day's morning reminder.
- **Under test the window's loop keeps Python to itself for one whole wait**, so a worker only moves
  between two waits. `Ui.wait` waits in short steps for that reason; do not call `QTest.qWait` directly.
- **Rows made by a `Repeater` are not found by `findChild`.** Use `ui.seen(part)` / `ui.drawn(name)`.
- **The usage numbers are a snapshot from Claude's last answer.** `usage.windows()` corrects them: a
  refusal fills the window it names until its reset; a window past its reset time is unknown (`reset_passed`), never
  "empty": Claude Code uses the same subscription. Everything that shows or tests the limit goes through it. A number
  older than `usage.STALE_AFTER` (one hour) is `stale`: the card shows "as of" and its time, and the widget shows "–".
  Each window keeps its own figure and reset time. While the weekly window is used up, the 5-hour one also gets
  `held_until` (the weekly reset; nothing can be used before then), and the card shows both times.
  `usage.refresh_due()` (`usage_info()["should_refresh"]`) says when one small question to Claude is worth it: the
  last reading or question (`note_try`, kept in memory for this run, never written: a damaged usage.json must not be
  written over) is older than `usage.REFRESH_AFTER` (10 minutes) or a window reset since, and never while a refusal
  holds. Without it, a question that brought no limits was asked again on every look. A time ahead of the clock (the
  clock was set back) is not trusted. The window looks every minute while it is active, in front (`usageTick`, stopped when minimised, on another Space or behind other apps), at each reset
  and when it comes to the front, never during a run. The start-up question and the **↻ refresh** button ask at once
  (`force`), whatever `refresh_due` says. The card's bar shows what is left.
- **A message over an open window (the toast) ends when the last window closes** (`Main.qml`
  `onDialogOpenChanged`); the status line keeps the words. Before, it came back on the next window.
- **Every dialog is built from one shell:** `DialogHeader`, `DialogTitle` (17 px, plain text, wraps), `CloseButton` and
  `DialogFooter`. A new dialog uses them, never its own margins or title size (tests/test_window_main.py checks it). The
  toast keeps above the `DialogFooter` of the window in front when that window leaves no room below it
  (`Main.qml` `toastBottom`); the limit notice is a warning card and keeps its own layout.
- **A red line says which box it is about** (`Blame.qml`): the window sets the message with `say(text, box)`, and the
  box with that name turns red (About you, the companies in Options, the company notes, the mail fields on the start
  card). A message set any other way, or cleared, is about no box. Do not guess the box from the text in the field: the
  code that finds the fault names the box (`mailhosts.server_for` gives `about`, `email_client.try_login` and the
  bridge's mailbox save give `field`, About you's `problem()` gives `{text, box}`).
- **The window is taken down before the bridge** when the app closes (`app_qt.shut_down`), or every binding
  that calls the bridge prints an error on the way out.
- **One claim check for every text in the person's voice** (`claims.ClaimCheck`): the letter, the form answers and
  the interview preparation ask it; only the interview allows the honest bridge ("I have not used X"). Its terms are
  the never-claim list plus the posting's skills that the CV and the notes do not show (`keywords.claimable_missing`,
  #78, with their other spellings, `keywords.names_of`: "k8s", "M365", only spellings unlike a word, `_UNLIKE_A_WORD`; names that are also ordinary words,
  `keywords._ORDINARY`: "Excel", "Swift", "Go", "REST", "PLC", "Agile", are left out, because the
  check is case blind; the spoken languages, `keywords.SPOKEN`, the one list of keywords, insights and prefilter, have their own rule below).
  A claim is CLAIM's wording, any first-person verb in the past tense, or ongoing work ("I have
  been using", "I'm running"), an adverb allowed before it (`claims._DONE`; not `_NOT_DONE`: noticed, reached out,
  joined, "I'm looking forward", "I did not"). A few verbs are judged by what they act on, not by a list (#113,
  `claims._BY_OBJECT`, `_work`): trained, completed, reviewed, submitted, spotted, applied, finished, passed, earned are work
  ("I trained the team on Terraform") unless they act on learning (`_LEARNING`: course, training, webinar, certificate,
  class, degree, exam …), on the application (`_APPLYING`: my application, CV, letter) or on the posting ("the role",
  "your posting"); "applied for / to" a job is no work. A second verb joined by "and", "," or "then" in the same
  first-person clause counts too ("I sent Kafka events and built consumers") until a new subject starts it
  (`_clause`). Owner's decision (a, #113): a CV-style fragment that opens with a past-tense verb ("Built pipelines in
  Kafka.") is the person's own claim (`_fragment`; a name that looks like a verb, "Ahmed built", is none). A digit right after a letter ("k8s", "S3") is no
  figure in the text checked (`claims.STATED`; a source still backs with any digit, `FIGURE`). Owner's decision (c, #113):
  "Q4" and "H2" are no figures, and nor is a version, a dotted number after a tool's name ("Python 3.12", "Python3.12",
  "v2.1"; `claims._version`); "Java 17" and "Python 2.5 years" still are. Measured read-only on 53 real letters with their job: 0 letters flagged before, 8 after:
  7 "Troubleshooting" and 1 "Microsoft 365", neither named by the CV or the notes (true claims by the rule). Owner's decision
  (8 Nov, #113): a soft skill such as troubleshooting stays as strict as a tool, and a sentence cut after the retry
  is named in the job window (`cover_letter.cut_claims` / `note_cut` → `letter_cut`, one decision per sentence in
  `_cut_reason`, also for a sentence that admits a gap), pointing to More about your work.
  Owner's decision (b, #113): a spoken language (`keywords.SPOKEN`: English, Czech, German, French) said with a level
  word (fluent, native, bilingual, speak, speaker, mother tongue, A1–C2 …) is a claim when the CV and the person's notes
  lack it (`claims.spoken_claims`, `keywords.spoken_missing`; the terms of `cover_letter.unverified_terms`). "German
  company", "German-speaking customers", a wish, "your clients speak German", "I do not speak German" and "I excel at" are
  not claims; Excel stays out of the name check. The languages go only into the check list of the letter and the answers,
  never into the adapted CV's never-claim list, which would cut its language lines. English is never missing (main session,
  14 Nov, final): the letter, the answers and the interview preparation are in English, so "I write in English at C1" is no claim
  even when the CV lacks the word; Czech, German and French still are. A level that states what the job needs ("Fluent English is
  required", "German is a must", "… preferred") is no claim (requirement skip). An opening past participle + preposition is about
  the employer (no claim) in three cases only: the clause after the first comma starts with your / their / its ("Designed for scale,
  your platform is impressive"); it starts with the / this and the phrase before the comma holds a year and names no tool the CV lacks
  ("Founded in 1998, the firm …"); or "your" or a posting word comes right after the preposition and the phrase names no tool the CV lacks ("Attracted by your …", "Posted in your job ad: …"). So "Worked
  on Kafka, the event bus, at Contoso." and "Worked with Kafka in your industry for years." are claims; "Worked on your Kafka
  migration" may still read as no claim. "Used <tool> for …" as a CV-style line is a claim. Known false alarm: "Designed for scale, the
  platform is …" reads as a claim (a missed claim costs more). "wrote / emailed to you / to your …" is no work (the letter's own
  frame): "Attracted by your Kafka stack, I wrote to you." is no claim; "I wrote Kafka consumers" is. Fixed in #131 (15 Nov): an opening phrase with a
  year that names a missing tool before ", the …" ("Migrated to Kafka in 2021, the team saved hours.") is work, while a founding
  phrase with no such tool stays clean; "the" plus a posting word before a missing tool ("Worked on the listing pages for Kafka")
  is work; a language as the subject with a level ("My German is at B2 level.", "My German level is C1.") is a claim (English
  never); past forms with "re-" (rebuilt, rewrote …) are work; a dotted name (Node.js) in an opening phrase does not end it;
  "I have written to you", "I emailed you", "I messaged you about …" and "I phoned your office about …" are the letter's own
  frame, no work. "your" plus the people the letter goes to ("your recruiter", "your hiring team", "your office") is the letter; "your" plus a thing ("I wrote your Kafka connector about retries") stays work. Known false alarm: a founding phrase that names a missing tool ("Founded in 2012 around Kafka, the startup …")
  reads as work. "sent" and "e-mailed" are not read as verbs on purpose ("…, I sent my CV" stays clean), so "I sent Kafka events
  to the warehouse" is no claim.
  Measured read-only (#113, 14 Nov): 53 real letters read only – invented employers 0
  before and after, letters with warnings 8 before and after with the same texts.
  The golden set `tests/fixtures/letter_evals.json` (invented people in four professions, every case labelled) runs in
  `tests/test_letter_evals.py`: change a prompt or a claim rule only with it passing in every profession, and add a
  case for each false alarm or missed claim; never change a label to make a run pass. Its copy guard also finds a held-out
  sentence that holds a shorter development sentence whole; five pairs (h113-1, h113-3n, h113-4n, h113-6n, h149-52) are
  listed by name there as not truly held out. How an answer is read (JSON,
  a short refusal, one score, the batch score shape) has its own rows in `tests/fixtures/answer_evals.json`
  (`tests/test_answer_evals.py`, #145): a new answer shape that the app reads wrong becomes a row first. In the
  preparation, `Preparation.voice()` is the one list that is both sent back to the model and marked for the user:
  a part added to the sheet goes into that list, or it is checked in one place only.
- **A figure Claude writes must come from somewhere** (`claims.unbacked_figures`, sources from
  `cv_tailor.figure_sources`; the adapted CV's PROFILE asks `cv_tailor.profile_problems`). Your own texts back any
  figure: the CV, the notes, the About you facts and what you typed (a rewrite hint, your letter). References (the
  posting, the job's title, company and location, the question, an
  earlier answer) may be repeated ("your team of 50"), never claimed as your amount ("my 5 years", `claims.as_quantity`).
  The letter and its rewrite send a figure back once, and a letter keeps no [square brackets]; the form answers send it
  back once, their rewrite marks it. What is left is shown (`letter_figures`, refreshed on every save; the answer's
  `check`, joined to its other notes). An amount needs a whole figure of your own: the month of a job date ("05/2019")
  or a part of a version ("Python 3.5") never backs "5 years" or "3 years". "60k" and "1.5M" are read as numbers.
  Known limits (heuristics, not a parser – accepted 23 Oct 2026):
  - figures are compared, not claims: a whole "3" anywhere in your texts backs every "3";
  - a reference figure used without a unit ("a team of 12" from the posting) passes; the unit list (`claims._UNIT`)
    decides what counts as an amount, and hyphen forms ("a 5-year record") and number words above twelve are not read;
  - an honest repeat of the question's own amount ("30 days works for me") gets a note;
  - a true figure you typed into the letter by hand keeps the job window's line until the letter no longer has it.
- **Options ask the back end, never a copy** (window review H1/H9, 30 Oct): the career-site token rule is
  `scrapers_ats.is_token` (the window asks `bridge.companyTokenProblem`; its own `isSlug` allowed dots and the company
  was dropped at Save as "saved"), the country rule is `OptionsService.country_problem` (a country `places` knows), and
  `save_companies` returns `{ok, msg}` when it leaves a company out. Messages name a setting by its window label
  (`OptionsService._LABELS`). `optDialog.firstProblem()` is the one list of what stops a save; `recheck()` runs it after
  each edit, so a red line goes when the fault is put right and closing asks again.
- **The master CV decides the shape of KEY SKILLS** (`cv_tailor.MasterSkills`): labelled "Label: items" rows may be
  regrouped (4–8) and may leave out what the posting does not care about (the approved example does); a plain list
  without labels keeps its number of rows and every skill (except a skill cut to fit one page), and a skill the model drops is put back. An item cut to fit
  the page is always named in the job window (`cv_check`). Before, a one-line plain list came back as five labelled
  rows, and the line budget cut each row to one item (hands-on check, 29 Oct). Rows that mix the two shapes, or no
  rows found, get the general rules alone. The cut items go to `cv_left_out` (its own amber line, `cvLeftOut`), never
  into `cv_check`, whose line says "which your own CV does not mention".
- **Work stays with its employer** (`claims.EmployerCheck`, used by the letter, its rewrite and a hand-edited letter):
  a position is a line "title, separator (– - | or a comma), employer, dates" (a range, or a year in brackets) that is
  no bullet, no degree (BSc, "Master of …") and no place of study unless its title names a job ("Teacher – … School"), and is not under a study section (EDUCATION,
  CERTIFICATES …, also letter-spaced); its employer's names are words after the separator that the CV uses only in
  position headings (case counts, title words such as "Freelance" never), two roles at one employer are one, a word two
  employers share names neither, and the company written to names no former employer. A sentence that names exactly one employer must not name work the CV gives only to another position. A later sentence that points back to it counts too (see "A later sentence"). What
  is left goes to `letter_misplaced` (its own amber line, refreshed when you save the letter); a rewrite is sent back
  once, then given. A skill the CV names only in its skills part (under no position) that the letter places at one named
  former employer is misplaced work too (#149); learning ("at X I learned about Docker", "picked up ... basics") is not. A language (a "Languages:" line) and a soft skill or way of working in the skills part (a quality-shaped word, the labels soft skills, personal, interests, and agile, scrum, kanban, lean, waterfall) are no tools and never give this note. A product named like a quality ("Clarity", "Insight") stays a tool; "Empathy" is a quality (`_QUALITIES`). A skills-part term is named wherever it stands in the sentence, also as its first word.
  The same rule reaches the interview preparation and the form answers, and "in my current role" names the CV's current
  position. Measured before it shipped on 74 real letters: the first version flagged 33, this one 0 (it
  reads 2 of the owner's jobs; a degree word late in a title, "(Pre-Diploma Practice)", once hid one).
  An employer the model invented is `EmployerCheck.invented` (#63, #109): a first-person sentence of work "at" a name, "for" a
  name only after a word of employment (worked, interned, intern ...), "with" a name only with a legal ending (Ltd, Inc;
  not Labs or Group), the name followed by punctuation, a linking word or a time word ("last year", a number). Also
  caught: the second of two names ("at Contoso Labs and Globex Labs"), "my work / time / experience at X", a name after "joined" or "employed by", after a role noun and "for" that is the
  candidate's own ("Developer for X", "as a tester for X", `_roles_for`; "I built a manager for Slack" is a thing), a
  curly possessive ("Fabrikam’s office"), a lowercase name that ends in a
  firm or workplace word (`_WORKPLACE`: "at contoso labs"), and a name after character 500. A name is known when the
  whole name, or its first word that is not a generic word (`_GENERIC`: software, cloud, systems ...), is in the CV, the
  company or the posting and a source writes that word with a capital ("Present Labs" is not cleared by "2024 – present", #113). No name: forms of address, weekdays, months, events ("PyCon Prague"), idioms ("at Scale",
  `_AT_IDIOMS`), a one-word name the CV or the posting writes in lowercase (never the letter itself: the model would
  clear the name it made up), a place right after a visit ("I interviewed / spoke / presented at X"), and what a wish
  names; "at Contoso's" is Contoso. Sent back once, then
  `letter_invented`, its own line in the job window ("It names X as a place of your work, but your CV does not name it").
  Measured read-only on 53 real letters (13 Nov): 0 flagged before and after #109, and no other letter warning
  changed. A fixed labelled set of sentences in tests/test_claims.py must stay as labelled. Not caught (the list is in the
  docstring of `invented`; owner, 13 Nov: first person only): a lowercase name that ends in a field of work ("at globex
  audit"; one of three known gaps of the golden set at that time (the other two: a second lowercase "… tooling" name, and a misplaced-work case where the employer check does not take the words as named work), which pins its current output; the 85 held-out cases h113-* were written before the code, but some ids were seen during development: exact copies h113-1n-dev-course, h113-4-dev-present-labs, h113-6-acc-fluent, and nine near copies named in the fixture's `about`), the middle names of a list of three, a lowercase name after
  "my work at", "we built ... at X". Known false alarms: "my time at" an event whose name has no event word ("My time at
  PyCon Prague was fun"); "Java 17" is still a figure (no dot; owner to confirm later); "applied" counts as work only when it acts on something, and not when it then goes "for" or "to" a word of
  `claims._APPLIED_TO` (the words of `_APPLYING`, such as posting or application, and job, position, company, role, "your"); a role said of another person with "as" is read as the candidate's. Still not caught: a duration ("over the
  past year"), a claim no position names ("used Docker daily"), and a job whose noun is not in `claims._JOB_WORDS` (#66 added the nouns at places of study: pianist,
  postdoc, fellow, dean, director …, and the phrase "working student" in `_JOB_PHRASES`; "student" alone stays study).
- **The claim rules read a wish, a team and an interest more closely** (#82): a wish also ends at ", having / after /
  since / while" and "having built" claims; "where we use / run / have …" (present tense only) describes a team, so
  "a team where we built" still claims (the team clause ends at "I" or "but", and is cut before the wish: "I would love to
  join a team where we use Kafka" claims nothing, #109), "lead with / by" is a manner, and
  "my interest in Kafka" owns no Kafka (`_INTEREST`). Measured on 74 real letters: the same one sentence flagged before
  and after. A choice Chrome stopped in the middle of is in the form report to be checked (`FormChoices.unsure`).
- **A profile sentence about working independently needs one in the master profile** (#62:
  `cv_tailor.independence_unbacked`, `_INDEPENDENT`, `INDEPENDENT_NOTE`): a work verb before "independently",
  "autonomously", "on my own" or "without supervision" (not "… of"), or "self-starter", so "autonomous vehicles" is no
  such sentence. It is sent back once, then named in `cv_check`; it is not cut. Only the master PROFILE counts, as the
  rule says. Measured on 73 real adapted CVs: 0 flagged (that real master profile has such a sentence).
- **A sentence of a letter is a claim only where the candidate is the one doing it** (`cover_letter.borrowed_claims`):
  "the role caught my attention because it covers X" describes the role. Measure a change to these checks on the
  letters and CVs already written before it ships.
- **A wish frees only what it names** (`claims.unwished`, used by `ClaimCheck`, `borrowed_claims` and the CV profile check
  with its own interest words): the wish runs from its word to the next "I", "we", "but" or semicolon. Before (audit, 30
  Oct), one wish word anywhere freed the whole sentence ("I built Kafka pipelines and am keen to grow"). "I led", "I
  designed", "I created", "I delivered", "I migrated", "I owned" and "my/our" up to two words before a term are claims too.
  The check also reads a tool the CV lacks when it is stated as knowing, a role or a duty ("I know Kafka well", "I am a
  Kafka engineer", "Responsible for Kafka clusters", "Managing Kafka clusters since 2020"), and after a wish that OPENS the
  sentence and ends at a comma before work done ("Eager to learn Spark, built Kafka pipelines"). A sentence that only
  describes the work ("Building Kafka platforms is demanding work") is not cut; a wish after a subject ("I would love to
  join you, building Kafka pipelines") and a wish that goes on stay one wish; "I know your team uses Kafka" stays clean.
  The fixed word lists for these forms (`_DUTIES`, `_KNOWS`, `_NOVICES` and the words added to `_NOT_DONE`) are accepted
  because the golden set (`tests/fixtures/letter_evals.json`, held-out batches) and a read-only measurement on the real
  letters gate each change before it ships; a new word there needs a case in the golden set first. The fixer saw the
  held-out batch h142 through its case ids, so its recall counts as development; the blind batch h143 (neutral ids) gives
  the held-out number. Low recall is tracked in issue #146.
  A sentence that opens with an "-ing" phrase used as the subject is not a claim: a verb in "-s" right after the
  phrase's object, before an article, a possessive or an "-ing" word, marks it ("Working with Airflow at a client means
  owning the nightly pipelines"; "Managing Kafka clusters since 2020" still is a claim). Known left-over: "Running Kafka
  takes discipline." still reads as a claim. An "-ing" verb is judged by its past form in one place, so "taking a
  course" is learning like "completed a course" (no claim, no "borrowed" note; "I am doing an online class in Spark").
  Blind batch h143 (30 cases, neutral ids): h143-17 and h143-28 were shown to the fixer in the #143 fix round, so they
  count as development. The blind held-out number is the other 28 cases: claimed recall 14/17, false alarms 0/11.
  Its three misses (a present-tense routine like "I regularly perform CPR ...", a gerund subject about one's own work,
  "I serve as the X administrator") are tracked in issue #146.
  False-alarm shapes left, also in issue #146: "Running Kafka takes discipline.", "Tuning SAP matters most.", "Keen to
  work on large, distributed Kafka systems.", "I know Kafka from your posting.", "I am responsible for learning Kafka."
  Decision: "Knowing Kafka, I applied." is a claim, like "I know Kafka well".
  **Impact** (`claims.ImpactCheck`, #149): a vague result about the candidate's own work that the CV and the notes do not
  back ("greatly reduced ...", "became the backbone of ...") goes to `letter_impact` (amber line `letterImpact`, refreshed
  on Save); a draft is sent back once. Gate: the held-out batch h149 in `tests/fixtures/letter_evals.json`, written before
  the code: misplaced recall 0/7 to 7/7, impact 0/6 to 6/6. Second round: two held-out batches (h149-01 to 28, now spent as
  development; h149-29 to 52, with a new person "office"): the whole set is 334/334 exact, 0 false alarms per kind; impact
  recall 10/12. A result on oneself ("improved my English", "made me faster"), a feeling or state (enjoyed, impressed) and
  "better suited ... than" are no result; more intensifiers count (drastically, massively, hugely, tremendously,
  immensely, radically, "a great deal", "a lot", "I greatly reduced ..."), and "They ..." pointing back is read. Two known
  gaps, h149-44 and h149-45, are closed (D1, owner, 12 Dec 2026): a result backs only when the CV or notes name a result about
  the SAME THING (`_thing`, `_about`), not the same word ("reduced order errors" no longer backs "reduced waiting times");
  result verbs are compared by stem (`_stem`) and by two small families of one direction (lowering: cut, reduce, lower,
  decrease, shorten, halve; raising: increase, raise, boost, grow), so "cut food waste" backs "greatly reduced food waste"
  but "cut costs" does not back "increased costs"; improve, save, simplify and speed are not merged. "The number of / amount
  of / rate of X" is read as about X ("reduced the number of order errors" is backed by "reduced order errors"). A result
  with a size and no intensifier
  ("saved hundreds of hours", "dozens of", "thousands of", "millions of") is noted too (D2, owner, 12 Dec 2026), unless the CV
  gives that size with that thing or a number at least that big right before it ("about 300 invoices" backs "hundreds of invoices").
  Number words that count people ("a team of five", "a five-person team", "five senior engineers") get the figure check
  (`claims._counts`); "one", "Q4" and "H2" stay no figures. The Save warnings (`letter_warnings`) name unbacked figures too.
  Every unbacked term of a sentence is named (`ClaimCheck.claimed_terms`; `claimed_in` is its first). False alarm L3 fixed:
  an aside opener (Beyond, Besides, Apart from …,) is dropped, so a sentence that only names a skill and an employer
  gives the skill no work at that employer. The skills heading is a whole heading word ("Toolbox talks" and
  "Biotechnology" are none); qualities are a fixed list (`EmployerCheck._QUALITIES`). Held-out batch h160-* (54 cases:
  logistics, nursing, restaurant), written by an independent writer: its misses are gaps. Known limit R6/P1: two true CV facts
  joined into one result are NOT found in plain code; the model check of D3 (below) reads them.
  Round 3 (h160 measured, per kind before (779dccd) → after): impact 3/11 → 8/11 (the 3 misses are joined facts, left for
  #149 part 2); figures 4/6 → 5/6 (miss h160-13: the CV's "5 %" backs "a team of five drivers", because figures are compared
  without their unit – a known limit); misplaced 1/8 → 1/8 (duties written as verbs and plain nouns are not placed – a known
  limit); claimed 3/5 cases → 3/5 (per term only about 3 of 10: niche products and some languages are not in the
  vocabulary); invented 2/2 → 2/2; false alarms 1/22 → 0/22 after this round (h160-08). Also in this round: a clause that
  says "there" after a clause that names an employer is tied to that employer again, and a letter-spaced skills heading with
  equal gaps ("K E Y S K I L L S") opens the skills part again. The h160 batch is spent after this round: the next
  claim-rule change needs a fresh batch from another writer. Real letters (read-only, 53 letters, 12 Dec 2026, data
  checksum equal before and after): D1 and D2 added no note; one sentence now names a second term; one unbacked figure also
  shows after Save. Measured again read-only on 18 Dec 2026 after the fix round (53 letters, data checksum equal before
  and after): the same two changes and nothing else; the cut and reduce families, the measure words and the "there"
  tie-back added no note.
  Not caught: "we greatly improved" (the team), and a result that names no thing is backed anywhere in the CV and
  notes, not next to that work; "my colleagues greatly improved ..." can raise a note.
  A result sentence that opens with "it", "this", "that", "these" or "which" is noted too, when the sentence before it is
  the candidate's own done work ("I documented each step. It made handovers noticeably smoother."). The golden set has
  only one-sentence cases, so this path is gated only by development rows and the real-letter measurement. Not caught
  there: a result with no pointing-back word after own work ("Then the night shifts got markedly calmer"), a chain across
  a neutral sentence, and verbs the done-work test does not read ("set up", "joined"). A false alarm is possible:
  "I <did> ... . It became the backbone of ..." said about the company.
  **Claim rules of 24 and 25 Dec 2026** (owner, 25 Dec: "Ship solid core only"). One rule ships. "I took over X" and "I
  took on X" are work that the CV must show (`claims._took_work`; owner, 24 Dec); a lesson, learning, the reader's own
  things ("your Kafka questions") and nothing named after it are no claim, "took" with an object stays no claim, and
  "taking X" is as before. A task told by a verb ("the job of running Kafka") stays no claim; "If I took over Kafka, …"
  claims, like "If I built Kafka …" on main. Four rounds also tried, and then dropped: a duty over learning only as no
  claim (it lost real claims: "Responsible for learning Kafka: keeping 12 brokers alive.", "… as the sole Kafka
  administrator"), a note on a result with no strong word, a note on a duty at the wrong employer, a stricter backing of
  results with its comparison of hyphen, possessive and "-ies" forms, "redid" and "retook", and four narrowings of #146
  (a tool known "from" a source, a verb class after a gerund subject, an adjective list in an opening wish, a time or
  place word after a plural). They made new false notes on true sentences or lost claims that main caught: "I raised the
  alarm" read as a result, "Closing the cash desk" read as a noun line, a CV's "customer complaints" against a letter's
  "guest complaints", "calls" backed by "on-call hours". **Decision rule:** a kept piece that gives a new false note or
  loses a claim goes back to main and is not patched a second time.
  **Lesson:** a claim rule that is loosened or added by sentence shape needs the parity gate first. **Parity gate:**
  `tests/test_claim_parity.py` with `tests/fixtures/claim_parity.json` (955 cases, main's own output at 50837ba frozen)
  is two-sided: the branch must say exactly what main said. A difference needs the owner's decision; then the case gets
  the family "changed", with `changed` (the decision, starting "owner, ") and `now` (the new output). A regression is
  never marked "changed". Today 10 cases are changed, all for "took over/on". **Numbers** (exact cases, expected items
  found, clean sentences flagged; main to now): h180 26/56, 6/33, 3/23 to 30/56, 11/33, 3/23; h181 36/57, 12/31, 2/26,
  the same; h182 48/79, 21/46, 6/33 to 50/79, 23/46, 6/33; h160, h170-c and h131 the same as main. Whole golden set: 623
  cases, 513 exact (507 on main), 110 known gaps; seven cases differ from main, none worse. h180, h181 and h182 are
  spent: the next claim-rule change needs a fresh blind batch. Real letters, read-only (25 Dec 2026, 53 letters): no note
  or warning changed against main.
  **A later sentence (31 Dec 2026, #149):** "At X I built an API. I used Docker there." named the wrong employer with no
  note, as each sentence was read alone. `EmployerCheck.misplaced` now carries the one employer named before to the next
  sentence of the paragraph when that one points back (`_goes_on`), and so on; the first sentence that does not ends it.
  Earlier versions let plain sentences stand between and ended the carry by word lists, then by "I" sentences. Each noted
  true sentences ("I also run a home server. I use Linux there.", "My latest project is a budget app. It used Docker.",
  "during those two years"). No list names every other activity, so do not loosen this without blind hard negatives.
  Three blind batches (h190, h191: 44 cases each, h192: 50) shaped the rule. On the last version before the final one,
  h192 gave 11 of 20 found and 1 false alarm in 30, blind. Now they give 3, 6 and 6 of 20 and no false alarm in 78 (main
  0 of 60). The misses are pinned gaps: a false note on a true sentence is worse than a miss. Real letters, read-only
  (53): no note changed. All three batches are spent.
  **Plain code stops here (1 Jan 2027, #149, owner: "Fix both gaps").** A wider rule (words for the job itself reach back
  over the sentences between) found 39 of the 60 cases above, but only 2 of 30 on a fresh blind batch (h201, 70 cases),
  where the rule above finds 1. So it was not kept: people point back in too many ways for a list. Claude's check of the
  letter and of the preparation (kind `duty`) reads these. From h201 came one fix, only for a later sentence
  that points back: a clause with no "I", "my", "we" or "our" is somebody else's work ("The developers there ran PostgreSQL,
  while I wrote the tests"). A sentence that names the employer itself is never parted at "while": that lost "I maintained
  scripts at X, while I ran Docker for the team." h201 is spent.
  **Known limits:** a result with no strong word and a duty at the wrong employer are not noted; "I took over X" after a
  wish with no "I", "I have taken over X" and "taking on a Kafka class" read as on main; wording of study after "took on"
  ("Kafka self-study", "the Kafka learning curve", "a Kafka module") claims. "Running Kafka takes discipline.", "I know
  Kafka from your posting." and the wish list "Keen to work on large, distributed Kafka systems." are known false
  notes, accepted by the owner. "I am responsible for learning Kafka." is a false note too; it is back as on main
  under the decision rule above. Also open: "ML" for Machine Learning, the "there" tie-back reading
  a place, and the counted noun (3,000 customers against 3,000 orders).
  **Measure of a figure** (D4 round, 19 Dec 2026): a CV figure said with a measure (%, a time span, a multiple) backs only the
  same figure with the same measure, so the CV's "5 %" no longer backs "a team of five drivers" (the h160-13 gap). A bare
  "lower" in the CV ("a lower price tier") is no lowering verb; "3,000 customer orders" counts orders. Fresh held-out
  batch h170 (24 cases in `tests/fixtures/letter_evals.json`, two new people "buyer" and "support"). The batch h170 was
  fresh in that round.
  **Model check of the interview preparation** (`prep_facts.PrepFactCheck`, `PrepFacts`; 1 Jan 2027, #149, owner): a
  preparation said "saved time for my colleagues every day", and nothing noted it. After the app MAKES a preparation, ONE
  Claude call compares everything it says in the person's voice with the CV, the notes and the details. It works as for the
  letter (`fact_check.FactCheck` is shared): items checked in plain code, kept under the key `facts`, no call after an edit.
  The preparation is saved BEFORE the check, and a stop leaves `PrepFacts.FAILED`. When Claude named details and none
  of them can be kept, the sheet counts as not compared, never as clean. Every text the check reads is in the editor too
  (`interview_prep.parts`), so the person can change what the card names. The card "Check before the interview"
  stands first in the sheet and also shows the `checks` of plain code, which stood only in the Word files. What a line is
  (heading, item, note) comes with its words from the back end (`KeptFacts.rows_of`): a list of bare texts made the heading
  look like an item, and "Copy all" had left the card out. Held-out set
  `tests/fixtures/prep_fact_evals.json` (batches p201 and p202, 64 cases each, 24 of them hard negatives, blind writers; p201,
  1 Jan 2027: a second blind writer made unclear negatives clear and added parts of the other kinds, before any live run). For a preparation a detail also counts as found when several quotes
  inside it hold 60 % of its words together. Limits of the set:
  the app sends "Based in / Right to work / Can start" as details (so does p202), p201
  "Notice period / Home / Driving licence"; the run uses `JOBHELPER_MODEL` or Sonnet, not the model chosen in the app; one repeat says nothing about steadiness; a wrong extra
  detail in a positive case is not counted by the gate, so read those by hand. A live run needs the owner's yes:
  `scripts/letter_fact_evals.py --prep --batch <fresh batch> --real-calls`.
  **First live run** (1 Jan 2027, Sonnet, p201, 64 calls): all 46 details found, no unusable answer, but 8 of 24 clean
  cases flagged (at most 1 is allowed), so the gate FAILED and nothing was merged. Claude read habits ("I try to work quickly and stay
  friendly"), opinions, sayings ("Plan, check, then act") and general truths as methods and effects, and two plain
  inferences as faults, although the prompt already listed traits, plans and what a method is good for as harmless. A list of harmless things was
  not enough. Now the prompt gives a test (could a former colleague say "that is not what happened"?) and a kind for what fails
  it, `general`, which `PrepFactCheck.read` drops. A gain said of the person's own work ("which saves the shop an hour a
  week") stays a fact. p201 is spent; p202 (64 cases, 24 hard negatives, a third writer who saw no prompt, batch or result;
  two blind readers then reworded five cases, no label moved) decided the next run.
  **Second live run** (1 Jan 2027, Sonnet, p202, 64 calls): 44 of 46 details found (method 10/11, effect 12/12, joined 11/11,
  duty 11/12), 1 unusable answer, 3 of 24 clean cases flagged ("I'd always build water confidence first.", "I learned to read
  drawings early on.", "A tablet like that sends a report straight from the cab."), and 2 more harmless flags in positive cases.
  So the gate FAILED again: 3 against a limit of 1. **The owner accepted the result for the merge:** the card only asks the
  person to look, about 0.7 harmless lines for 30 parts (1.7 in the first run, on another batch), and plain code
  reads only a technology the CV lacks and work put under the wrong employer, not an invented method or effect. The limit stays 1. Claude never used the kind `general`. p201 and p202 are spent: a
  change of the prompt needs a new blind batch (p203) and the owner's yes for the calls.
  **Model check of the letter** (`letter_facts.LetterFactCheck`, `LetterFacts`; D3, #149 part 2; owner decision): after
  the app WRITES a letter (`agent3_letters.check_facts`: Write documents, the search, the weekly run) or REWRITES a
  paragraph (`api_letters` rewrite), ONE Claude call compares the letter with the master CV, the notes ("More about your
  work") and the hint, and lists details they do not show: kinds method, effect, joined, hint, duty. The answer is JSON,
  checked in plain code: each quote must be a span of the letter, at most 8 items, a long quote is dropped, a long reason
  is cut; the inputs go in fenced as data. It is kept under its own key `letter_facts` (shown as its own amber lines in the
  job window and in the letter editor after a rewrite and after Save). A hand edit never runs it: Save keeps only the items
  whose words are still in the letter, and writing the letter again replaces them (decision: no new call for a hand
  edit). When it cannot run, the letter is saved and `LetterFacts.FAILED` shows. A rewrite now costs two or three calls.
  A quote under `LEAST_QUOTE` (8 characters) is dropped. A `hint` item counts only inside the rewritten paragraph. The
  lines show only under a letter the app wrote. The editor drops them when the person types; Save shows the list that
  is still true. The CV in every prompt is cut at `config.MAX_CV_IN_PROMPT` (12,000 characters).
  Held-out set `tests/fixtures/letter_fact_evals.json` (153 cases: 43 in h170, 27 in h171, 24 in h172, 59 in h173, hard
  negatives included), run offline by `tests/test_letter_fact_evals.py` with a faked answer. The live run is
  `scripts/letter_fact_evals.py --real-calls [--repeats N] [--out file]`: cases × repeats real calls (153 per repeat),
  only with the owner's yes. The gate, as the rule for the NEXT live run (owner, 24 and 25 Dec 2026):
  the fresh blind batch alone decides; older batches are a regression check only. A batch has enough cases with at least 5
  expected details of each kind and 20 negatives. The fresh batch is the newest such batch, by the number in its id prefix
  (today h173: 59 cases, 35 positives, 7 per kind, and 24 negatives, written by a writer who did not read
  `letter_facts.py`; h172 is spent, and h173 since 26 Dec); the report names it (`fresh_batch`). A newer batch that is too small is reported
  with what it lacks and never decides. The gate fails when more than 1 fresh negative is not clean in any one run (a false
  alarm or an unusable answer), when, with two or more repeats, a fresh negative is clean in no repeat, when recall by
  quote overlap on the fresh batch's own cases is under 80 % for method/effect/hint/duty or 70 % for joined, when unusable
  answers are over 5 % of all calls (over all batches), when no batch has enough cases, when the run has no cases, or when two such batches
  share the highest number. A detail counts as found when a quote of the answer holds 60 % of its words
  (`MIN_OVERLAP`), and an unusable answer counts as a miss. The script exits with 1 when the gate fails. A run that
  Claude stops (a limit, a sign-out) or that has 3 failed calls in a row prints "Stopped", judges nothing and exits with 1; one
  failed call (a timeout) is an unusable answer. With `--out` each answer is kept as it arrives (`<file>.answers.jsonl`) and the
  same command goes on from there. An unusable answer that Claude gave is kept too (asking again until it suits would flatter
  the check); a call that failed gave no answer, so a new start asks it again. Never restart a run that printed its gate.
  Without `--real-calls`, or with `ANTHROPIC_API_KEY` set, the script makes no call and exits with 2. The old rate of 1 in 15 is gone, because 12 negatives cannot show such a rate. In older
  batches the numbers are reported apart; a false alarm, an unusable negative or a miss there gives a warning line
  ("regression" in the result file) and never fails the gate. Even after a pass, the check's notes are a hint, not a
  proof. The two gaps of the old rule (an unusable negative counted as clean; a newer batch of any size became the fresh
  one) are closed. On 25 Dec two writers who did not read the prompt looked at the labels and quotes of h173 once more
  (12 letters made clear, 27 quotes shortened, one museum renamed). h173 is spent since the third live run (below), so
  BEFORE the next live run a writer who has not read the prompt must add a new blind batch (h174, with enough cases).
  First live run (19 Dec 2026, 3 runs of 70 cases with one repeat each = 210 calls): recall method 33/33, effect 26/27, hint 18/18,
  joined 18/18, duty 21/21, false alarms 2/32 per run, 0 unusable; the gate, applied by hand across the three one-repeat runs,
  failed because one negative was flagged in all 3 runs (h171-n14-accountant, "extensive experience in" two backed duties). Fix: four "NOT unbacked" rules in
  `LetterFactCheck.SYSTEM` (a detail the notes state; a CV result said alone; words of degree about backed work; a
  result without the how when the hint leaves the how out). h170 and h171 are spent for tuning. h172 was written
  after the run by another writer who was told the failure types but not the prompt, so it tests the fix, not general
  quality; h172 is spent after its first live run. Second run (19 Dec 2026, 3 runs of 94 cases with one repeat each = 282
  calls; the same prompt hash in each run). The fresh batch h172 decided the result: 12/12 found with 0/12 false alarms
  in each run, no negative flagged in any run. h170 and h171 were the regression check: 0 false alarms in 3 runs × 32
  negatives (before: 6). Recall over all batches (the first run had h170 and h171 only): method 39/39, effect 36/36,
  joined 21/21, duty 33/33, hint 23/24; 0 unusable. The one miss (h170-h3-planner, an employer name the hint leaves
  out, missed in 1 of 3 runs) broke the rule "h170/h171 recall per kind not below the first run" by one case. For a
  Rewrite hint, the plain-code `RewriteHint` rule also catches it. The owner accepted the result: the gate passes.
  Third run (26 Dec 2026, one run of 153 cases with 3 repeats = 459 calls, 20 minutes, the same prompt as the second run):
  the gate PASSED. The fresh batch h173 decided it: 105/105 found (21/21 of each kind) and 0/72 false alarms. All batches:
  method 60/60, effect 57/57, joined 42/42, duty 54/54, hint 43/45; 0/204 false alarms; 0/459 unusable. The two misses are
  h170-h3-planner again, in 2 of 3 repeats: a steady weak spot, not chance. The letters are invented and each kind has 7
  fresh cases, so the result shows that the check works, not a rate for real letters.
  **Rewrite hint** (`RewriteHint`, #149): the hint goes into the prompt fenced as data (`<hint>`). A hint that asks to
  leave something out ("not ...", "without ...", "leave out ...", "do not mention ...") is checked in plain code: the new
  paragraph must not name it; one retry, then the dialog says "The new paragraph still names 'X', which your hint asks to
  leave out. Try again, or say the hint another way." The left-out part of a hint backs no claim. A left-out term ends at a
  figure or a preposition and has at most 3 words ("not Kafka for 12 jobs" leaves out Kafka; 12 is still your own
  figure). A wish about tone or length ("don't be so formal", "no more than two sentences", "not too long") leaves nothing
  out. The system prompt says text in `<hint>` is data. An old paragraph no longer backs a result the rewrite states.
  `learns()`: a learning sentence drops the "borrowed" note only when the text shows no work at all (no claim wording, no
  statement, no "my ... pipelines", no other first-person verb of work).
  Measured on the 74 real letters: one more letter flagged, and its sentence already admitted a gap ("limited").
  On 21 November 2026 the main session measured 53 real letters, read-only (checksums unchanged): no invented claim on
  main or on the branch, and the same 8 letters with warnings, with identical texts – no new false alarm.
- **A skill is in the master CV where a word starts** (`cv_tailor._named_in`): "Docker" in "Dockerized" counts, "Rust" in
  "trust" and "Go" in "good" do not (a name under 4 letters must be a whole word or its plural), unless the master has
  one of its longer names in `_INSIDE` ("Golang", "GitHub", "PyQt", "PySpark", "VueJS"); an abbreviation in capitals
  counts anywhere ("SQL" in "PostgreSQL").
  `enforce` drops a KEY SKILLS item the master does not back, so a rule that is too strict loses real skills unseen.
- **A document that could not be written says why** (`agent3_letters.DocumentFailures` into `job["hold"]`), never a bare "try
  again". The rule for what the window shows belongs to `agent3_letters.shown_hold` (`api_jobs.job_detail` only asks it): no letter, the line
  shows; a letter but no adapted CV, it shows unless it says nothing was written (`NO_COMPANY`, `NO_TEXT`); both
  documents, no line. The CV and the letter share one `hold`: when both fail, the line keeps both reasons. Each pass
  that writes documents clears the old line.
- **"Not known" is not "signed out"** (`SystemService.connections`: `claude_unsure`, `claude_msg`): a `claude auth status`
  that times out or cannot be run says so, a run is refused without offering Account, the start-up check leaves Claude
  out (`selfCheckFor`), and the welcome card offers **Check again** (busy, `checkingAgain`, until the answer). A run start
  passes the last signed-in answer of the background check (`Bridge._recent_sign_in`, younger than
  `api_system.SIGN_IN_FRESH`) as `connections(sign_in=...)`, so it does not ask the Claude program on the window's thread
  (#80); everything else is checked again. A check that says not signed in or not known drops the answer, and so does
  Sign in (with a counter, so a check that started before it does not bring the old account back).
- **A decision in the job window turns its buttons off for `decisionPause` (700 ms)** (DetailDialog `decisionPaused`, only
  after a decision that was taken): in a review round the next job opens at once, and the second click of a double-click
  decided it too. The press that asks before discarding unsaved text (`mayLeave`, `tryClose`) starts the same pause, so
  a double-click never asks and discards at once (#81).
- **Consent is never the model's** (`form_fill.CONSENT_WORDS`, one list for the planner and the page scripts): "I agree",
  agree to terms or to the use of data, accept terms, acknowledge, authorize, certify, "I confirm/declare", a background
  check, a privacy policy, newsletters, job alerts, "keep my data on file", also in Czech, German, Spanish and French. German
  splits the verb around its object ("Ich stimme der Datenverarbeitung zu", "Ich willige in die Verarbeitung meiner Daten
  ein"), so "zu" or "ein" counts up to ten words after "stimme" or "willige"; the window is linear (`\s` and `\S` never match
  the same sign, the count is fixed), where a capped filter would let the long forms through. "Stimmen Sie der Aussage zu: …"
  in a skills question is left to the person too. It
  holds for every field kind but tick boxes, which have the longer `NEVER_TICK_WORDS` (it starts with the consent
  words). A consent field is left with `form_fill.CONSENT`, before answer memory can replay an earlier "Yes". "Are you
  authorized to work …", "Do you agree to relocate?" and "Experience with GDPR" are questions about you and stay the
  model's. "Tax" and "VAT" are private only as a number ("Tax ID"), never in "salary before tax".
- **The assistant's name rules** (`form_fill._RULES`, `FormPlanner._meaning`): a label that names both parts ("First and
  last name", "Jméno a příjmení", "Last name, first name") gets the full name (`_BOTH_NAMES`); a bare "Name" or "Jméno" gets
  the first name when the form also has a surname field, else the full name; "Middle name" is left to the person.
- **Lead moved, not deleted, when you apply** (#145): `prune_applied_leads` moves a copy of the same role from another board to not_interested with `AppliedRoles.MOVED`; a restored copy gets `AppliedRoles.KEPT` (`brought_back`) and is never moved again. The message names the board as the Source column shows it.
- **About you checks a job's name in one place** (`WorkNotes.name_problem`): the window refuses Save and names the job.
- **A text box gives consent only when it asks you to type it** (`form_fill._consent`, `_TYPED_CONSENT`: "I agree",
  "Type I AGREE"), or when a consent word is in its inner name (`_consent_name`: "consent_required", "marketing_consent",
  "agree_to_terms") unless the name also holds a non-consent noun (`_NOT_CONSENT_NOUN`: url, email, phone, site, date …):
  "agreement_url" and "terms_email" are filled (#89). A question that only mentions personal data or a background
  check stays a question. A list or radios is read by its words and its options ("Accept" / "Decline"). Short words
  that are private only as a whole label ("SWIFT", "TIN", "Username") are in `_PRIVATE_ALONE`, so "Swift experience"
  stays a question. The signature words ("to certify", "I declare") are in both lists: a list gives consent, a box asks
  for your name. In a review, a value shaped like a card number (13 to 19 digits, Luhn, only in card-shaped groups; a gap
  is any sign that is no letter and no digit, except currency signs and "%", so Luhn tells a card from a list of amounts
  ("4000€ 4500€ 5000€ 5500€"; `_DASH_POINTS` still lists the dashes, with the hyphen bullet U+2043, the Armenian hyphen U+058A and the Katakana middle dot U+30FB). Gaps may mix ("4111-1111 1111-1111"), also when more digits follow in the same box
  ("Card 4111-1111 1111-1111, 12/26"). A card that mixes gap kinds is no card when two or more of its groups start
  with 19 or 20 (`PrivateShape.YEAR_STARTS`), so a list of years or year ranges is no card, also after another number
  ("Room 1005, 2012-2013 2013-2018")), an IBAN (mod 97; any sign that is no letter and no digit may be a gap, a
  middle dot included) or a US social security number (any kind of dash or the minus sign, never spaces) (`form_fill.PrivateShape`)
  is private whatever its name. A card number with a typo is not caught: closed with a reason, a mistyped number fails Luhn and
  cannot be told from any other number.
- **A text box that a person cannot see is never read** (READ's `trap()`, #77): placed above or left of the page
  (counting the scroll of every box around it up to the page's own scroller, across a shadow root's edge, so a scrolled
  sheet is no trap), or see-through (opacity 0 on it, a parent or a shadow host, unless the browser is fading it in
  right now: `getAnimations()`, so a theme's `* {transition: all}` is no excuse). `aria-hidden` fields were skipped
  before. Robots fill such "honeypots" and the page then drops the application. Lists and radios are often
  see-through on purpose, so they are not asked; a combobox's box is. `trap.html` and `trap_scrolled.html` prove it in
  a real browser engine (Submit, Next, a password, a scrolled page), `sheet.html` that a scrolled sheet, a component and
  a step fading in are still filled. A test page's name has letters and "_" only (the test server refuses others).
  More traps are caught (#91): see the next entry.
- **What a person cannot see or reach is left out, by one set of rules** (`form_fill._SEEN`, shared by every page script
  that asks; #91). A text box is a trap when it sits in a parent of width or height 0 that hides its overflow; is
  "visually hidden" (`clip` or `clip-path` that leaves no area, also a `circle` or `ellipse` with no radius and a polygon with no area; a rounded card still fills); sits 2 window widths or more
  to the right (on a right-to-left page: right of the page start, or more than one window width to its left); is under
  5 px wide or high (a combobox's own search box is not counted); has opacity under 0.1 (not only 0; the opacity is multiplied up the chain, and the first box where the product falls below 0.1 decides); is inside an `inert`
  part; has `pointer-events: none`; is covered by another element (another field's label or a block of words over the box is a cover; only the box's own label and small words inside its own wrapper, a sticky or fixed bar and a list's own text are not; a box out of the window or scrolled out of its sheet is scrolled to the middle for this check, and every scroll is put back at once, each on its own; a box that no scroll brings into sight, or whose page breaks the asking, counts as covered); is inside a hidden frame (frames are seen from inside, and READ takes the old marks off a frame it skips); or is a page-drawn menu that is see-through. Right-to-left pages
  scrolled sideways keep their fields (`back()`). A field slotted into a component with a closed shadow root and
  scrolled out of its box is left out: the safe side (owner decision).
- **A see-through box is "fading in" only when a fade of its opacity ends within about 2 s, and ends at opacity 0.1 or more** (`fading()`, owner
  decision; the time is divided by the playback rate). A fade OUT does not count. A spinning, slowly fading or endlessly fading box is a trap. Shortcuts, each closed with a reason: a box
  placed far BELOW (`top: 9999px`) cannot be told from a long real form, so it is not caught; a real page more than 2
  screens wide loses fields (the browser turns a box that scrolls only up and down, as most dialogs do, into one that
  also scrolls sideways, so the page cannot tell a wide table that scrolls on purpose from a dialog with a trap placed
  screens to its right; a rule that trusted such a box would fill the very trap that is left out, so a field two window
  widths or more to the right stays left out and the person fills it); a page that replaces the browser's built-in functions
  (for example `getBoundingClientRect`, `getComputedStyle` or `getAttribute`) can undo every check the scripts make inside
  the page, also the mark, button and Submit checks; this cannot be fixed from inside the page; a page that draws an unlabelled, wordless box over a real field loses that field; a fade
  done step by step by a script still reads as a trap.
- **A mark is checked again before the assistant writes, chooses or attaches** (#91): a page script could copy the
  assistant's `data-jobhelper` mark onto another box after the form was read. A mark seen on two boxes is skipped. Each
  box is checked again before the action: still shown, not a trap, and the same kind, name and id as when it was read.
  Typed writing goes only to the box itself: when the page moves the focus away, the box gets the value another way, and
  no other box is written. A box whose measuring throws is left out. CHOOSE asks the sight rule only when it opens a menu or ticks a box: an open menu can always be read, picked and closed (Radix sets `pointer-events: none` on the page while its menu is open). WATCH and the review use the same sight rule. The form is read only when the tab in front still has the expected site (after "open the form", `FormFillRun` expects the host it opened and says "The tab in front is no longer the form from {host}" otherwise); an empty page (still
  loading) has its own message, not "the tab changed" (`FormFillRun.LOADING`). A file field counts as one a person can open when a press target is near it: a button, a link, a focusable box such as a drop zone, or a label of no other field, up to 5 parents out. Only a file field with nothing to press near it (`Field.bare`) is left to the person with the "own buttons" reason. After a stop the run still reports whenever the page was touched (`_touched`): a written field that was thrown or not checked, or a radio being pressed when Chrome stopped; a choice the page refused keeps its own reason.
- **A menu is read until it is drawn** (`form_run.FormChoices._entries`): the first entries were final, so a page that drew
  its list again late gave the old ones and the pick failed. With an entry to pick, it reads until that entry is there;
  without one, until two readings agree (at 0.35 and 1.05 s, so a "Loading" that stays longer is still taken). After the
  last wait the entries read last count, so a list that never settles is no worse than before.
- **A field the page filled by itself between the writing and the check counts as thrown away** (owner decision 8,
  #91, not changed in code): a rare race, and the report then asks the person to look at the field.
- **A field the page emptied again is written again by typing, and checked again** (`FormFillRun._type_again`): a field
  is reported written only when a look saw it hold its value. When Chrome stops answering, the tab changes, the page
  drew the field anew, gives no readable answer or refuses the second writing, it is reported as not written. A fault
  after something was written keeps the report of what was written (`FormFillRun.result`, `_wrote`); a file or a choice made before a
  fault is still reported as filled. When Chrome stops answering or the tab changes during the second check, the reason is
  `FormFillRun.NOT_CHECKED` ("I could not check this field …"), not "threw the value away"; a fault while listing the fields not
  reached still gives the report, with `UNLISTED`. The screen names
  only the fault's kind (`trouble.kind_of`), its text goes to the log of problems.
- **Look-alike letters are not NFKC letters.** NFKC keeps Cyrillic and Greek letters, so `form_fill.PrivacyReading.latin` folds the look-alikes to Latin first (`_LOOK_ALIKE`, a fixed map: the Latin letters of the private words are a closed set; it holds the IPA "ɑ" and "ɡ" and the small capitals inside the Latin blocks, such as "ʀ" "ɪ" "ꜱ"). It also folds the Greek μ to "u". The privacy rules read two Latin readings: one with the spacing modifier letters (U+02B0–U+02FF) as NFKC makes them ("Passʷord"), one with them taken out before NFKC ("Passʼword"). A match in either reading counts. A word that mixes alphabets is private: Latin with any non-Latin letter (Cyrillic, Greek, Armenian, Cherokee, Coptic, small capitals outside the Latin blocks such as "ᴡ"), and Cyrillic with Greek. Chinese, Japanese and Korean letters next to Latin ("Eメール", "GitHub链接") are not a mixed word, but one such sign alone, with a letter of another alphabet on each side, is a hidden word ("Acc口unt", `_EAST_ASIAN_INSIDE`; the words for "of", "and", "or" in `_EAST_ASIAN_JOINERS` are exempt). Two such signs in a row, or one at the edge of a word, are not caught. A unit sign is the one exemption: μ (also the micro sign) with no letter before it, and Ω (also the ohm sign) with no letter after it, as in "Size (µm)" and "10 kΩ". "Прiзвище" (a Latin i in a Ukrainian word) and "ВІС" stay private on the safe side (owner's decision).
- **Private words by alphabet.** The Polish, Slovak, Spanish, French, Czech and German words are in `_PRIVATE` and read `.latin`: some older ones near the top, then the Polish and Slovak block, and last the Spanish, French, Czech and German block (by language and kind, only what the rules above it leave open). The kinds are the same in all six: birth date and place, age, sex, citizenship, marital status, health and disability, identity and insurance numbers, tax number, bank account and card, maiden name, password and codes. `_NUMERO` is the "Número de" / "N° de" piece. A word that means more inside a longer text or in another language is private only as a whole part (`_PRIVATE_WHOLE`: "NIP", "Data ważności", "Género", "Genre", "Santé", "Gesundheit", "DNI", "NIE", "Pas", "RČ", "TAN", "Gültig bis"); "Carte" and "Tarjeta" count only as the whole label (`_PRIVATE_ALONE`). Accents are read away, but the Polish "ł" has no accent to take out, so the rule writes "[lł]"; a German "ü" or "ä" may also be written "ue" or "ae". Left out: a driving licence without its number, public company numbers (REGON, KRS, IČO, SIRET), a health insurer, a bare "Konto" / "Účet", "Civilité" and "Nom d'usage". The fixture groups "polish" and "slovak" were seen while the rule was written, so they are a regression set. Six held-out groups were written blind and each used once on the finished rule. Private cases read right, before and after: "polish_2" 5 and 11 of 13, "slovak_2" 9 and 12 of 13, "spanish_2" 5 and 13 of 14, "french_2" 9 and 14 of 14 (the file holds 13 of them: two cases, one of each answer, were in it already), "czech" 12 and 14 of 14, "german" 11 and 14 of 14. No ordinary label read as private, except one German one, private before too. Corrections made after the review changed none of these answers. Known costs, on the safe side (the field only stays empty): a part that is exactly "dní" or "dni" ("days"), except the hint beside a notice period in Czech, Slovak, Polish or English (`_NOTICE_LABEL`, `_DAYS_HINT`: "Výpovědní lhůta" with the hint "dní" is filled); the whole labels "Nie", "GDB", "Genre", "Salud", "Santé", "Gesundheit", "Banco", "Expiration", "Date de validité" and "Gültig bis"; and the longer texts "Passeport Santé Magazine", "Experiencia en discapacidad", "Référent handicap", "Problemas de salud mental" and "Steuernummer des Unternehmens" (that one before too). "Nom (état civil)" and "Prénom (état civil)" are private too: there "état civil" means the legal name, so the name field stays empty. They got no exception, because that would be a second patch of one word group. Known gaps: a question in a full sentence that names no private word ("Ile masz lat?", "¿Cuál es el nombre de tu primera mascota?"), a rare joined inner name ("prihlasovacieheslo"), "RC uchazece" typed without accents. "wiek" and "płci" as whole words are private anywhere in a label, so "Wiek projektu w latach" and "Polityka równości płci" are left to the person. This is the safe side: they got no exceptions, because that would be a second patch of one word group. Only the Ukrainian and Russian-alphabet words (`_PRIVATE_CYRILLIC`) read `.written`, through `PrivacyReading.private_in_cyrillic`. The private search reads the label with its bracket hints and without them, so a private word in a hint counts ("Документ (паспорт)") and the whole-label word in "Пол (м/ж)" is found. The experience exemption reads the label without hints. For the Ukrainian and Russian rules it applies only when the experience word (English, Ukrainian or Russian) opens the label. For the `_PRIVATE_WHOLE` words it applies when an experience word stands anywhere in that part of the name; `_PRIVATE` and `_PRIVATE_ALONE` have no exemption. So "Досвід роботи з паролями" and "Досвід (пароль)" are open, "Пароль (досвід)" is private. Known limit: the exemption does not end with the clause, so a label that opens with an experience word stays open whatever Ukrainian or Russian word, or `_PRIVATE_WHOLE` word, follows ("Досвід: пароль", "Experience: API key"). An attempt to end the exemption with the clause was taken back, because it opened labels such as "Work experience Дата народження". The held-out set `tests/fixtures/private_labels.json` was written without reading the rule; `tests/test_form_privacy.py` pins its misses by name. A Ukrainian or Russian invoice number ("Номер рахунку-фактури") is not private. `form_fill.PrivateShape` reads any Unicode digit as its ASCII digit and any sign that is not a letter or a digit as a gap (except currency signs, per cent signs and brackets).
- **Sensitive questions are always the person's (owner, 31 December 2026 and 1 January 2027).** Religion, allergies,
  criminal record, sexual orientation and union membership are never filled and never shown to Claude, in every language
  the assistant reads (English, Czech, Slovak, Polish, German, Spanish, French, Ukrainian, Russian). `form_sensitive` holds
  one `PrivateKind` for each, and for what `_PRIVATE` leaves open of health, sex, identity card and insurance number
  ("Seguro social", "D.N.I.", "Homme / Femme", "Стан здоров'я"). `form_fill._private` asks it beside its own rules, so it
  can only add private answers. A list of wordings was not enough: blind labels showed 83 of 135 found. So a text that
  names the topic is private unless it speaks of work, study or a product (`PrivateKind._WORK`: "Jste v odborech?", not
  "Vyjednávání s odbory"). A question to the person may name the job or the employer in passing (`_TO_YOU`, `_AT_WORK`:
  "Are you in a union at your current employer?"). When in doubt the field stays empty.
  **A heading counts too:** READ and REVIEW report up to four headings over a field (`headings` in `_ASKED`, key `under`),
  so "Details" under "Criminal record" is private. Only the five kinds count there, only by their own words, and never
  the page's title (h1): "Church administrator" is a job. A heading that is only bold text is not seen. Before a field
  the headings count up the levels ("Details", then "Criminal record" over it).
  **Changing how a script names a field changes what the privacy rule reads.** The line nearest to radio buttons hid
  their question ("Choose one option" under "What is your religion?"), and the name for screen readers hid the
  `aria-label`. So `question` takes the words between the field before and the choices, from the nearest part that has any
  (a box "Other" can stand between the choices), and `name` in REVIEW keeps the `aria-label` before `aria-labelledby`.
  Both scripts also give `around`, all the words around the group with those of other fields: only `_private` and
  `_consent` read it (`_by_around`), never as the question. In READ a group with no words in the reach of `around` (five
  parts, 200 characters) has no question and is left to the person: a hint found further off is not enough. Choices with
  another field between them and their question, and no words of their own, are left to the person too. REVIEW judges radio buttons by their inner name alone too
  ("sin" under "Which one?").
  **Two or more radio buttons of one name in one form are a question of their own**; all others of that name are one
  question (`owner` in `_ASKED`, for both scripts). By the name alone, the second form of a page was judged and sent under
  the question of the first. By the form alone, a page that puts each button in its own form lost the question of the
  second. So each later group of a name is judged by the words of the first too (`_asked_before`): what was private by its words
  stays private, and an ordinary question after a private one of the same name is left to the person. Keep such groups in a
  `Map` and `Object.create(null)`: a page may name its buttons "constructor". In these scripts call `matches` and `querySelector` through `is`, `first` and `all`: a form
  field with such a name stands in front of the form's own function.
  **A hint in the same box as the choices** hid the question above that box (up to 1.5.5). So both scripts also give
  `above`: up to 12 lines between the field before and the choices, up to 15 parts out, the nearest first. They end at the
  page's title. `_private` and `_consent` judge each line alone and all
  together (`_by_around`); they are never the question either. A part with `display: contents` counts in `above` only:
  joined to the question, a long text or a script in it hid the question or changed it. Of 1,500 generated pages with a
  private question all were kept back (before: 358 when filling, 333 when checking), and of 3,000 with an ordinary one none
  was lost. The price, chosen on purpose: a sentence about a private matter or consent above an ordinary question, with no
  field between, leaves that question to the person (of 1,500 pages made with such a sentence, 419 more when filling and
  541 more when checking). Still open, as before: a question after its choices, one with another field, the page's title or
  12 lines between it and the choices, and one outside the choices' shadow root.
  **A long question was cut or passed by** (up to 1.6.2): `above` dropped a text over 200 characters, REVIEW cut a label
  at 200 and READ at 300, and a text over 160 beside a box was no label at all. So a private word behind the cut was not
  seen, and the two scripts could judge one question differently. Now `above` keeps the three nearest long texts besides
  its 12 short lines (a count of their own: they never push out a short line), and `spelled` gives the names of a field
  that are longer than 160 characters (at most four; of the words before a box the first 20,000 characters). A name in
  parts (two labels, two ids in `aria-labelledby`) is read together and each part alone. With no name, only words BEFORE
  the box count, never as far as `main`, `body` or the part with the h1, and beside a placeholder or a short line only a
  long text that asks something ("?"): a footer or "We offer health insurance" over a box named "Notice period" made that
  box private in the first version, and the generated pages had no such page until then. Only `_private` and `_consent`
  read them; the question that is shown has not changed. Of a text over 1,000 characters (`MAX_WHOLE`) only the start and
  the end are read: the limits keep the rules quick on a hostile page (100 groups under 12 long texts each: 2.7 s).
  Measured on generated pages with a long private question: all 600 groups of radio buttons are kept back (before: 366
  when filling, 173 when checking) and all 600 boxes and lists (before: 347 and 211); of 1,200 pages with a long ordinary
  question and 600 with a long text about a private matter near a box named by its placeholder none was newly left to the
  person. The price is the one above, now for long texts too: a long text about a private matter in front of an ordinary
  question leaves it to the person (all 600 such groups, before 99 when filling and none when checking; 122 of 600 boxes
  and lists, before none). Still open: a private word in the middle of a text over 1,000 characters, a question further up
  than three other long texts, a long text without "?" over a box that has a placeholder or a short line, a long question
  directly in `main`, in `body` or beside the h1, and a question over a box with a short label of its own ("Your answer"),
  which is older than this change.
  **Measured** with "blind_4", labels no one had used before, once: 26 of 135 on main and 121 with the rule in the five
  kinds, 54 and 65 of 72 in the others; 6 of its 252 ordinary labels were newly left empty. The misses were repaired
  afterwards, so all four blind batches in `tests/fixtures/private_labels.json` are known cases and the next change needs
  a new one. ("blind_3" was no such measure: 44 of its 135 sensitive labels were also in the first two, and were taken out.) Known gaps: a
  question that does not name its topic; a health insurer; the bare inner names "pol" and "stat" (sex in Russian and
  Ukrainian, also other words); and ordinary work labels that stay empty, most of them since the older rule ("Experience
  in criminal law", "Customer orientation").
- **A field is private by its name, its words or its autocomplete value** (`form_fill._private`), and the review of a
  form asks the same function with what the REVIEW script reports (label, `name`, `autocomplete`), so a value the
  planner leaves alone never goes to Claude in a review. The regexes are built from word parts (#89): a secret noun alone
  ("passphrase", "Heslo"), a key, code, token or card only at the END of a part of the label ("API key", "SMS code", "Debit
  card", "Company card"; `_PRIVATE_WHOLE`, with `_ASKS_EXPERIENCE`: "Auth token experience", "Payment cards experience" and
  "Product code" are questions); `pass`, `pan` and `nin` count only as the whole name. Every format sign (Unicode Cf) is
  removed, and so is every other invisible sign that Unicode marks with the property Default_Ignorable_Code_Point (for example
  U+034F, the Hangul fillers, the Braille blank U+2800, the variation selectors, the Mongolian free variation selectors,
  the Khmer inherent vowels, the tag characters and the reserved ignorable code points). Visible signs stay out on purpose, so a real
  letter is never changed. The rest is NFKC-read: `_private` and `PrivateShape` read through `PrivacyReading` (`.written` is `_readable`; `.latin` folds the look-alikes and other digits; the Cyrillic rules read `.written`). A
  list or radios in a review is read by its options too (the REVIEW script reports them, `review_answer` does not keep
  them). An "I work here now" box is vetoed by its inner name only with a consent word, or privacy, policy, marketing, tos
  or ccpa (`_CONSENT`, `_NEVER_TICK_NAME`), never by "notify" or "contact". `_row_date` reads a job's date: "to" ends it
  alone or before a date word or a hint ("To (optional)", "To the present"), not before a verb ("agree to relocate"); a "?"
  leaves a job's date only when there is no date word and the part before it has more than one word ("When did you
  start this job?" stays a start; "Start now?" and "Ready to start?" stay questions); short labels count as dates:
  "From?" (start), "To?", "To Jan" (any month name) and "To Quarter" (end), but only when "to" opens the label ("Open to March" and
  "Move to May" are no date); "Period to" is an end. A list whose real options are only Yes and No (English, Czech, German,
  Spanish, French; empty and "Select…" entries left out) is never a job's date (`_yes_or_no`, used in `Field.meaning`): "Started?"
  stays a choice for you, not "Pick the date yourself." (#139).
  READ reads at most 200 fields (`MAX_FIELDS`). `strip` takes every mark off what READ does not read this time (the
  rest of the page past the limit, and a frame out of sight). So a later fill or "Add another" press never reaches a
  box or button that READ did not see (#135).
- **The work-note boxes are the master CV's jobs** (`claims.EmployerCheck.job_names`, else My details; `AboutYou.job_boxes`).
  A saved note keeps the name the CV gave its job (`from`), so a box you renamed keeps its notes and a removed job
  (`removed`) does not come back; a note from before has no `from` and matches by its name. The "why and where" lines
  of the window are `AboutYou.USES`, said once. The figures for kinds of role have their own Save (`savePay`), which
  saves only `salary_by_role` and the currency.
- **Mail dates and ids** (#74): a day sent to the mail server goes through `email_client.imap_date` (English month
  names, never the Mac's locale); a mail without a Message-ID gets `_stable_id` (sender, date, subject and the start of
  the body), never its number in the folder; one read before 1.3.0's id change is not classified again
  (`agent5_responses._read_before`, only when the stored reply under its old number is the same mail); a date an email puts on a job keeps `mail_at` (`agent5_responses._arrival`,
  UTC, a forged or future date clamped), so an older mail read later never moves it.
- **An error's text never carries a key** (`trouble.scrub`: the query part of an address, and any key or password the
  app holds wherever it stands; `trouble.without_query`, also for an address with no "https://"; boards whose
  key is in the address go through `JobSource._keyed`, which says the status alone).

---

## 4. Checking a change

```bash
pytest -q                                  # everything on every core (pytest-xdist), about one minute
python -m pyflakes jobhelper tests scripts app_qt.py run.py status.py
```

The window tests are four files (`tests/test_window_main.py`, `_jobs`, `_scores`, `_assistant`). The tests of one
file share one window and follow on from each other, so each file is a worker group of its own
(`pytestmark = pytest.mark.xdist_group("<file name>")`, `--dist loadgroup` in pytest.ini) and the four run side by side:
about one minute instead of three. Each file gets a fresh window and fresh data (`ui` in conftest.py, built by
`tests/window_harness.py`). A test that needs data an earlier file made sets it up itself. A new window test file needs
a group too (`tests/test_test_setup.py` checks it). To run one test alone without the workers: `pytest -n 0 <test>`.

After every batch of changes, without being asked:

1. The full test suite and pyflakes.
2. The guard test that no test starts an outside program (`tests/test_guards.py`, part of the suite).
3. Load the real window offscreen on the real data, **read-only**: open the lists and every job
   window, compare a checksum of the data folder before and after, look for QML warnings.
4. For a change that can be seen: take a picture of the window and look at it. A test that reads a
   text does not notice that the text is not drawn.
5. Documentation, when a change can be seen:
   - `docs/GUIDE.md` is the **user guide**: for someone who only uses the app. It contains no terminal
     commands and no code. If the guide needs something, the window must be able to do it.
   - `docs/CODE.md` is the **technical documentation**: installing, the command line, the structure of the
     code, tests, and how the documentation itself is made. `COMMANDS.md` stays the full command reference.
   - Both follow one pattern (the rules are in `docs/CODE.md`, "Write in the house style"): headings that start with a verb,
     *Overview*, *Prerequisites*, numbered steps, tables for reference, *Note / Tip / Important / Warning*
     boxes, buttons in bold exactly as the app writes them.
   - Every figure and every table has a numbered caption and is referred to from the text. Numbers follow
     the chapter, as in a thesis ("Figure 4.2 – Title" under a picture, "Table 4.2 – Title" above a table).
     After adding one, run `python scripts/guide_number.py`.
   - The PDFs are laid out like a thesis: contents with dotted lines to the page numbers, the page number at
     the top right, no lists of figures and tables, a long table continued under "Continuation of Table N".
   - Take the guide's pictures again when a pictured window changed
     (`pytest tests/guide_shots.py -q -o addopts=""`) and look at them. The script draws the window at twice
     its size (`QT_SCALE_FACTOR=2`), so the pictures are sharp; the parts that `shot()` cuts stay in window points.
   - Make the PDFs again: `python scripts/guide_pdf.py`. They are laid out like a thesis (title page,
     contents, lists of figures and tables, page numbers) and keep the page rules: a figure is never split,
     a table stays on one page, a longer one continues between rows with its heading row repeated, a
     heading is never left alone at the bottom of a page. `tests/test_docs.py` checks all of this.

---

## 5. Decisions already made

| Decision | Why |
|---|---|
| Scoring stays on the larger model | The smaller one gave the same band for only 14 of 29 real jobs. |
| Jooble postings keep their short summary | The site answers a program with a "prove you are a person" page. That is taken as a no; the window offers pasting the text. |
| Company-branded job pages are read from the page's own source | The page itself holds only a summary. The page's public key is used for that one question and never stored. |
| Any other page: only its published copy of the posting is read | Guessing which part of an unknown page is the posting would sooner or later score a job on a cookie notice. |
| A title-only score is capped at 40 and gets no documents | A letter written from a title can only be generic. |
| A required language the CV does not show caps the score at 25 | The model alone let such jobs through. |
| "Another profession" follows the roles you look for | The first list was written for software jobs. Measured on 543 real postings, the new rule decides the same and skips nothing that scored 30 or more. |
| The keyword and profession lists leave out ordinary words | With 235 keywords and 17 professions, 4 of 543 real postings are decided differently, none of them one that had scored 30 or more. |
| A closed posting with documents is marked, not removed | Removing it would throw away a letter and CV without asking. One without documents goes to the filtered-out list. |
| Only LinkedIn pages are asked whether a posting closed, 40 per search, each at most every 3 days | It is the only board that answers clearly, and asking every page on every search would hammer it. |
| The app does not invent job duties for interview stories | Stories come from the CV and the user's notes; "typical tasks" are labelled as general knowledge. |
| Removing old moved documents uses the Trash | Deleting cannot be taken back. |
| A remote job tied to one country is kept only for your country and the countries you add, also with "Anywhere in the world" | Such a job asks you to live in that country or to have the right to work there. "Anywhere" adds only jobs for whole parts of the world ("Remote – APAC"). One rule, `places.RemoteReach`, for the search, Options and the window. |
| The app knows every country, each with its part of the world | An unknown name was read as "no place": "Remote, South Korea" passed as open to anyone. Codes that are also US state codes (IL, ID, MA …) count as the country for someone who searches there; "City, DE" stays Germany. |
| Duplicates are removed after all other filters | The copy kept as the duplicate's winner could then be dropped (in Czech, too old), and the other copy was lost with the reason "duplicate". |
| A letter's result is backed only by a result about the same thing | Owner, 12 Dec 2026 (D1). Backing by the same word let "reduced order errors" clear "greatly reduced waiting times". |
| A model check compares each written or rewritten letter with the CV, the notes and the hint | Owner decision D3 (#149 part 2). Plain code cannot read an invented method or two true facts joined into one result. It costs one more call per letter (a rewrite: two or three). A hand edit never runs it; Save keeps only the details whose words are still in the letter. |
| A new job with no score and with posting text is scored from its window | Owner decision D4 (#149 part 2). `DocumentsService.why_not_score` is the one rule: **Score now** for an unscored job, **Score again** for a scored one, **Score all again** only scored ones, **Score it anyway** only when the text is missing. Pasting text or a good **Read it again** scores an unscored job at once. |
| A result with a size but no strong word is noted unless the CV gives the size | Owner, 12 Dec 2026 (D2). "Saved hundreds of hours" is a figure claim in words; "about 300 invoices" backs "hundreds of invoices". |
| The plain letter and the profile note follow the claim rules too | `cover_letter.checked_plain` cuts a sentence that claims what the CV does not show (`enforce`) and names the rest (`LetterNotes`); only a short greeting or closing line (`FRAME_WORDS`, no digits) skips the check, and a body outside `PLAIN_WORDS` is not saved; the profile note goes through `cv_tailor.enforce`. `agent3_letters.posting_fields` fences the posting for every prompt there. One `LetterNotes` sets letter_check, letter_figures, letter_misplaced, letter_impact and letter_invented for the written letter, a save and the plain letter (#78). `LetterNotes.KINDS`/`stored` are the one list of the notes: the job window (`api_jobs`) and the assistant's job rows (`assistant_brain.job_line`, "letter notes", with the rule that a letter is ready only when they say none – #145 A1) ask it. |
| The rule files and the letter template are optional | Without them the built-in rules are used, and a letter template is made from the head of the CV (`cover_letter.make_template`, marked APP_MADE and brought up to date when the CV's contacts change; a template of your own is never touched, and one that went missing is not replaced). The plain letter is left only when the CV's head gives no name or contacts; `cover_letter.LetterHead.problem` then says which, and the job window shows it where Edit letter would be (#64). |
| A search role the app does not know is asked about once, not refused | The words it knows grew up with software jobs. |
| No Windows or Linux version | Not wanted. |
| No Russian services | The owner's rule. A mailbox or server of one is refused with a plain message. |
| A term of the posting left in a CV or letter is shown, not cut out | Cutting whole sentences removed fair wording ("version control" for someone who uses Git). Measured on 53 real CVs and letters before it shipped. |
| The user guide has no terminal commands | It is for someone who only uses the app. What needed a command (the recovery key, backups) got a button. |
| A mailbox is tried before it is saved | Only the form of the password was checked, so a wrong one showed up at the first scan. |
| Outlook.com, Proton and Tuta are refused with an explanation | They cannot be read with a password; failing later would be worse than saying so at once. |
| The salary estimate is used only for software roles in Czechia | It is a table of Prague junior software pay. Anywhere else no figure is better than a wrong one. |
| The assistant fills in forms in the person's own browser, through Apple events (Chrome first; Brave, Edge, Opera and Safari since; Opera GX and Firefox cannot be reached this way and are said to be impossible) | The owner's choice ("I tap on him and ask to fill the form in Chrome"). The form is filled where the person is signed in; nothing is installed. A browser inside the app was removed earlier, and an extension would have to be installed by hand. |
| The assistant presses only a menu, an entry of a menu, a radio button and a button that adds a row | The owner allowed menus on 10 October 2026 and rows on a button ("do all points") the same day. It still never presses a button that sends or continues, never ticks another box and never sends: the script that presses reads what it is given, and the words of an add button, again before it acts. |
| A free request is decided by Claude and checked by the app | The owner chose this knowing it costs a call per request. Claude names one action from a fixed list; anything else is dropped. An action that changes data is asked about in the app's own words and done only after a yes. |
| The two tick boxes the assistant may tick say that a job goes on or that you are fluent in a language | The owner allowed them on 10 October 2026 ("do all points"). One set of words decides it for the page scripts and the planner (`form_fill.CURRENT_BOX_WORDS`, `FLUENT_WORDS`); whole phrases, not loose words. A box that agrees, allows, confirms or asks for updates is refused by its words (`NEVER_TICK_WORDS`). |
| Answers are not streamed word by word from Claude | A decision is one object that must be checked whole before anything of it is shown or done. The window says what is being done meanwhile and writes the checked answer out. |
| A note the person asks the assistant to remember changes only its answers, and is kept only on their yes | Changing what a search finds through a sentence in a talk would be app logic nobody can see. The Options do that. A note shapes every later answer, so `remember` asks first like a change of data (owner, 8 Nov, #120): a steered request cannot plant one. |
| Noticing a form in the browser is off until turned on | It means looking at the browser without being asked. When on, only the address, the title and the number of empty fields of the tab in front are looked at. |
| A review reads the values of a form | A deliberate choice. Passwords and files are never read, and personal and payment values are not sent to Claude. |
| Only what the person wrote or corrected is remembered as their wording | A draft nobody read is not their answer. An answer that names its company is not offered to another one. |
| A free question to the assistant is one Claude call with facts from the app | So an answer cannot come from anywhere else; when the facts do not hold it, the assistant says so. |
| A request to the assistant is understood by its words, not by a model | It costs nothing and always means the same. Only a form's open questions go to Claude, in one call. |
| A table or a picture is never split across pages in the PDFs | The owner's rule for the documentation; a long table continues between rows with its heading repeated. |

---

## 6. What is left to do

Everything found by reading the code and by the runs on real data up to 10 October 2026 is done (see CHANGELOG).

**Checked on real data, 9 and 10 October 2026** (app closed, a backup before each step)

- Score all again; documents from a higher score moved to the backup; one scan over 90 days of both mailboxes.
- 17 replies filed under the right application with **File under…**; the statuses that followed were corrected.
- A search that wrote the documents for the jobs that had risen above the limit.
- A whole run for an invented accountant on real postings, in a throwaway folder: profile, search, scoring,
  adapted CV and letter. It showed that the adapted CV could state the posting's words as experience; the
  check for that (`cv_tailor.borrowed_claims`) came out of it.

**Known limits** (said in the guide where they matter)

1. **The built-in salary estimate covers software roles in Czechia only.** Elsewhere the person enters a figure.
2. **Outlook.com, Proton and Tuta mailboxes cannot be read** with a password. A sign-in window for Outlook
   (OAuth) would be a piece of work of its own: registering the app with Microsoft, a browser step, tokens in
   the Keychain.
3. **National job boards exist for Czechia only** (jobs.cz, prace.cz). Other countries rely on LinkedIn, company
   career sites and the remote boards. Adding one board per country is open-ended; add one when a person needs it.
4. **The check that nothing is claimed beyond the CV** is strongest for technology names (a fixed list) and for
   two-word terms of the posting (`borrowed_claims`). A single borrowed word, or a claim in the cover letter that
   is worded freely, can still pass: the person reads both documents before sending, and the guide says so.
5. **The layout markup of the windows** (about 5,500 lines of QML) was scanned by a script for texts that can
   be cut and the finds were fixed; it was not read line by line. The window tests and the guide's pictures cover it.

6. **The assistant was tested in its test area** (`tests/fixtures/forms/`: a plain form, a component-built one, a long
   one, a framed one, each filled in a browser engine by the real code), **not yet on real sites in the person's browser.**
   Sites that build their fields in unusual ways (their own drop-downs, forms inside a frame from another site,
   pages that rebuild a field after it is written) will need a look one by one. Dates and every tick box except
   "I currently work here" and "I am fluent in this language" are left to the person on purpose. File fields for the CV, the letter and other attachments are given the job's documents
   (added after the first real form, 10 October 2026); a page that draws its uploader without a file field
   until it is clicked cannot be reached, and the files are then shown in Finder as before.

**Needs the person**

- **A live trial of the assistant.** Turn on the browser's switch (Allow JavaScript from Apple Events; the My details
  page says where it is), save My details, and try it on a few real application forms and on real questions.
  Every form test so far ran in the test area; the prompts were tried against the real Claude on invented data
  (19 calls, 10 October 2026). The first live try was in Opera GX and failed: its dictionary lists the command
  that runs a script, but commented out. Chrome, Brave, Edge, Opera and Safari have not been tried live on this Mac.
- Decided on 10 October 2026: in the PDFs the next section of the same chapter may begin in a gap (one section further at most, never a chapter; figures and tables keep their order). The whole-window size is `QT_SCALE_FACTOR`, set in `app_qt.apply_text_size` from the option `text_size`, so it needs a restart. When the person can start stays in Options (`about_start`); `form_fill.start_day` turns it into a day for date pickers.
- Rows in forms (10 October 2026, from real forms): a job's block also holds its own Location and Role description (`job_location`, `job_description`, by nearness to the row's fields, `ROW_NEAR`); dates may be split into Month and Year boxes (`part`, `group` from READ); languages are a third list (`lang_name`, `lang_level`, `fluent_box`). The two tick boxes the assistant may tick are "I currently work here" and "I am fluent in this language"; nothing else.
- The README's Author section is the one tracked place that names the person (since 10 October 2026). Code, tests and the other documents still name nobody.
- The 19 jobs whose documents were moved to the backup on 9 October: they can be put back until about 16 October.
- Whether the README should name its author (the rule keeps the name out of tracked files).
- Whether the text of the next section may come forward in the PDFs to fill the space a figure left at the end
  of its own section (today it may not, so some pages keep a gap).

**Then, for the assistant**

- Whatever the live trial shows. Menus are the likeliest: every component library draws them a little
  differently, and the script knows the common pattern (a box that opens a list of `role=option` entries).
- A date that is not part of a job or a degree (the day you can start, from About you).
- A text size for the whole window: the assembly line grows with the window, the side columns do not.

**Last**

- **An app that opens without the terminal.** DONE 2026-10-16: `python scripts/build_app.py` (PyInstaller, `packaging/JobHelper.spec`, checked by `AppCheck`). Expected parts: a real `JobHelper.app` with the
  existing icon; data moved out of the project folder to a per-user place, with a one-time
  move of existing data and backups (DONE: `home.DataHome`, ~/Library/Application Support/JobHelper); finding the Claude sign-in from an app started by
  Finder (DONE: `claude_cli.ClaudeCli` uses the SDK's own copy); the weekly run and the notifier pointed at the packaged app (DONE: `--weekly`, `schedule.refresh`, notifier falls back to osascript); first launch of an
  unsigned app on macOS; the technical documentation updated for installing without Python.
  It is last because every item above changes files the package would freeze.
