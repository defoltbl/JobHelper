# What changed

The newest changes are first. The Help window in the app shows this file under "What changed".
Format: a `## ` heading, then one `- ` line per change; `**words**` are shown in bold. Changes not yet
in a version go under `## Unreleased`; a released version's heading is `## 1.1.0 – 18 October 2026`
(its tag is `v1.1.0` on GitHub). Version 1.0.0 is everything up to 17 October 2026, listed by date.

## Unreleased

- **Interview preparation:** **Copy all** now also copies what to check before the interview and the note under each answer. On the card **Check before the interview**, the heading of the list stands out from its items. A very long word no longer runs over the edge. The note under an answer now has the same words as in the Word files.
- **Cover letters and interview preparation:** a reason on a line to check is now cut only when it is very long. Before, the app could cut it in the middle.

## 1.6.3 – 2 January 2027

- **Assistant, forms:** a long private question is now recognised too. Before, the assistant could miss it. Then it could answer it for you, or send your answer to Claude when you had the form checked. An ordinary question below a long text about a private matter can now be left to you.

## 1.6.2 – 2 January 2027

- **Every window:** the words of a posting, a reply or Claude are shown as plain text. Before, a hidden picture in a posting was loaded from the internet when you opened the job or its list, and that could tell the sender that you read it.

## 1.6.1 – 1 January 2027

- **Form assistant:** a page with two forms can use one internal name for the radio buttons of both. The assistant read them as one question, the one of the first form. So a private choice in the second form could go to Claude when you asked to check the form. Each form is now read on its own. When the first question is private, the second is left to you too.
- **Form assistant:** a form was not read at all when its radio buttons had certain internal names, such as "constructor". It is read now.
- **Interview preparation:** the sheet and its **Edit** window show every text as plain text. Before, a tool or a question with formatting in its name could load a picture from the internet.
- **Interview preparation:** after you save in **Edit**, the window says how many things the sheet marks in amber. Before, it called all of them "not in your CV", also work that stood only under the wrong employer.
- **Interview preparation:** a long name of a question, a project, a tool or a skill is no longer cut in the middle of a word.

## 1.6.0 – 1 January 2027

- **Interview preparation:** Claude now compares the finished preparation with your CV and your notes, as it does for letters. It lists results, methods and work that they do not show, such as "saved my colleagues time every day", at most 12 for one sheet. You see the list first when you open the sheet. This uses one more Claude call for each preparation, and it can miss a detail or name a harmless sentence.
- **Interview preparation:** notes about the opening pitch, the stories and the projects now show in the window too. Before, they stood only in the Word files.
- **Interview preparation:** **Edit** now also lets you change the result of a project, and what each tool did in it and why.
- **Interview preparation:** in **Edit**, text that you typed into a part you had just cleared and saved was not kept, and the window still said "Saved." It is kept now.
- **Form assistant:** a private question above radio buttons is left to you, also when a hint stands in the same box as the choices ("Choose one option"). Before, only the hint was read. The assistant could answer such a question, and your choice could go to Claude when you asked to check the form. A sentence above the question that speaks of a private matter or of consent ("By applying you agree to …") can now also leave an ordinary question to you.
- **Usage:** the calls that compare a letter or a preparation with your CV now have one name, "Comparing texts with your CV".
- **Letters:** a tool that a colleague used ("The developers there ran PostgreSQL, while I wrote the tests") is no longer noted as your work at that employer.

## 1.5.5 – 1 January 2027

- **Form assistant:** questions about religion, allergies, criminal record, sexual orientation and trade union membership are now left to you in every language the assistant reads. New are Czech, Slovak, Polish, German, Spanish, French, Ukrainian and Russian. The assistant leaves such a field empty, and Claude does not see what you type there. An unusual wording can still be missed.
- **Form assistant:** a field with a plain name, such as "Details", is left to you when it stands under a heading such as "Criminal record" or "Religion". Radio buttons with no frame around them are now known by the words next to them. A hint in the same box as the choices can still hide the question.
- **Form assistant:** it also leaves more questions about health, sex, identity card and insurance number to you. Most are in Ukrainian and Russian forms ("Стан здоров'я", "Посвідчення особи"). Choices such as "Homme / Femme" are left to you too.

## 1.5.4 – 1 January 2027

- **Replies:** more emails about one offer now stay together. A contract or a welcome email that names no role goes to the application with the offer. The app also moves such emails that it filed under another application of the same company before. From this version on, it never moves a reply that you filed yourself.
- **Replies:** a rejection that was filed under no application closed one more waiting application at that company with every scan. It now closes one, and the role in the email decides which.
- **Replies:** the app now keeps your choice "It belongs to none of my applications". Before, such a reply could change an application again.
- **Replies:** a company name with accents and the same name without them ("Dvořák" and "Dvorak") are now one company.
- **Replies:** an email no longer goes to a company only because a common word in its text is also the name of that company, or because two company names share one word.
- **Email scan:** when a scan reads an interview and its new date, the line at the end shows only the new date.

## 1.5.3 – 31 December 2026

- **Offers:** an offer now counts even if the same company rejected you before. Such an application stayed "Rejected". A later invitation to a meeting does not change the offer, but a later rejection does.

## 1.5.2 – 31 December 2026

- **Cover letters, form answers and interview preparation:** the app now also finds work at the wrong employer in the next sentence. That sentence must point back to the employer, for example "At Fabrikam I built an API. I used Docker there."
- **Form assistant:** in a menu that a page draws late, the assistant now waits for the entry it wants. Before, it could read old entries and leave the choice to you.
- **Security:** the package pypdf, which reads a CV in PDF, is updated to a version without a known hole. A specially made PDF could use too much memory.

## 1.5.1 – 26 December 2026

- **Form assistant:** more Czech, German, Spanish, French, Polish and Slovak fields are now private, for example age, marital status, passport and health. Before, the assistant could fill some of these fields or send them to Claude.

## 1.5.0 – 26 December 2026

- **Form assistant:** more French, Spanish, Polish and Slovak fields are now private, with and without accents. Examples are bank account, card and birth details. Before, the assistant could fill some of these fields or send them to Claude.
- **Form assistant:** a field name that hides a word with a Chinese, Japanese or Korean sign is now private.
- **Form assistant:** it no longer types "not stated" into a form when you did not give the fact.
- **Form assistant:** after it looks for covered boxes, the page is again where it was. A page that blocks the scroll to one box no longer stops the reading of the form. That box is left to you.
- **Claude's limit:** the app now knows more of Claude's limit messages and does not save them as answers. A short answer such as "No limit reached." no longer pauses the app.
- **Cover letters:** "I took over …" and "I took on …" now count as work that your CV must show. Before, you got no note.
- **Interview preparation:** new skills lines are now in the first person. They no longer mix "you", "I" and "the CV". A preparation that you saved stays as it is.
- **Error messages:** more messages and the log of the weekly run now hide keys. The start-up message no longer lists the paths of your files.
- **Small fixes:** "Check backups" now says when the key for your data is not in the Keychain. A failed start-up check names the kind of error only once. The assistant no longer adds a full stop after "…".
- **Command line:** email reading now stops after 1000 calls to Claude in one run, also in the weekly run. It keeps what was read, and the next scan reads the rest. The "retailor" command no longer says that it finished when this stop comes at the last letter.
- **For developers:** the push check now stops when it cannot read your master CV. It also reads version tags, looks for secrets in commit messages, and finds names made only of short words. Its output hides private details. It needs Git 2.50 or newer.

## 1.4.0 – 19 December 2026

- **Cover letters:** after the app writes a letter, or rewrites a paragraph, Claude compares the letter with your CV, your notes under **More about your work** and your rewrite hint. The job window then shows an amber line: "Check your cover letter before you send it. Claude found details your CV and your notes do not show …", and one line for each detail. A detail can be a method, an effect, two separate facts of your CV joined into one result, something your hint asked to leave out, or work at an employer where your CV does not name it. Before, such details were not found. The check does not list words like "strong" or "extensive experience" about work your CV shows. It does not list a detail that your notes under **More about your work** give. It does not list a result said without how it was done when your hint asks to leave the how out.
- **Cover letter window:** the letter editor shows the same lines after **Rewrite this paragraph** and after **Save**. The lines go away when you type, and **Save** shows the list that is still true. A hint counts only inside the rewritten paragraph. The lines show only under a letter the app wrote, not under your own letter. A rewrite now asks Claude two or three times (the editor says so).
- **Cover letters:** when Claude cannot compare, the letter is saved and a calm amber line says so. A hand edit never runs the check, and writing the letter again replaces the details. The check is one more Claude call for each letter.
- **Job window:** a job that the pre-filter skipped keeps new posting text but is not scored until you select **Score now**. The **Why this score** card says "Not scored yet. Press Score now above." **Score all again** takes every new job that has a score.
- **Job window:** a new job with no score and with the text of its posting now has **Score now** (one Claude call), like **Score again** for a scored job. **Score it anyway** shows only for a skipped job that cannot be scored now, because its text is missing. Pasting the posting's text, or a successful **Read it again**, now scores a job with no score at once. The score is refused during a search or a scan, and nothing is saved when Claude gives no score. **Score all again** still takes only jobs that have a score. Before, a new job with no score had to wait for the next search.
- **Cover letters:** a figure in your CV that has a measure (a percentage, a time span, a multiple) now backs only the same figure with the same measure. "5 %" no longer backs "a team of five". A bare "lower" in your CV ("a lower price tier") is no longer a lowering verb, and "3,000 customer orders" now counts as orders. More letters now get a figure or a result note. Before, they did not.
- **Interview preparation and form answers:** a saved note now uses the words that the window shows, not the words meant for Claude. Before, the note could show the words for Claude.
- **Account:** a second mailbox that did not sign in shows one red item, not two. Before, its row and its test line were both red.
- **Cover letters:** a result that the letter gives your work ("greatly reduced waiting times") now needs a result about the same thing in your CV or notes. Before, a result about something else ("reduced order errors") backed it. A result with a size but no strong word ("saved hundreds of hours", "dozens of", "thousands of", "millions of") is now noted too, unless your CV gives that size for that thing, or a number at least that big right before it ("about 300 invoices" backs "hundreds of invoices"). A result said with another verb of the same kind about the same thing counts: "cut food waste" backs "reduced food waste".
- **Cover letters:** a team size in words ("a team of five", "a five-person team", "five senior engineers") now gets the same figure check as a number. "One", "Q4" and "H2" are still no figures. The notes after **Save** now also name a figure that your CV and notes do not give. Before, only the job window did.
- **Cover letters:** when a sentence claims more than one tool that your CV does not show, the notes, the second try and the cut note now name every tool ("a sentence about Airflow and Snowflake"). Before, they named the first one only.
- **Cover letters:** no more note that work is at the wrong employer when a sentence only names a skill and an employer side by side ("Beyond API development, ... my time as an IT Intern at Fabrikam Labs"). Before, the note was a false alarm.
- **Cover letters:** your skills heading counts only as a whole heading word ("Skills", "Key skills", "Tools", "Technologies"), not "Toolbox talks" or "Biotechnology". A product named like a quality ("Clarity", "Insight") stays a tool, and "Empathy" is a quality.
- **Push check:** the check before a push now stops the push when it cannot read all that the push would publish. It says "Push check: could not read everything a push would publish – … Nothing was pushed." A Word file or PDF in a commit that it cannot open is named and stops the push. A master CV that it cannot read is named, and the other details are still checked. Before, such a file was skipped and the push could go ahead.
- **Search:** one posting that a board's API sends in a shape the app cannot read is left out, and the search log says "  ! <source>: N postings could not be read and were left out". The other postings of that board or company are kept. A career site with left-out postings is also named under "Read only in part: careers (<company>)". Before, one such posting lost the whole board or company. Lever dates are now the UTC day, and a We Work Remotely posting that is in two feeds is listed once.
- **Search:** jobs.cz, prace.cz and LinkedIn read the pages of their postings for at most 120 seconds for each source in one search. The postings left keep their list entry without their text, and the log says how many. Before, a board that answered slowly could hold up the whole search.
- **Search:** when LinkedIn limits how often the app may ask or stops answering, the search stops asking it and says "Read only in part: linkedin (rate limited)" or "(stopped answering)". The postings it gave are kept, and its earlier **Filtered out** rows stay. Postings from jobs.cz and prace.cz now always get a full web address.
- **Weekly run:** an error while the widget's summary is written no longer changes the result of the run. It goes into the weekly log, with keys and address queries hidden.
- **Mail:** an email scan reads at most the first 2 MB of each email. The text comes first, so a reply with a big attachment is still read. A reply goes to your application before a saved job (a lead) at the same company and role, then to the one furthest along and newest. Before, a saved job won when its company name had more words.
- **Email scan:** a mail that Claude does not call a reply is now filed as a rejection when its words are a clear rejection and it matches a job you track. Otherwise the app only remembers it in its own list. When Claude's answer about a mail cannot be read, the scan asks again at the next scans, at most 3 times in all. Then the app files the mail by its words and does not ask about it again. A mail with no job is filed only when it is a clear rejection. Other errors do not use up a try, and a paid key stops the scan. Before, such a mail could be skipped, or asked about at every scan for ever.
- **Email scan:** a second rejection for a job that is already rejected adds no second note. The repair of old HTML-only mails no longer overwrites a status you set by hand after that mail. Before, both could change the job.
- **Job window:** the hold line also shows while the adapted CV is missing, and when the CV and the letter both fail it says why for each. A new pass of writing documents clears an old line. Before, it showed only while the letter was missing, and the letter's reason could hide the CV's.
- **Cover letters:** when the claim check cuts so much that the letter is under 320 words, the cut note now ends "the letter is now short: N words (the usual range is 320-410)". Before, the note did not say it.
- **Skills:** "ML", "REST" and "Node" count as skills only as written ("500 ml", "the rest of the team" and "a node" no longer count). Before, they counted.
- **Cover letters:** a skill named only as part of another word ("Sapwick" for "SAP") no longer clears a claim. Before, it did.
- **Claude's limit:** when the limit is still there after 3 waits in one step of scoring, writing or the email scan, the run now stops with the limit message. Before, it could wait for ever.
- **Safety:** in four places your own text now goes to Claude as data, not as instructions: the practice feedback, the form review, the adapted CV and the profile note. The cover letter, the form answers and choices, the interview preparation, the CV reading and the company brief now do this too, also for your notes about your work, your details and your notes about a company. Mails in the company brief, the reply draft and the interview preparation, your details and your wishes for a rewrite are now sent as data too. Text from a posting cannot pass for your own notes. A reply that cannot be read no longer quotes your CV in the error. The saved limit notice is cleaned of keys and addresses. The Claude program starts with the paid key and token settings empty.
- **Building the app:** the build now stops when an unknown package is installed. The built app no longer carries Pillow or setuptools. Before, leftover packages could go into the app.
- **Usage card:** the timer that asks Claude every minute now runs only while the JobHelper window is in front. A window on another Space or behind other apps no longer asks. When the window comes to the front and the figures are more than 10 minutes old, it still asks. Before, a hidden window kept asking Claude.
- **New Jobs:** **Mark applied** keeps the list open, and the row leaves it. A copy of the same role from another board is no longer deleted: it moves to **Not interested**, and **Restore** brings it back (a restored copy is not moved again). The message says "Moved to Applications (waiting). Also removed the linkedin copy of the same role – it is under Not interested." and names each board as the Source column shows it. Before, the copy was deleted.
- **Command line:** the command-line search, sync and prune now say that leads you already applied to were moved to Not interested, and the help of prune says "Move leads you've already applied to into Not interested". Before, they said the leads were removed.
- **New Jobs:** the group chips (**all**, **not interested** …) also show when New Jobs is empty but jobs are under **Not interested**. Before, they were hidden and you could not reach those jobs.
- **Interview preparation:** the same question for the same listener (HR or specialist) shows once, and the skills lines are in the first person like the rest of the sheet. Before, a question could repeat and the skills were written about "the candidate".
- **Form assistant:** passwords in Spanish and French ("Contraseña", "Mot de passe"), card words and card brands ("Mastercard", "Visa / Amex", "Visa card"), and secret or security questions and answers ("Secret answer", "Memorable word") are private and left to you. "Visa" alone and "Security questionnaire experience" stay questions. Before, such a field could be filled or sent to Claude.
- **Form assistant:** a text box whose label gives consent in the first person ("Souhlasím", "Ich stimme zu", "Acepto", "J'accepte") is left to you, like "I agree". Before, the assistant could type into it.
- **Form assistant:** after "open the form", the assistant fills only the site it opened. When another tab is in front, it says "The tab in front is no longer the form from <site>, so I wrote nothing. Bring that tab to the front and ask me to fill it in." Before, it could write into the tab in front.
- **Mail:** a mail without a Message-ID that was read before version 1.3.0 is not classified again, when the stored reply under its old number is the same mail. A new mail that now has the old number is read. Before, such a mail could be read twice and count twice.
- **About you:** **Save** is refused in the window when the name of a job is empty or too long. The red line names the job: "“<job>” needs a name. Write one, or remove the job." or "A job's name takes up to N characters." Before, the window did not check it.
- **Job window:** **One PDF** pressed for a job while a PDF is made for another job says "One PDF is already being made for <company>. Wait until it opens, then try again." The button is grey only on the job whose PDF is being made. Before, it was grey on every job.
- **Follow-up and thank-you emails:** a company name that ends in a stop, such as "Tailspin Toys s.r.o.", is now written whole in the greeting, and a sentence that ends with the name still gets only one stop. The assistant also says such a name whole, with one stop, when it opens a job or offers to fill in its form. Before, the greeting cut the stop ("Dear Tailspin Toys s.r.o hiring team").
- **Filling in forms:** a box that another element covers is now left out also when it is below the edge of the window. Before, in a small browser window the assistant could fill such a box, which a person cannot see.
- **Window:** a figure that is not known yet, such as an unread usage window, a job count or an email's subject, now shows the short dash "–", as the widget does. Before, the window showed the longer em dash.
- **Claude's limit:** when Claude gives its limit notice as its whole answer ("You've hit your session limit"), the run now pauses as it does at the limit. Before, the notice could be used as the answer.
- **Runs:** one run now asks Claude at most 1000 times, then stops and keeps what it finished. A normal search or email scan asks far fewer times; the stop only keeps a run that goes wrong from using up your limit.
- **Assistant:** asked whether a letter is ready to send, the assistant now sees the notes the job window shows for the letter. When a note is open, it says the letter is written but not ready and names the note. Before, it could say "Yes" for such a letter.
- **Search:** the end of a search now names a career site that gave some postings but could not be read whole under "Read only in part", apart from the sites under "Not read this time".
- **Account:** the heading now says "Data protection is off" when your files are stored plain. Before, it said "Everything is connected" above a Data protection row that was not done.

## 1.3.0 – 27 November 2026

- **Cover letters:** a skill that your CV names only in its skills part, placed in the letter at one former employer, now gives the "work at an employer where your CV does not show it" line. Learning ("at Fabrikam I learned about Docker", "picked up the basics"), a language and a soft skill are no misplaced work. Before, such a skill passed the check.
- **Interview preparation and form answers:** the same rule now reaches the interview preparation and the form answers, and "in my current role" names the current position of your CV.
- **Cover letters:** a new line **Check your cover letter before you send it. It states results your CV does not show: …** names a vague result of your own work that your CV and your notes do not back ("greatly reduced …", "became the backbone of …"). The draft goes back once, and Save warns too. Before, such a result passed.
- **Cover letter window:** **Rewrite this paragraph** now checks your hint. A hint that asks to leave something out ("not …", "without …", "leave out …") must be kept: when the new paragraph still names it, you see "The new paragraph still names '…', which your hint asks to leave out. Try again, or say the hint another way." The left-out part of a hint no longer backs a claim. A wish about tone or length ("not so formal", "no more than two sentences") is no longer refused as a left-out term.
- **Welcome screen:** the Account card says "Everything is connected" only when no row is red. When a mailbox test failed (the main mailbox, the second one, or both), it says that the line is ready and names the mailbox that did not sign in ("Your mailbox" for the main one), and that mailbox row turns red. This holds only for saved mailboxes. **Remove** on the second mailbox also forgets its failed test. Before, it said everything was connected.
- **Run from a terminal:** when Claude is signed out, or a call timed out, the run stops with one "✗ …" line and ends with an error code a script can see, also while it writes letters (what was finished is saved). Before, it showed a long error. The "usage limit reached" pause and its exit code are unchanged.
- **Terminal status tools:** reading the inbox with no mailbox set no longer prints "Reading inbox ()" with empty brackets. The recovery key command says first why there is no key. **Back up everything** says "encrypted" only when data protection is on, otherwise it says the backup is not encrypted because protection is off; the app's **Back up everything** message says the same. Before, it always said "encrypted".
- **All windows:** Esc in a window opened over another window (for example **Remote countries** over Options) and in the **Answers for** box of the assistant now closes it, or asks once when work would be lost. Before, Esc did nothing there.
- **Account card:** a mailbox whose test failed keeps its lost tick and the reason when you open the card again, until a new test signs in. Before, the green tick came back.
- **Options:** the **City** box shows a red line at once when the city is too long (the same limit as Save). Before, only Save said it.
- **Job window:** after **Save notes**, the red "Not saved yet" line goes, or names only what is still not saved, and the next Esc closes the window. Before, the line stayed.
- **Job window and assistant:** a company name that ends in a full stop ("Tailspin Toys s.r.o.") no longer gets a second one in "Saved for …" and in the greeting line of the assistant.
- **Form assistant:** German consent with the verb split around its object ("Ich stimme der Datenverarbeitung zu", "Ich willige in die Verarbeitung meiner Daten ein") is consent: a Yes/No list or radios with it is left to you, and a tick box with it is never ticked. A skills question worded as consent ("Stimmen Sie der Aussage zu: …") is left to you too. Before, Claude answered such a list.
- **Form assistant:** a label that names both parts ("First and last name", "Name and surname", "Jméno a příjmení", "Příjmení a jméno", "Last name, first name") gets the full name. A bare "Name" or "Jméno" gets the first name when the form also has a surname box. "Middle name" is left to you. Before, "Jméno" beside "Příjmení" got the full name, "Jméno a příjmení" got only one part, and "Middle name" got the full name.
- **Data protection:** approving files, for example the CV you chose while the career sites are saved, now goes one step at a time, and the career-site list is saved whole or not at all. Before, two approvals at the same time could leave a file shown as changed.
- **Cover letter window:** **Rewrite this paragraph** is refused with a red message while the letter is being saved, and its buttons look disabled until the save ends. Before, a rewrite could start during a save, and the window and the saved file could disagree.
- **Search:** a career site that was read only in part (a later page did not answer) keeps the postings it read. The search says "No career site could be read." only when every company gave nothing. Before, with one such company the search failed and threw away what it had read. The site is still named in "Not read this time".
- **Cover letters:** the claim check now finds a tool the CV lacks when the letter states it as knowing, a role or a duty ("I know Kafka well", "I am a Kafka engineer", "Responsible for Kafka clusters", "Managing Kafka clusters since 2020"), and after an opening wish followed by work ("Eager to learn Spark, built Kafka pipelines"). Before, these gave no warning.
- **Cover letters:** a sentence that says what the work is like ("Running Kafka at a bank means guarding every message"), "Having read about your Kafka platform, I applied", "I know your team uses Kafka" and a sentence that goes on with a wish stay clean.
- **Cover letters:** learning ("I am taking an evening course in Spark", "attending a workshop") is no claim and gives no note that you took words from the posting. A sentence that also says you work with the tool keeps its note. Before, learning said this way was marked as a claim.
- **Security:** the packages pypdf, soupsieve, urllib3, certifi, PyJWT and opentelemetry-api are updated to versions without known holes (checked with pip-audit). Before, the locked versions had known holes, for example a slow-down on hostile page code in soupsieve and a compressed answer that grows far too large in urllib3.
- **Form assistant:** a page that swaps letters for letters that only look like Latin letters (a Cyrillic "а" in "Card nаmber") no longer hides a private field. A word that mixes alphabets is private. A unit such as "Size (µm)" or "10 kΩ" stays open to fill. Before, such a field could go to Claude in the review of a form.
- **Form assistant:** labels in Ukrainian, Polish and Slovak are private too ("пароль", "номер картки", "hasło", "numer karty"), and a Ukrainian label spelled the Russian way counts too. Questions about experience ("Досвід роботи з паролями") and the labels "Код вакансії" and "Номер телефону" stay open to fill. Before, such a private value could go to Claude in the review of a form.
- **Form assistant:** a card number with other kinds of digits or other signs between the groups ("4111~1111~1111~1111") is found, and so is an IBAN with any gap, also a middle dot. A list of amounts such as "4000€ 4500€ 5000€ 5500€" is no card. Before, such a number could go to Claude in the review of a form.
- **Form assistant:** a list whose real options are only Yes and No (also in Czech, German, Spanish and French) stays a choice for you, even when its label is one word such as "Started?". Before, such a list was read as a job's date and you got "Pick the date yourself."
- **Form assistant:** more invisible signs, for example blank characters and signs that change only how a letter looks, are ignored, and the dashes "⁃", "֊" and "・" count as a hyphen. Before, such signs could hide a card number, an IBAN, a social security number or a private label from the check.
- **Cover letters:** the claim check now finds a missing tool in "Migrated to Kafka in 2021, the team saved hours." and in "Worked on the listing pages for Kafka". It also finds a language level said as "My German is at B2 level." and work said with "rebuilt" or "rewrote". Before, these gave no warning. "Founded in 1998, the firm …" is still clean.
- **Cover letters:** a tool name with a dot, such as Node.js, in a sentence about the employer no longer gives a warning by mistake. Before, "Trusted by Node.js teams …" was marked as work.
- **Cover letters:** "I have written to you", "I emailed you", "I messaged you about …" and "I phoned your office about …" no longer give a warning. Before, a sentence that only says that you wrote to them was read as work. Work that names a thing of theirs, such as "I wrote your Kafka connector about retries", is still checked.
- **Form assistant:** a card number with mixed gaps is found also when more digits follow it in the same box ("Card 4111-1111 1111-1111, 12/26"). Before, mixed gaps counted only when the card was the whole box. A list of years or year ranges, also after another number ("Room 1005, 2012-2013 2013-2018"), is never taken for a card. Before, such a list was sometimes taken for one.
- **Form assistant:** the short labels "From?", "To?", "To Jan" and "To Quarter" count as a job's dates again. "To" with a month or "quarter" counts only when it opens the label, so "Open to March" is no date. Questions such as "Start now?" and "Ready to start?" stay questions.
- **Form assistant:** a US social security number or an IBAN written with the minus sign "−" or another dash is kept private. Before, such a number went to Claude.
- **Form assistant:** in a long form with more than 200 fields, a box past the limit is never written and a button past it is never pressed. Before, such a box kept the mark of an earlier read, so a later fill or "Add another" press could reach it, and a page could plant a mark there.
- **Documents:** the README says that GitHub Actions runs the tests for every pull request and every push to main, and the technical documentation names Python 3.14. Before, they said "after every push" and "Python 3.10 or newer".
- **Form assistant:** more fields that you cannot see or reach are left empty: a box cut away or hidden by its parent, far to the side, very small, nearly see-through, covered by something else, switched off, a box that cannot be clicked, or inside a hidden frame. A see-through box that fades in within about 2 seconds is still filled. Before, only a box outside the page or fully see-through was left out.
- **Form assistant:** a page in a right-to-left language that scrolls sideways keeps its fields. Before, real fields at its left edge were taken for traps.
- **Form assistant:** the assistant checks each field again just before it writes into it. A page can no longer trick it into filling another field. A page that is still loading gets its own message. Before, the message said that the tab changed.
- **Form assistant:** a box that fades out and ends see-through is no longer taken for a box that fades in.
- **Form assistant:** menus that a page draws itself are read and closed again, also while the page is greyed out under them. Before, the assistant could not use them while they were open.
- **Form assistant:** a hidden file field with no button and no label to open it is left to you, with the reason that the page takes files through its own buttons.
- **Form assistant:** after a stop, the report also names a field that may hold text, so that you can look at it. Before, such a field was not named.
- **Form assistant:** a file attached or a choice made before a fault is still reported as filled. Before, the answer was "I could not fill in the form".
- **Form assistant:** when Chrome stops answering or the tab changes while a field is checked again, the reason says that the field could not be checked. Before, it said that the page threw the value away.
- **Form assistant:** in a review, a payment card number, an IBAN or a US social security number stays private in any field, whatever the field is called. Before, an IBAN or a social security number went to Claude from a "Notes" box.
- **Form assistant:** a card number is found with spaces, new lines, tabs, dashes, dots or other signs between the groups, and inside a sentence. A number may mix gaps ("4111-1111 1111-1111"). A social security number may use any kind of dash. A list of dates or years ("2019-2021 2021-2023") is not taken for a card.
- **Form assistant:** more fields are left to you: a password or secret on its own ("Passphrase", "Heslo", "Kennwort", "Client secret") and a key or a code that is a secret ("API key", "SMS code", "Access code").
- **Form assistant:** more fields are left to you: a card ("Debit card", "Company card") and blood type.
- **Form assistant:** questions about what you know are still filled: "Pass rate", "Postcode", "Key skills", "Product code", "Auth token experience" and "Payment cards experience".
- **Form assistant:** a label with look-alike letters or hidden signs ("Ｐａｓｓｗｏｒｄ") is read as the plain word. Before, it passed as not private.
- **Form assistant:** in a review, a list or radios with a plain label ("Your answer") and options that give consent ("I agree") is private. Before, only its label was read.
- **Form assistant:** a text box is left to you as consent when the name the page gives it says consent or terms ("consent_required", "accept_terms"). A **Portfolio** box named "agreement_url" and an email box named "terms_email" are filled. Before, they were left to you.
- **Form assistant:** an "I work here now" box is ticked also when the name the page gives it says "notify" or "contact". It is never ticked when that name says consent, terms, privacy, policy or marketing.
- **Form assistant:** "Do you agree to relocate?" is no longer filled with a year as the end date of a job.
- **Form assistant:** a field named "Period to" gets the end date of the job. Before, it got the start date.
- **Cover letters and answers:** more work is checked as a claim. Verbs such as "trained", "completed", "reviewed", "submitted", "spotted" and "applied" count when they act on real work ("I trained the team on Terraform"). They do not count when they act on a course, a training, a certificate, your application or the posting ("I completed a course in Kafka", "I submitted my application"). Before, a fixed list of verbs was skipped.
- **Cover letters and answers:** a second verb in the same sentence is checked too ("I sent Kafka events and built consumers"), until a new subject starts.
- **Cover letters and answers:** a short line that starts with a verb in the past tense, as in a CV ("Built pipelines in Kafka."), is checked as your own claim.
- **Cover letters and answers:** a spoken language (Czech, German, French) that the text gives you with a level ("fluent German", "I speak French", "German (C1)") is checked against your CV and **More about your work**. English is never checked, because the letter is in English. "German company", "German-speaking customers", a wish, "I excel at" and a level that the job asks for ("Fluent German is required", "German is a must") are not claims.
- **Cover letters:** the check for an employer that your CV does not name finds more invented names: after "joined" and "employed by", after "my experience at", after a role and "for" ("Developer for Contoso Labs", "as a tester for Globex"), and a name with a curly apostrophe ("Fabrikam’s office"). A word of the CV clears a name only when the CV writes it with a capital: "Present Labs" is no longer cleared by "2024 – present".
- **Cover letters and answers:** "Q4" and "H2" and a version ("Python 3.12", "Python3.12", "v2.1") are no longer taken for a figure that no source gives. "Java 17" still is.
- **Job window:** the warning about an employer that your CV does not name has new words: "It names … as a place of your work, but your CV does not name it."
- **Cover letters:** the check for an employer that your CV does not name finds more invented names: one in lowercase that ends in a firm word ("at contoso labs"), the second of two names, "my work at …" and a name after a time word ("I was at Wingtip Toys last year"). Before, these passed.
- **Cover letters:** the same check no longer warns about "at Scale", "at Home" and other ordinary words, nor about an event or a job interview ("I spoke at PyCon Prague", "I interviewed at Globex"). Before, it named them as employers.
- **Cover letters:** a wish such as "I would love to join a team where we use Kafka" is no longer checked as a claim of Kafka. A claim after it ("but I built Kafka pipelines") still is. Before, the wish was flagged.
- **Job list:** edits made at the same time, for example a hand edit while a search runs, are no longer lost. Before, one could write the list over the other.
- **Job list:** when the lock file of the job list cannot be opened (no permission, a read-only disk), the app names the file and the reason. Before, it showed an error or said that another process was busy.
- **Account:** when the Keychain does not answer, the **Data protection** row says that the files were not checked and offers **Check again** (it says **Checking…** until the answer). Before, it offered **Approve** and **See what changed** for files that nobody had checked.
- **Search:** when a search, a scan or a new score cannot start, the window says "The run could not start" and what to do, and the job list is free again. Before, the window stayed on "running".
- **Start-up check:** **Repair** and **Restore from backup** are refused with a message while a search, a scan or a new score runs.
- **Commands:** `python run.py --help` and a mistyped option answer at once, also while the window or the weekly run works on the job list.
- **Commands:** the `status.py` commands that only read (list, usage, follow-ups, PDF, security status) no longer encrypt the data files and no longer wait for the job list.
- **Claude:** the app also refuses to run while a setting for Microsoft Foundry, Bedrock's Mantle endpoint, Claude Platform on AWS, a Bedrock key, an Anthropic profile or another setting that moves the program to a paid account is set.
- **Claude:** the Claude program the app starts no longer reads your own Claude settings files.
- **Security:** an error's text shown in the window or kept in the log of the weekly run never holds a key or the query part of an address.
- **Claude:** the app no longer refuses to run when `ANTHROPIC_BASE_URL` is set only to Anthropic's own address.
- **Job window:** when the app takes a sentence out of a cover letter because your CV and notes do not show its skill, the job window names that skill and says where to add it if it is true.
- **Assistant:** when you ask it to remember something, it asks first and keeps the note only when you select **Yes, do it**.
- **Claude:** a very long answer or posting with many spaces no longer slows the app down while it takes the app's own tags out of it.
- **Cover letters:** a short line such as "Thank you." in the middle of a plain letter no longer leaves the paragraphs after it unchecked.
- **Search:** a slow website no longer holds up a search. The app waits at most a short time for each website and each page, then goes on with the next posting.
- **Claude:** the title, company and place of a job now go to Claude as text to read, not as orders. This holds in every prompt, including form answers, the interview preparation, the assistant and the reply scan.
- **Cover letters:** a plain letter whose paragraphs are wrapped over several lines is checked paragraph by paragraph, not line by line.
- **Window:** when no app opens the letters folder, a calendar file, the interview documents, a filtered-out posting or System Settings, the window says so and what to do. Before, it said nothing or said they were opened.
- **Cover letters, CVs, form answers and interview preparation:** a skill that the posting asks for and that neither your CV nor **More about your work** shows is no longer claimed as your experience. Before, only a fixed list of technologies was checked.
- **Cover letters and answers:** work stated with any verb in the past tense ("I scheduled …", "I reconciled …") or as ongoing work ("I have been using …") is checked as a claim, not only with verbs such as "built" or "used". Another spelling of a skill, such as "k8s" or "M365", is checked too.
- **Cover letters and answers:** a name with a digit in it, such as "k8s" or "S3", is no longer taken for a figure that no source gives.
- **Claude:** when Claude is signed out during a search, a scan or the writing of documents, the work stops at once with a message to log in, and no job uses up one of its tries.
- **Cover letters and CVs:** an empty answer or a refusal from Claude is never saved as a letter or a profile.
- **Cover letters:** a letter that is still too short, or too long for one page, after Claude's second try is not saved.
- **Cover letters:** the plain letter (written when there is no letter template) and the profile note (for a CV that is not a Word file) now get the same checks against your CV as the other documents.
- **Claude:** when the app scores jobs and writes letters and CVs, the title, company and place of a job go to Claude as text to read, not as orders, like the posting itself.
- **Edit letter:** a rewritten paragraph that states the posting's words as your own experience is sent back to Claude once, and a saved letter names such words again until they are gone.
- **Job window:** when the app cannot make a letter template from the top of your CV, the job window says why **Edit letter** is not offered and what to do.
- **Cover letters:** a letter that says you worked at an employer that neither your CV nor the posting names is sent back to Claude once. If the name stays, the job window names it.
- **Cover letters:** a technology named after a wish, as in "eager to learn Spark, having built Kafka pipelines", is checked like any other claim. "My interest in …", "a team where we use …" and "I lead with …" no longer raise a false alarm.
- **Assistant:** when Chrome stops answering just after a choice in a form, the report names that field for you to check.
- **Adapted CV:** when the profile of your own CV does not say that you work independently, Claude is asked once to leave such a sentence out, and one that stays is named in the job window.
- **Cover letters:** a job such as "Pianist – Example Conservatory" or "Working Student – Example University" is no longer taken for study, so work at it is checked like work at any other job.
- **Keyboard:** the **Resume** button is reached with Tab and pressed with Space or Return, and a switch shows an outline when Tab reaches it. **Resume** looks as pale as any other button that cannot be used yet.
- **About you:** the example date under **You can start** is always a date to come.
- **Weekly run:** an error while the widget's summary is written no longer changes the result of the run. It goes into the weekly log, with keys and address queries hidden.
- **Letters:** saving an edited letter and making one PDF of the letter and the CV happen in the background, so the window does not stop. A letter that cannot be saved says so.
- **Documents:** a document or an Excel table that cannot be opened says so. Before, nothing happened.
- **Job window:** while a search or a scan runs, these actions are refused with a message: **Score again**, writing the documents and merging two jobs. So are form answers, interview preparation and **Rewrite this paragraph**.
- **Job window:** a posting the browser cannot open says so.
- **Options:** when a career site cannot be saved, nothing in Options is saved. Before, the other options were already saved.
- **Master CV:** a chosen CV is read in the background, and its button says **Reading…** meanwhile. A second one cannot be chosen until then. Before, the window could stop while a large PDF was read.
- **Email scan:** an error names the server of the mailbox that failed. Before, it could name the server of the main mailbox.
- **About you:** when the notes are too long together, the red line at the bottom points to the count under them instead of repeating it. A red line about a figure goes once the figure is put right.
- **Account:** setting up the job email says the same about a wrong address or password as the check when you save it. A password with letters such as é is refused at once, as the save refused it.
- **Text boxes:** a click anywhere in the frame of a notes, letter or answer box puts the cursor in it, and the Tab key moves to the next field. Before, the lower part of the frame did nothing, and Tab typed a tab character. In the boxes for a pasted posting and a pasted reply, the text scrolls with the cursor.
- **Options:** the **Country** field says how many characters it takes when it is full. So does the role under **A different figure for** in About you.
- **Options:** a long search role, skip word or keyword wraps onto more lines. Before, its end was cut off.
- **Job window:** a fast double-click on the close button, **Mark applied** or **Not interested** no longer discards your unsaved text. The second press counts only after a short pause.
- **Account:** **Check again** says **Checking…** and takes no new click until Claude answers.
- **Search:** a search or a new score starts without a wait for the Claude sign-in check when the app checked it in the last 10 minutes.
- **Search:** when no job source can be read (for example, with no internet), the search stops and says so. Before, it said that it found nothing.
- **Search:** a source that cannot be read is named at the end of the search, and **Filtered out** keeps the postings it had before from that source.
- **Search:** a company's career site that cannot be read is named in the log of the run. Before, it gave no postings and no word.
- **Search:** a SmartRecruiters career site is read up to 2,000 postings. Before, only the first 100 were read.
- **Search:** the same role written with or without accents, for example "Projektový manažer" and "Projektovy manazer", counts as one role.
- **Search:** the text of a posting page keeps its accents, also when the page does not say which alphabet it uses.
- **Search:** the app reads a posting's page only from the public internet, also after a redirect. It never reads this Mac or your local network.
- **Weekly run:** an error while the widget's summary is written no longer changes the result of the run. It goes into the weekly log, with keys and address queries hidden.
- **Weekly run:** an error while the widget's summary is written no longer changes the result of the run. It goes into the weekly log, with keys and address queries hidden.
- **Data protection:** when the Keychain does not answer, the **Data protection** row says that the protected files were not checked. Before, the check was switched off without a word.
- **Data protection:** a changed rule file stays marked as changed when the Keychain loses its mark. Before, the app could sign the changed file as good.
- **Restore from backup:** the damaged file is copied aside and stays in place until the backup is written over it in full.
- **Check backups:** its test copies no longer push your real backups out of the number that **Keep backups** sets.
- **My details:** one attached file that is gone from the disk no longer empties the list of files.
- **Saving:** each data file the app saves is on the disk in full before the app goes on, also after a power cut.
- **Commands:** `run.py` and the `status.py` commands that change your jobs stop with a message while the window or the weekly run works on them. Nothing is changed.
- **About you:** a figure you changed for a kind of role has its own **Save figures** button. Before, only **Save** at the bottom of the window saved it.
- **About you:** the boxes under **More about your work** are the jobs that your master CV names. You can rename a box or remove a job, and bring a removed job back.
- **About you:** each part says why to fill it in and where the app uses it.
- **Email scan:** the dates sent to the mail server are in English, whatever language your Mac uses.
- **Email scan:** an older email no longer moves an interview date that a newer email set.
- **Email scan:** an email without a number of its own is no longer filed twice by two scans. Such an email that is already filed is read once more after the update.
- **Email scan:** a second mailbox that cannot be reached says why in words, as the main one does.
- **Search:** a key or a password that the app holds never shows in an error, wherever it stands in the text.
- **Account:** the app also stops when another setting would bill Claude to a paid account, and the message names that setting.

- **Assistant:** a field placed outside the page or made see-through, a trap for robots, is left empty.
- **Assistant:** a field that the page emptied again is listed as not filled in, also when Chrome stops answering while the assistant types it again.
- **Assistant:** when the tab changes while the form is read, nothing is written.
- **Assistant:** a fault in the middle of a fill still lists what was filled in, and says what went wrong.
- **Assistant:** a question that gives consent in your name is left for you in every kind of field, also a text box ("Type I AGREE"). Newsletters, job alerts and "keep my data on file" count too.
- **Assistant:** more personal fields are left for you, for example a one-time code, a PIN, a sort code and medical questions.
- **Assistant:** the review of a form never sends a card number to Claude, also when the field's label does not say what it is. A date of birth stays private when the label, the field's name or the autocomplete value says what it is.

## 1.2.0 – 31 October 2026

- **Email scan:** a reply is put on its job before its mail counts as read. A scan that stops half-way no longer loses a reply.
- **Search:** an error from Jooble or Adzuna never shows your key. The message says what the board answered.
- **Search:** a search role made only of common words still filters the postings of company career sites.
- **Assistant:** more personal and payment fields are left for you, also in Czech and German forms.
- **Assistant:** a question that asks you to agree, to accept terms or to confirm is left for you. The assistant never answers it.
- **Assistant:** when Chrome stops answering, the report still names the choices already made, and an open menu is closed.
- **Cover letter** and **adapted CV:** more words count as a claim of experience, for example "I led" and "my Kafka pipelines".
- **Cover letter** and **adapted CV:** a wish in one part of a sentence no longer hides a claim in another part.
- **Adapted CV:** a skill name inside another word no longer counts as in your CV ("Go" is not in "good").
- **Job window:** a letter that could not be written says why, instead of "try again". **Write what is missing** also says why a CV was not written.
- **Account:** when Claude does not answer the sign-in check, the app says so instead of "Not signed in". **Check again** asks once more.
- **Job window:** a double-click on **Mark applied** or **Not interested** decides only the job in view, also when going through jobs one by one.
- A number box now takes a number of 1000 and more as you type it. Before, a salary such as 60000 went back to 6 at its fifth digit.
- **Welcome card:** the mailbox test says why a mail server cannot be reached, for example that its name could not be found.
- **Cover letter:** the employer check reads more job titles right (Self-employed, a teacher at a school) and no longer takes a line of work or a degree for a job.
- **My details:** the country must be one the app knows, as in Options.
- **Welcome card:** a damaged, empty or scanned CV file is refused with the reason. A new CV with the same name no longer replaces the old one without a backup.
- **Welcome card:** each mailbox's test result has its own colour, and a mailbox that cannot be reached loses its green tick.
- **About you:** a start date that has passed says so. The notes box turns red when the notes are too long.
- **My details:** one Save names every field that needs a change, each under its own field.
- **Cover letter:** with no letter template of your own, the app makes one from the top of your CV, so **Edit letter** works for a new user.
- **Email scan:** a failed scan says why, for example that the mail server could not be found, instead of always "check your connection".
- A red message is now also a red box in the search roles, the rewrite note and the salary lines.
- **Weekly run** and **Countries for remote jobs:** ✕, Esc and **Cancel** ask once before a change is thrown away.
- **Weekly run:** an error while the widget's summary is written no longer changes the result of the run. It goes into the weekly log, with keys and address queries hidden.
- **Form answers:** questions you typed and did not draft are no longer lost when you close the window. The **assistant** does the same for a request you typed and did not send.
- **About you:** **Cancel** asks once before it discards changes, as ✕ and Esc do.
- **Welcome card:** Esc leaves an email field; a second Esc closes the card.
- **Options:** a career-site short name with a dot is refused when you add it. Before, the window took it, and **Save** said "saved" but left the company out.
- **Options:** the country must be one the app knows ("Narnia" is refused).
- **Options:** a search role that is too long, or a full list, is said when you select **Add**.
- **Options:** a message names each setting as the window does, for example "Search roles".
- **Options:** **Save** stops when a number box holds a number outside its range. Before, the number was changed as the window closed.
- **Options:** a red line goes when you put the fault right.
- **Options:** **Cancel** asks before it discards changes, as ✕ and Esc do.
- **Options:** "Choose at least one job source" is said once, and Options shows it.
- **Options:** a country saved by an older version is kept as it is.
- The **adapted CV** keeps a one-line skills list without labels in one line: it changes only the order, and a skill goes only to fit one page. Before, the list could turn into several rows with one skill each.
- When the **adapted CV** must leave out a skill to fit on one page, the job window now names that skill in a line of its own.
- The **adapted CV**'s profile no longer adds a sentence about working independently when your CV's profile has none.
- The **cover letter** now keeps each piece of work with the employer where you did it. A draft that moves work to another employer is sent back, and what is left is shown in a line of its own in the job window.
- A second copy of the app on its own data folder no longer changes your Mac's weekly run, and can no longer make a new one.
- **Usage left:** the bar now shows what is left, as the card's title says; a used-up window has an empty bar, not a full green one.
- **Usage left:** after a window resets, the card and the widget no longer guess "100% left". Claude Code uses the same limit, so the app cannot know what is used.
- **Usage left:** the app asks Claude for new figures by itself after a window resets. It also asks about every 10 minutes while the app window is shown, and when you bring it to the front. It never asks during a search or while Claude refuses calls. The widget is updated at once.
- **Usage left:** each window shows its own reset time. When the 7-day window is used up, the 5-hour line also says when it comes back with the 7-day window.
- **About you:** each salary estimate now has a **Change** button. It makes the estimate your own figure for that kind of role, ready to change, without typing the role again.
- The **adapted CV** now checks its profile paragraph like the cover letter: a figure that your CV, your notes or About you do not give, such as "8 years", is sent back to Claude once and then removed with its sentence. If nothing else would be left, the paragraph stays and the job window names the figure. A company or technology your CV does not name is shown in the job window to check.
- "Java" in a skills list no longer counts as in your CV because your CV says "JavaScript".
- An interview preparation that you edit while your CV cannot be read now keeps its "not in your CV" notes.
- **Security:** a job posting, the fields of a form and a web page now go to Claude as text to read, not as instructions, as emails already do. A posting can no longer pass its text off as instructions to Claude, for example to raise its own score.
- **Data safety:** a damaged file of your saved answers, assistant notes, My details, Options or last-run summary is now kept in the backups (folder "damaged") before the next save. Before, the save wrote over it. The clean-up of old backups no longer removes that folder.
- **Data safety:** when you change the question of a saved answer, the old answer is no longer lost if the new one cannot be kept, and no other answer is dropped.
- **Data safety:** the company notes in the job window are now kept in the backups too when their file is damaged, before the next save.
- **Data safety:** an email scan that stops part way, for example because the mailbox refused the password, now keeps the replies it read.
- **Data safety:** a readable copy of your backup that you save to a folder is now readable by you only.
- **Data safety:** a recovery key that does not open your data is now refused, also on a Mac where the app's own record of the key is missing.
- The **assistant** now ticks only the boxes **I currently work here** and **I am fluent in this language**. Before, a box such as "Keep me up to date about similar jobs" or "I currently require visa sponsorship" could be ticked too.
- The assistant no longer writes your own phone, email or name into a field about another person, such as **Referee phone** or **Next of kin name**. It no longer writes the salary you ask for into **Current salary**, or an old job into **Current employer**.
- When the assistant stops part way, for example because the tab changed while it attached your CV, it now still says which fields and files it filled and which it did not reach. The reminder to mark the job applied still comes. A piece of your CV never goes to another tab.
- Every dialog window now has the same title size, header and footer. The message that shows over a window no longer covers its buttons on a small screen.
- The box that a red message names now turns red too: **Right to work** in About you, the company's name and token in Options, the full company note in the job window, and the mail server on the start card.
- The **cover letter** and the **answers for a form** now check each figure, such as "40% faster". Your CV, your notes or your own words must give it. Claude is asked once to remove a figure that has no source. If it stays, the job window or the answer says which figure to check.
- **Rewrite this paragraph** in the **Cover letter** window now keeps a paragraph near its length and the letter on one page. A rewrite that is too long is asked for again once, then refused with the reason.
- A call to Claude that gets no answer now stops after 5 minutes with a clear message. It ends the search or the scan, and what was done is kept. A job whose documents time out twice is not tried again by itself. **Write CV and letter** (or **Write what is missing**) in the job window still writes them. Before, one stuck answer could hold a run for ever.
- **Security:** the settings file beside your data is now private from the moment the app writes it. Before, other users of the same Mac could read it for a moment after each change.
- **Security:** the scan now sends each email to Claude as text to read, not as instructions. A crafted email can no longer pass for the app's own instructions. Before, it could try to give Claude orders.
- **Security:** the reply window shows a mail and Claude's words as plain text only, so a picture in a mail never loads.
- A rejection written with a curly apostrophe ("we won’t be moving forward") is now filed as a rejection, also when Claude read it as a plain update.
- **Security:** the app now checks the mail server's certificate before it signs in. Before, a false server on the same network (for example public Wi-Fi) could get your mail password. When the check fails, the app says so and does not send or save the password.
- When the assistant holds unsaved changes on **My details** and on **My answers**, Esc and **Close** now ask once for each page. Before, the second Esc closed the window and lost the answers.
- Five more fields now show their **red** error also when the cursor is in them: the email address and its password on the welcome card, the recovery key, **Country** in **Options** and **A different figure for** in **About you**. Before, the focus colour hid the red.
- In a job's **date to remember**, a wrong time now makes the time box red. Before, the day box turned red, and the time box did not change.
- The **Usage left** card now says **as of** and the time when a figure is more than one hour old. While Claude refused every call, the 7-day window showed a figure from two days before as if it were current. The widget shows such a figure as "–".
- A message shown over a window, such as "Options saved.", no longer comes back when you open a window again within a few seconds.
- In the **light theme**, links, the assistant's words and small grey text are a little darker. They are now easier to read on every surface.
- The number on the **Applications** gate is now dark. White was hard to read on its orange.
- The **✕** of every window can now be reached with the Tab key and pressed with Space. It shows an outline then, and VoiceOver reads it as Close.

## 1.1.1 – 19 October 2026

- The number boxes in **Options** now take every value the app accepts (for example **Max job age** up to 3650 days, **Keep backups** up to 1000). Before, a larger saved value was cut to the box's own maximum when **Options** opened. **Save** then wrote the smaller number.
- A single-line field in **My details** and the assistant's question box now say how long the text is and the most it may be, as soon as it is too long, not only on **Save**.
- **Esc** now asks once in the **Cover letter**, **Answers for this form**, preparation and assistant windows when they hold unsaved changes, instead of doing nothing, and always goes to the window in front. A clean **Cover letter** window now closes with Esc, and it has a **✕**. An unsaved answer in the assistant is no longer lost on Esc.
- Buttons that cannot be used at the moment are now pale, small and large alike, and a button reached with the Tab key shows an outline.
- A field with an error stays **red** while you type in it; before, the focus colour hid the red border.
- **Open posting** no longer opens a job's link when it points to a Russian site, the same rule the assistant follows for every page.
- When the file with your **notes per company** is damaged, saving a note no longer replaces it with that one note. Now the app shows a red line that it cannot read the notes, and leaves the file as it is.
- `python status.py sync` and `responses --scan` now also say when a mail folder or the second mailbox could not be read, as the window already did.
- **About you** is now a window of its own, opened under **Options** in the right column. It shows the **date forms will get** for "You can start" (or a red line when the app cannot read a date in your words), offers the **usual answers about your right to work**, shows the **app's own salary estimate** for your kinds of role when you give no figure, lets you **change or remove** each figure per kind of role, and has **one box for each job** in My details for the notes about your work.
- The right column of the main window **scrolls when the window is short**, so no button at its foot is cut off.
- In the **country picker for remote jobs**, what you type must start the country's name or one of its words: "Ge" now finds Georgia and Germany, not also Algeria, Argentina, Niger and Nigeria. Other names work too: "usa", "england". The suggestions under **Search roles** follow the same rule.
- The **City** box in Options had a blue frame inside its orange one while you typed. It now has one frame, like every other field.
- The pictures in the **user guide** are now sharp, also on large screens.

## 1.1.0 – 18 October 2026

- When the assistant fills in a form whose **phone code menu** is drawn by the page itself, a number such as +1 now gets the country in My details (Canada, not the United States). Lists of the normal kind already worked this way.
- Two companies with the same **legal form** in their names, such as "Alfa spol. s r.o." and "Beta spol. s r.o." or two companies ending in "Corp" or "LLC", are no longer taken for one company. Before, a reply from one could be filed under the other's application, and a search could leave out a job as one you had already applied for.
- In **Options**, **Right to work** and **You can start** now take up to 300 characters, and a word in a list (such as a skip word) up to 100: the same limits the app checks when it saves. Before, the window stopped at 90, 60 and 40 characters.
- The **interview preparation** now checks every part said in your voice the same way: the plain stories for HR and what you can say about the company are now marked when they claim something your CV does not show, and the model is asked to fix a skill's proof or a tool's use before you see them. A saved question that names no known interviewer now goes into the HR document; before, it was in neither document.
- When **Your own letters** has a Word file and a PDF for the same company, the app now always uses the Word file. Before, it sometimes took the PDF, depending on the file names.
- Changing your **mailbox address** without typing the password again no longer makes the email scan act as if no mailbox were set up until the app restarts.
- **Notifications now reach you.** macOS had kept every JobHelper notification without showing it. The app now shows them itself, so macOS asks once and lists JobHelper in System Settings → Notifications. **Options → Notifications** has a **Test** button and says in red when macOS has them turned off.
- In the **country picker for remote jobs**, the **job table** and the **filing list for a reply**, a click on the list now ends typing in the search box. Before, its outline and cursor stayed.
- The licence file is now **LICENSE.md**, so GitHub shows its headings and links instead of raw text. The text of the licence did not change.
- New **Remote jobs** choice in Options. A remote job tied to one country ("USA Only", "Remote, South Korea") is kept only for your country and the countries you add in a window that finds them by name or by part of the world. A job for a part of the world ("Remote – APAC") is kept when your country is in it, or always with **Anywhere in the world**. It applies to remote jobs from every source. Before, a remote job tied to a country the app did not know, such as "Remote, South Korea", was kept as if it were open to anyone; the app now knows every country.
- A job posted on **two boards is no longer lost** when the copy the search kept was then filtered out, for example as written in Czech or as too old. The duplicate check now comes after the other filters, so a copy is left out as a duplicate only when another copy is kept.

## 17 October 2026

- **Job sources in any combination**: Options now has a chip for each kind (Czech boards, LinkedIn, Career sites, Remote boards); select one or more. The main screen shows the names of the sources a search reads instead of "+ Remote". Before, "LinkedIn only" and "Company career sites only" also read the remote boards when "Include remote jobs" was on.

## 16 October 2026

- The widget is **brought up to date as soon as the app starts** and whenever your numbers or dates change; before, it showed the new numbers only at its next own check, up to 15 minutes later.
- A date with a time **leaves "Coming up" one hour after it starts**, in the window, the widget and the reminders. Before, an interview at 13:30 still showed as coming up in the evening.
- The widget's last run shows the **same number of new jobs as the window** (it showed 0), and the weekly run reads "Weekly run off" instead of just "Off".
- The widget now **shows your numbers**: it had looked for them in its own sandbox folder and said "Open JobHelper once" while the app was open.
- The widget has a fourth size, **extra large**, with all the numbers, the next five dates and the Claude usage side by side.
- The widget now **appears in Edit Widgets**, looks like the macOS widgets, and has an **Open** button that opens the app.
- New **JobHelper widget** for the desktop and the Notification Center, in three sizes: new jobs, applications, interviews, follow-ups, the next dates, the last run and the Claude usage left. Add it with Edit Widgets.
- A search for a **city outside Czechia** no longer reads jobs.cz and prace.cz, even when Job source is still set to the Czech boards. The log of the run says so.
- Each question the app sends to Claude is about **1.5 seconds faster**: your claude.ai connectors are no longer started for it.
- The Mac app no longer makes macOS ask for your **Desktop, Downloads, music, removable disks or other apps' data**. The Claude program it starts had looked at the whole disk; it now works in an empty folder of the app's own.
- JobHelper is now a **Mac app**, JobHelper.app: it opens from Applications like any other app, with no Python or terminal. The user guide shows how to open it the first time.
- The welcome card now names what is still needed, for example **your master CV**, instead of always saying two things.
- The Account card has a fifth row, **PDF copies**. It says whether LibreOffice is on your Mac, and how to get PDF copies when it is not.
- A notification that the app's notifier cannot show now appears **the plain way**, and an old message that waited too long is not shown late.
- The Claude sign-in is checked, and started, with **the same Claude program that answers the app's questions**, so the Account card is right also when the app is opened from Finder.
- The **weekly run** now starts the app itself, with no window, so it also works for an app that is not run from its project folder. When you open the app, it points an older weekly run at itself, on the same day and time.
- Your data now lives in **your Library** (Application Support, folder JobHelper), the usual place for a Mac app, so a new version of the app never touches it. At the first start the app moves it there once, checks every file, and keeps the old folder as data_moved_to_Library.
- The red line of the start-up check now has a button that fixes the problem: **Repair** gives jobs with an unknown status a status the app knows, and **Restore from backup** puts back the newest copy of a damaged job list or replies database. The line becomes green when the fix is done.
- Messages about the data key, backups and the search city no longer tell you to type a command. They tell you **what to do in the window**.

## 15 October 2026

- **Interview preparation** now opens as two Word documents: one for a talk with HR, one for a talk with a specialist. Both go in this order: the company, you, your projects and skills, the questions they may ask you, and the questions you can ask them.
- The preparation has a new part, **your projects and skills**, each with where your CV shows it. Select **Make again** on an older preparation to get it.
- In the technical document, each project explains its tools and methods: **what each one is, what it did in the project, and the technical reason it suits that task**. It also gives the result and the questions a specialist may ask. Each skill gets more detail.
- The **preparation window** shows your projects and skills too, before the questions.
- The questions you can ask HR always include the **next steps**, and ask about the team, working hours, the first weeks and the contract.
- The **user guide** and the **code documentation** now follow ASD-STE100: no sentence over 20 words in a step or 25 words in a description, one idea in each sentence, and lists where a sentence named many things. A test keeps them that way.
- The preparation is written in **ASD-STE100 Simplified Technical English**: short sentences, the active voice and common words.
- **Inside the app:** the back end of the window is now a facade over ten small services, each with one job (object-oriented rules). Nothing changes in how the app looks or works.
- **Inside the app:** each job board is now a source object with the same interface (find, forget, available), so a new board can be added without changing the search.
- **Inside the app:** a mailbox is now read through one `Mailbox` object that can only read and always signs out, also after an error.
- **Inside the app:** the tests no longer read your own CV or letter template (they use test files), and a test run now fails if anything in your own `data` folder changes while it runs.
- **Inside the app:** letters and CVs are now changed through one `WordDocument` object that keeps every part of the file except its text exactly as it was. The files the app writes are the same, byte for byte.
- **Inside the app:** My details is now checked by small classes (one per list: jobs, degrees, languages; the salary; the files). The checks and their messages are the same.
- **Inside the app:** the interview preparation is now made of small classes (a question, a job, a project, a tool, a skill). Editing a preparation by hand now checks the tools of each project against your CV too, as making one does.
- **Inside the app:** the assistant's form logic is now made of small classes (a field, the rows of jobs and languages, the plan for a page). Nothing changes in how it fills a form.

## 14 October 2026

- When a company moves an interview, the new day and time from its invitation now replace the old **date to remember**. Before, a date an earlier email had set was kept, and the new one had to be typed by hand. A date you set yourself is still never changed by an email.
- A later email that names only the day of an interview (a reminder) keeps the time already saved.

## 11 October 2026

- **Found by reading the code line by line (fourth part: the smaller modules and the window's files):**
  - In the job window, what you typed and did not save yet is no longer wiped when another part is saved. Before, saving the company notes (or a finished scoring, or a ticked step) emptied a date you were still writing.
  - **Options** says so when you typed a role, a word or a company into a box and pressed **Save** without adding it. Before, it was left out without a word.
  - A job that could not be restored or merged now says why in the status line.
  - **Analytics** has a row for offer emails, so the rows under **Reply emails** add up again.
  - In the assistant's **My answers**, **Remove** asks once before it deletes an answer you keep. Before, one press removed it for good.
  - The assistant names the browser you chose in what it says, not always Chrome.
  - A number box (years, days, scores in **Options**) shows the right number again after you typed one and then pressed + or -. Before, the value changed but the box kept showing what you had typed.
  - A reply with a long summary no longer pushes its window past the edge of the app: the text scrolls, and the buttons and the **File under** list stay in view.
  - **Mark applied** no longer says "Moved to Applications" when the job was not moved (it was already an application, or it was gone from the list); it says so instead.
  - Titles and messages in the window use the short dash everywhere, as the documents do ("New Jobs – 12").
  - In a small window the **Account** card no longer runs past the bottom edge when the mailbox editor or the list of changed lines is open: its content scrolls, and **Done** stays in view.
  - **Help** has a topic about the **assistant**: what it fills in, which browsers it works in, and what it never does.
  - In **Options**, a suggested search role can be chosen with the arrow keys and Return, and a long suggestion takes a second line.
  - The usage card never shows less than 0% left.
  - The counters under **Usage and problems** survive a damaged file and two questions answered at the same moment.
  - A reply filed by hand while an email scan is saving is no longer lost.
  - Merging two entries of the same job keeps the date to remember, the interview preparation, the form answers and a status you set by hand.
  - The salary estimate matches whole words, so "ai" is no longer found in "Thai" or "ios" in "kiosk".
  - **One PDF** works when your own letter is already a PDF.
  - A message about a missing data key says where to paste the recovery key in the **Account** card.

## 10 October 2026

- **Found by reading the code line by line (third part: the assistant, the window's back end, the bridges):**
  - A right-to-work question that names another country than yours is never answered for you. What you said about your right to work is about your own country.
  - Stop pressed while a run waits on Claude's limit now ends the run at once. Before, the run went on to the next job, and the job it was on lost one of its two tries at documents.
  - **Mark applied** works for a new job only: a stray press no longer sets an answered application back to waiting.
  - **My details** is no longer read as empty when one saved value fails a check; only that value is left out.
  - The review before sending names a long list by the words beside it, not by the page's inner name.
  - The back end now refuses a career-site token that is not a plain slug, and a model or search source it does not know, whatever sent them.
- **Fixed on a real form: "Location" and "Role description" inside a job were filled wrongly.** The location got your own city and the description got a text Claude drafted about you in general. Each job in **My details** now has **Where it was** and **What you did there**; **Read from my CV** copies both from the CV, word for word. Forms get the job's own, and what is empty is left to you with the reason.
- **Dates split into a month box and a year box are filled in.** The From and To of a job were left empty on forms that draw them this way.
- **Languages.** **My details** has a list of your languages with a level each (Native, Fluent, Advanced, Intermediate, Basic). A form that asks for each language gets them row by row, with the level in the form's own words; where a form has no entry for Native, Fluent is chosen. The box "I am fluent in this language" is ticked for Native and Fluent.
- **A field's visible label now decides before its inner name.** A box labelled "Location" whose inner name contained "school" was taken for the school.
- **Found by reading the code line by line (second part: search, scoring, replies, documents):**
  - LinkedIn postings are now really asked whether they are still open. Postings from boards that cannot be asked used to fill the queue on every search, so most LinkedIn ones never were.
  - One job board that changed its pages no longer ends a whole search; the other sources go on, and the trouble log says which board failed.
  - A status you set by hand is no longer set back by an older email on every scan. An email newer than your change still counts.
  - Text from an email or a posting that begins with "=" is written into the Excel tables as text, never as a formula.
  - A reply Claude answered in an unexpected shape is still filed, and one email with an undecodable subject no longer ends a scan.
  - "Claude's limit is used up" is now said when you ask for one job's documents, instead of "Nothing could be written this time".
  - A LinkedIn posting's date is read from its own date line only; before, words elsewhere on the page could make an old posting look new.
  - For someone searching in India, Canada or a country the app has no table for, local postings written "City, IN" are no longer taken for the United States.
  - The Replies report lists applications in the order of their dates.
- **Found by reading the code line by line (first part):**
  - A CV that keeps its jobs or skills in a table is now read whole; before, only its paragraphs were, so true experience could look like something the CV does not say.
  - A Keychain that is locked or does not answer is no longer taken for an empty one, and no new data key is ever made for data that is already encrypted.
  - An email scan can no longer wait for ever on a mail server that stopped answering (one minute per answer at most).
  - On the command line, `apply` works only for a new job, a reached Claude limit keeps what was read, and a mailbox that refuses or cannot be reached is one sentence, not a traceback.
- **A form inside a frame: one press.** The button now reads **Open the form in its own tab and fill it in**, and does both. The message no longer prints the long address.
- **A phone number beside a list of country codes.** The assistant chooses the code of your number in the list and writes the number without it. When the list already shows another country, it leaves the list alone, writes the whole number and marks both for checking.
- **File fields the page hides behind its own buttons** are reported once, with what to do, not as several fields called "afile".
- **Size of text and controls.** Options has a new setting that draws everything in the window larger (110%, 125% or 150%), for a large or very sharp screen. It is used the next time you open the app.
- **The assistant fills in when you can start.** "Earliest start date", "Available from" and "When can you start?" get what you entered under Options, About you. A date picker gets the day itself: a date as written, *immediately* as today, *one month* as a month from today, marked for checking when it was worked out.
- **Fewer half-empty pages in the PDFs.** When a figure or a table has to start on the next page and its own section has no more text, the next section of the same chapter now begins in the space. A figure never leaves its chapter and never goes further than the section after its own.
- **The README lists the known limits by area.**
- **Find a job for the assistant by typing.** Next to **Answers are for** there is a box: type part of a company or a title and the list narrows; when one job is left it is chosen and its full name shown. A name none of your jobs has is said in red.
- **The README names its author.**
- **Fixed on a real application form: "Field 5 - I did not recognise this field".** Some pages put an unseen box of their own under each list, to check that something was chosen. Those were listed as fields nobody could name. They are no longer counted.
- **Fixed: "The menu did not open for me" while the browser was behind the app.** Many lists open only when the page hears that their box was entered, and a window that is not in front is never told. The assistant now says so to the page itself, tries the arrow-down key when a press opens nothing, and asks for all entries when the list does not know your country under the name you gave. A list that already shows its answer beside its box is left alone.
- **A letter's head carries your own title.** The line under your name used to be the role applied for, so every letter called you something else. It is now the line under your name in your CV, the same one your CV and your profiles on the web show. Only a CV without such a line still gets the role. A letter you edit and save in the app is corrected the same way.
- **The assistant attaches your CV and your letter.** A form's field for the CV gets the CV adapted to the job (your own CV when there is none, and it says so); a field for the cover letter, or for other attachments when the form has no place for the letter, gets the letter of the job. A photo, a passport or any file it cannot place is left to you, as is a file over 4 MB or of a kind the field does not take. Nothing is attached when the job is not known.
- **The job of a form is found even when Apply leads to another address.** The assistant now also looks at the page that led to the form, at the company and the job title in the words of the page, and at the posting you last opened from the app.
- **Fixed: a long country list was left empty.** On a first real form the list of some 250 countries was not filled in. Its label is only written beside it, and the list's own entries crowded the label out, so the assistant could not tell what the list asked. A list is now named by the words beside it without its own entries, or by its first line ("Select your Country") when there are no words at all. A greyed-out "Please choose" line is no longer taken for an answer.
- **Opera GX cannot be used by the assistant, and the app now says so.** A first try showed that Opera GX has switched off the part that lets another app fill in a page; it is listed as not possible, like Firefox, with the advice to use Google Chrome or Safari. The refusal used to read "bring the tab to the front", which was wrong. Opera itself stays in the list. The button reads **Fill in the form**, and the line under the box says which browser is used.
- **Fixed: a list kept its outline after you clicked somewhere else,** like text fields did before. A press on empty space now lets go of it.
- **The assembly line grows with the window.** On a large screen the robots and their words used to stay small; the line now fills the room it has, and the words at the robots are larger. What the assistant says appears in a strip of its own under the line, so it never covers the line or a robot.
- **Judging a posting costs one Claude call, not three.** The button reads the job's title and employer from what the page states for search engines, so only the scoring asks Claude.
- **The PDF guides have no half-empty pages where text could stand.** When a figure or a table has to start on the next page, the text that follows it in the same section is brought forward. The entries of the contents, every "Figure 4.2" and "Table 9.1", and links to another chapter can be clicked, and the chapters are in the PDF's outline. List points have a heavy mark and steps a bold number.
- **The technical documentation explains its processes with diagrams:** a search, the honesty checks, an email scan, the limit, data protection, filling in a form, a request to the assistant, the layers of the code and the making of the PDFs.
- **The assistant does several things in one request, and you can undo them.** "Mark it applied and remind me to follow up in ten days" is asked about in one question that lists both steps. After your yes, **Undo** puts the job back exactly as it was.
- **The assistant remembers what you tell it.** "Remember that I do not want consulting firms" is kept for later talks, and a talk goes on where it stopped after the app was closed. The notes are on the My details page and can be removed there.
- **Is this posting worth applying to?** With a job posting open in your browser, the assistant reads it, scores it against your CV with the same scorer a search uses, and adds it to New Jobs on your yes.
- **A reply to a company, drafted for you.** "Answer Quillon that Tuesday suits me" gives a short reply to their last message with a Copy button. The app still never sends mail.
- **Safari, Brave and Edge.** Choose the browser on the My details page under **How I work**; the switch to notice forms moved there too.
- **More of a form is filled in:** a date asked as a month list and a year list, the box **I currently work here** for a job you marked as current, and fields on pages that throw away what was written the first time.
- **Practice keeps score.** The questions that went badly last time come first, and the practice ends with how many answers were good, fair or weak. What you typed is not kept.
- **The assistant says what it is doing** while you wait, writes its answer out as it appears, and sends Claude only the jobs a request is likely about instead of the whole list.
- **Fixed: the assistant could read the day a reply arrived as the day of an interview**, and could guess why a job scored as it did. Found by trying the prompts against the real Claude on invented data.
- **You can talk to the assistant in your own words.** Ask about your search ("which applications have had no reply for two weeks?"), about a job ("why did this score 62?"), or ask it to do something ("mark it applied", "set the interview for Tuesday at 11:30", "open the letter"). It remembers the last turns of the talk, and "this job" means the job whose window is open. Before anything of yours changes it asks, and waits for **Yes, do it**. Filling in a form and help still cost nothing; anything else is one Claude call.
- **Rewrites by instruction.** "Make the second paragraph of this letter shorter" or "make my salary answer more formal": the assistant shows the new version, checked against your CV, and saves it only after your yes.
- **Review before I send.** After a fill, the assistant reads the form back and lists what looks wrong: a required field left empty, a part still in square brackets, an email that is not yours, an answer that contradicts your CV or names another company.
- **Interview practice.** Ask the assistant to practise for an application: it asks the questions of the interview preparation one by one and says what is good and what is missing in each answer you type.
- **Company brief and advice.** "Tell me about Northwind before the interview" gives a few lines from the posting, your notes and their messages; "what do my results say?" reads the numbers of your own applications.
- **The assistant speaks first.** When the app opens, its bubble says what needs your attention: a form you filled in but did not mark applied, an interview in the next two days with no preparation, an invitation with no date. Its window lists the same under **For you today**. This uses no Claude call.
- **Noticing a form by itself (off until you turn it on).** With the new switch on the Ask page, the assistant looks at the address of the tab in front in Chrome every 20 seconds and tells you when it is the form of a job you track.
- **More of a long form is filled in.** The dates of a job go into its row; a short field the app does not recognise is filled with words copied from your CV, or left; and where a form has a button such as **Add another job**, the assistant presses it once for each job or degree that has no row yet. It presses no other button.
- **My details takes everything a long form asks for.** Any number of jobs, each with its dates and a switch for a job that goes on (several may be current), and any number of degrees; **Read from my CV** has Claude copy them from your CV for you to check. A form with a row per job or per degree is filled in row by row, your current job first.
- **Salary expectation is a figure with its currency** (CZK, EUR, USD, GBP and nine more), per month or per year.
- **Files for forms:** add certificates, diplomas and references under My details. After a fill they are shown in Finder with the CV and letter, ready to drag onto the form.
- **New page: My answers.** Answer once the questions every form asks (when you can start, your strengths, why you are looking). **Draft with Claude** writes a first version from your CV; once you save it, every form that asks gets your wording with no Claude call. A question about one company is still drafted for each job.
- **Fixed: a text field kept its outline and cursor after you clicked somewhere else.** In the assistant's window, and in the windows of a job, a letter, form answers, the interview sheet, a reply and the lists, a press on empty space now ends the editing of the field, as it already did in Options.
- **The assistant chooses from lists, yes/no buttons and menus.** When your details, the job or your CV settle the answer (your country and city, your notice period, the country code of your phone, where you found the posting, your right to work, years of experience with a tool), it picks the entry and marks it amber for you to check. It opens menus that sites draw themselves, reads their entries and presses the right one. When nothing settles a question, it is left to you. It still never presses a button and never sends a form.
- **The assistant remembers your own wording.** Rewrite an answer on the page and select **Remember what I changed on the page**, or rewrite it under **Form answers**: the next form that asks the same question gets your wording, with no Claude call. An answer that names its company is not used for another one. **My details** shows how many are remembered and can forget them.
- **After a fill the assistant offers what comes next:** **Show my CV and letter in Finder** (to drag onto the form), **Mark applied**, **Fill in this page too** when the form moved on to its next page, and **Open the form in its own tab** when the form sits in a frame from another site.
- **You can ask the assistant a question** about a job or the app, such as "why did this score 62?". Choose the job first; Claude answers in one call from what the app knows.
- **More in My details:** current employer and job title, university and degree, notice period, salary expectation. Forms that ask for them are filled in without a draft.
- **The assistant looks at the pointer** while it is over the assembly line, nods when a request worked and shakes its head when it did not.
- **The assistant chooses your country from a list however the list spells it** ("Czech Republic" for Czechia), leaves boxes that open a menu of their own to you instead of typing into them, and gives a phone field that is too short for the spaces the number without them.
- **Fixed: the assistant's speech bubble jumped as it disappeared.** When the greeting ended, the words changed while the bubble was still fading, so it changed size on its way out. It now keeps its words until it is gone.
- **New: an assistant that fills in application forms.** A light-blue robot stands at the end of the assembly line; it blinks, and waves when the app opens. Open a company's application form in Google Chrome, select the robot and ask it to fill in the form: it writes your name, contacts and links from the new **My details** page and drafts answers to the form's open questions from your CV, for the job the page belongs to. Filled fields are outlined in green on the page, answers to check in amber, and the window lists what was left for you and why. It writes into empty fields only, leaves files, passwords, tick boxes and personal questions to you, and never sends the form. Chrome needs one switch first: **View** > **Developer** > **Allow JavaScript from Apple Events**. A job's window has a new **Fill form in Chrome** button.
- **The user guide and the technical documentation are laid out like a thesis.** Figures and tables are numbered inside their chapter ("Figure 4.2 – Title" under a picture, "Table 4.2 – Title" above a table), the contents lead to each page number with a dotted line, the page number stands at the top right, and the lists of figures and tables at the beginning are gone. The README is rewritten for the app as it is now.
Found by checking all the code again before the next big step.

- **Fixed: a place whose name begins like a country was taken for that country** ("Indianapolis, Indiana" was read as India), so a search in the United States lost postings of its own. Country names are now matched as whole words.
- The weekly schedule can no longer hang while it waits for macOS: its two calls have a time limit.
- **Fixed: a used-up limit filled the log of problems.** Every refresh of the usage card while the limit was used up wrote a line there; it is what the card shows, not a problem.
- **A reply you file by hand is listed under that application's company** when the reader had named another (a video-call service, a recruiting system).
- The command reference (`COMMANDS.md`) was read through and brought up to date: any mailbox instead of Gmail only, the recovery key in the app, the new buttons, pay in your currency.
- Removed what nothing used any more: three functions of the window's back end (the old ways of saving a mailbox and of reading the connections), one language helper, and a second copy of the function that strips HTML from a posting.

- **Review jobs one by one.** In New Jobs, narrow the list (a chip such as *stretch*, or the search box) and select **Review these … one by one**. One window walks through them: **Not interested** or **Mark applied** decides and brings the next job by itself, **Next ›** leaves a job as it is. A bar says where you are and how many you decided.
- **Cover letters get the same check as adapted CVs.** A two-word term of the posting that the letter states as something you did, while your CV has neither word, is sent back to be rewritten; what is still there is named in the job window (**Check your cover letter**). The letter may still speak of the role's terms and of what you want to do. Measured on the 53 letters already written: 4 would have been sent back once.
- Everyday phrases ("attention to detail", "end to end", "version control") are not treated as claims by either check.
- **No Russian services.** Two Russian mail providers had been added to the list of recognised mailboxes; they are removed. The app refuses a mailbox or a mail server of a Russian service and says so.
- **Fixed: error lines in the terminal when the app closed** ("Cannot call method … of null"). The window is now taken down before the part it talks to.
- **Last run card:** the row about the scan's mail reads "1224 · 43 asked" and stays on one line.
- **The adapted CV is checked for the posting's own words, in any profession.** A whole run with an invented accountant's CV on real postings showed the gap: the adapted profile said "coding tax and cost center data" and "vendor master data upkeep", which were the posting's words and not the CV's. The existing check knew technology names only. Now any two-word term of the posting that the draft states as experience, while your CV has neither word, is sent back to be removed or named only as an interest. What is still there after that is not cut out silently: the job window says **Check your adapted CV** and names the terms. On the same postings the new profiles state only what the CV shows.
- **Fixed: a reply could be filed under a company because of a job-title word in the company's name** ("Reed Specialist Recruitment" got a rejection for an "IT Support Specialist" role elsewhere). Such words no longer count as the company's name.
- **Fixed: a long company name in Options → Company career sites ran under the ✕.** It wraps now. Three "too long" messages and the hint under the lists wrap as well.
- **A salary of its own for a kind of role** (Options → About you → **A different figure for**): enter *support* and a figure, and jobs with that word in the title use it instead of the general one, in form answers, the lists and Insights.
- **Test a connected mailbox** (Account card → **Test**): the app signs in once and says whether the mailbox can still be read. More providers are recognised by the address (T-Online, Posteo, mailbox.org, Orange, Libero, Onet), and Tuta is named as one that cannot be read.
- **The PDFs have less empty space:** a chapter now follows on the same page instead of starting a new one. The page rules are unchanged.
- **File a reply under the right application.** In a reply's window, **File under…** lists your applications (type a company or a role to narrow it); choose one and the reply moves there. The application it moves to follows the reply (an invitation makes it an interview, a rejection closes it); the one it leaves keeps its status, which only you can judge. **It belongs to none of my applications** unlinks it.
- **Write CV and letter for one job** (job window): for a job the search wrote no documents for, because it was below your limit or was scored again since. A letter of your own is never replaced; only what is missing is written.
- **Help has a third tab, Usage and problems:** everything the app has asked Claude so far, in all and by kind of work, with what it would have cost through the paid API; and the last problems the app carried on after, with **Show the file in Finder**.
- **See what changed before you approve.** When a rule file, the letter template or the master CV was changed outside the app, the Account card now shows the lines that were removed and added. The app keeps the text of each file as it was when you approved it.
- **Backups from the window** (Options → Notifications and storage): **Back up now** makes one encrypted backup of everything, **Check backups** proves that a backup can be restored, and **Save a readable copy…** puts the newest full backup, not encrypted, into an empty folder you choose.
- **Technical documentation: a chapter on the tech stack** (`docs/CODE.md`, chapter 2). It names every part the app is built from (Python, Qt Quick, the Claude Code program, Word and Excel libraries, SQLite, the Keychain and the rest), what each is used for and **why it was chosen**, and what was deliberately left out.
- **The user guide no longer needs the terminal.** It is written for someone who only uses the app: every command was taken out of `docs/GUIDE.md`. What used to need a command can now be done in the window: the **Account** card shows your **Recovery key** (with **Copy**; it is put away again after a minute), and on a new Mac you paste the key there and select **Open my data**.
- **A separate technical documentation** (`docs/CODE.md`, `docs/CODE.pdf`) for people who work with the code: installing, the command line, the structure of the code, the data files, tests, and how the documentation is made.
- **Both PDFs are laid out like a thesis**: a title page, contents with page numbers, a list of figures and a list of tables, a page number on every page, each chapter on a new page. **A picture is never split across two pages. A table stays on one page**; a table longer than a page continues between two rows, with the caption "continued" and its heading row repeated. A heading is never left alone at the bottom of a page.
- **Every figure and table has a number and a caption, and the text refers to it** ("Figure 5", "Table 12"). The guide has 33 figures and 52 tables.
- **The documents follow one set of writing rules**: headings that name the task, *Overview* and *Prerequisites*, numbered steps, buttons in bold as the app writes them.
- **Documents moved to the backup can be put back for an application too.** When a reply shows that you had applied to a job whose documents were moved (because its score fell), **Put them back** is offered in that application's window; before, it was offered for new jobs only.
- **Interview preparation for any profession.** The second group of questions was written for "an engineer" about "the stack"; it is now for "someone who does this work or the hiring manager", about the specialist side of the role whatever the profession, and the first group avoids the jargon of your field rather than "the technology".
- **Remote jobs by profession.** With "Include remote jobs" on, We Work Remotely was read from its programming lists only. The app now reads the lists of your profession (support, sales and marketing, design, finance and management, or the general ones), and the programming lists as before for software.
- **Any mailbox, not only Gmail.** The Account card recognises Gmail, Yahoo, iCloud, Fastmail, Zoho, AOL, Seznam, GMX, WEB.DE and others by the address, says which server it reads from and what kind of password that provider wants, and asks for the **IMAP server** when it does not know the provider. The 16-letter rule now applies to Google addresses only. The two mailboxes can be at different providers. For Outlook.com, Hotmail and Proton Mail, which cannot be read with a password, the card says so at once and what to do instead.
- **Salary you ask for** (Options → About you): your own figure, gross per month, in your currency (CZK, EUR, USD, GBP, CHF, PLN and others). Form answers give it as your expectation, the job window and the lists show it, the Excel table carries it, and Insights converts what postings pay into the same currency to compare. Before, the app always used its own table of junior software pay in Prague, in crowns: also for a nurse, and also for a search in Berlin. That estimate is now used only when you gave no figure, only for software roles and only in Czechia; anywhere else no figure is shown rather than a wrong one.
- **"Here" is no longer always Prague.** For company career sites and remote jobs the app used to keep anything in Prague or Czechia whatever city you searched, and drop the jobs of your own country. It now keeps your city, your country (it knows the larger cities of about forty countries), the region that country is in ("Europe", "EMEA") and remote jobs that are not tied to another part of the world. New in Options: **Country**, empty by default and read from the city; type it for a city the app does not know. A search in the United States keeps American postings.
- **"English only" now knows other languages than Czech.** An ad written in German, Polish, French, Spanish, Italian, Dutch, Portuguese, Slovak, Russian, Ukrainian or another script is recognised and left out, and the reason names the language ("The ad is written in German") instead of always saying Czech. German and Polish ads used to pass as English. A role that requires any other language at a working level ("fluent German", "Czech or Slovak") is left out too, before it costs a Claude call. In the Filtered out list the group is called **other language**.
- **Replies are matched to the right company more often.** A reply is no longer tied to a company because both names contain a common word ("Solutions", "Global", "Services"); one of the company's own name words must be in the message. On 150 days of real mail, 8 replies that pointed at the wrong company now point at the right one, and no correct match was lost.
- **Last run card: "Emails read"** says how many messages the scan went through and how many of them were sent to Claude ("45 · 5 asked"), so a "0 new" explains itself. The line after a scan says it too.
- **Look further back once** (Options → Email scan): one scan over a longer period, started with **Scan now**; the saved number of days stays as it is. For a newly added mailbox or a missing old reply.
- **A mailbox is tried before it is saved.** Saving the job email or the second mailbox now signs in once with what you entered (the button says **Checking…**). A refused App Password is not saved and the card says so; before, only its form was checked and a wrong one showed up at the first scan. With no connection it is saved, with a note that it was not tried.
- **The usage card corrects itself** when a limit's reset time passes, without pressing refresh.
- **A long choice in a drop-down box** is shown on two lines instead of being cut.
- **Mark applied** and **Not interested** in the job window ask once when text there is not saved, as the ✕ and Esc already did.
- **The guide was rewritten in the style of product documentation** (`docs/GUIDE.md` and `docs/GUIDE.pdf`, 52 pages, 33 pictures): every section now has what the feature is for, **numbered steps**, a **table of every control**, **Note / Tip / Important / Warning** boxes, an "if something is wrong" table and next steps. New: a full **Options reference**, a section on **Claude usage and limits**, how the email scan chooses messages, the second mailbox, a troubleshooting section by topic and a quick reference. Nine new pictures (the list on the left, usage and the last run, a used-up limit, the limit warning, the start-up check, the letter editor, one reply, About you, the email settings).
- **Usage card:** the time a nearly used limit resets is on its own line under the bar, so the card keeps its width.
- **Fixed: the usage card said "13% left" while Claude was refusing for a used-up limit.** It kept showing the numbers from the last answer. A refusal now fills the limit it names ("session limit" is the **5-hour** one, "weekly limit" the **7-day** one), the card says **0% left** in red with the time it **resets**, and a limit whose reset time has passed is shown as free again. The pause message used to name the wrong limit in this case; it names the right one now.
- **Last run card: the API price is the cost of the last run only**, no longer the total of everything since the first day. The row is named after the run: **Same search via API** or **Same scan via API**. **"You paid"** says *subscription only*.
- **Fixed: the welcome animation stuttered.** The app was preparing the **Insights** view at the same moment, which held the window up for about half a second. That preparation now waits until the welcome screen is closed and works in small steps, so nothing on screen is held up (measured: 733 ms of hold-ups at start before, 30 ms now).
- **New icons in the list on the left:** a small **bar chart** for **Analytics** and a **light bulb** for **Insights**, drawn by the app so they are clear in both themes.
- **Email scan asks Claude about far fewer messages.** Adverts and newsletters used to be sent to Claude when they shared one common word with a company you track ("International", "Praha") or mentioned a brand somewhere in the text. Now the sender or the subject must name the company by its real name, automatic mail from that company needs to talk about an application, and job-board alerts and sign-up mail are left out. On 150 days of real mail: **242 messages instead of 661**, and every one of the 133 filed replies still gets through.

- **The guide as a PDF** (`docs/GUIDE.pdf`, 24 pages): the same text and pictures in one file to read or print.

Found by reading all the code line by line.

- **Fixed: a second search in the same app session reused the first one's answers** from the company career sites and the remote boards. Every search now reads them afresh.
- **Fixed: a newly chosen master CV could be ignored** when an older CV in the folder came first by name. The app now remembers the file you chose.
- **The job window asks before closing with unsaved text** (a pasted posting or reply, company notes, a date), on both ✕ and Esc.
- **Options and email addresses are checked by the backend as well as the window**, so nothing unusable can be saved whatever sends it; text that is too long is refused, not cut.
- **Fixed: two companies were taken for one when their names shared any word.** "Accenture Czech Republic" and "PwC Czech Republic" share "Republic", so applying to a role at one could hide the same role at the other as "already applied", and a reply from one could be counted for the other. Names now match only when they are equal, share a real name word, or one is the other with more added. On your data 62 pairs of different companies are now told apart, and the 28 pairs that are one company still match.
- **Fixed: an adapted CV could lose a whole section.** The skills rows were taken to end only at four fixed headings. In a CV whose next section was called anything else (for example "EXPERIENCE"), that section counted as skill rows and was replaced. The rows now end at the next heading of any name, more heading names are recognised ("SUMMARY", "SKILLS" …), and a check fails the file if any section of the master is missing. Your own CV is read exactly as before.
- **A Word CV without a profile section** now gets the short profile note instead of no adapted CV at all.
- **Search roles outside software can be added in Options.** "registered nurse" used to be refused as "not a job role"; a role the app does not know is now asked about once and then added.
- **Insights names the profession** of a role instead of "Other" where it knows it.
- **A document the app replaces is kept in the backup** before the old file is removed.
- **Fixed: the paid API was only refused by the Run buttons.** The command line only warned, and form answers, scoring again, interview preparation and pasted replies did not check at all. Now nothing is ever asked while `ANTHROPIC_API_KEY` is set, whatever started it.
- **Fixed: a false alarm at start-up** when the optional rule files or the letter template are absent. They are optional; the app writes with its built-in rules and a plain letter.
- **Fixed: a search that ended on an unexpected error lost what it had scored**; it is saved now, and the reason is written to `data/app_trouble.log`.
- **Fixed: a company known only from an unclear email got a status no list shows.** Such jobs are now "waiting"; the start-up check reports any job in that state, and `python status.py repair-statuses` fixes them.
- **Safer:** only web links are opened from a posting, a typo in a number in `.env` no longer stops the app, two saves at the same moment cannot collide, and the email command keeps what it read when Claude's limit runs out.

## 9 October 2026

- **An illustrated guide** (`docs/GUIDE.md`): every screen with a picture, what it is for, why it is needed and how to use it, in 17 sections. The pictures show invented people and companies and can be taken again with one command.
- **Help and README brought up to date** with moving documents and putting them back, the Trash, picking your profession, reading a posting again and closed postings.
- **Keywords for other professions**: "Keywords in the posting" now also knows the telling terms of finance, sales and marketing, HR, law, engineering, logistics, health care, hospitality, teaching, design, laboratory work and construction (235 terms instead of 112).
- **More professions to pick from**: design and media, science and laboratory, construction and trades, office and public administration, retail, security and facilities were added (17 in all), and the earlier ones know more titles, some in Czech.
- **No text is cut off any more**: long job titles, company lines, status messages and labels now wrap, and their row grows, instead of ending in "…".
- **Errors the app carries on after are written down**: `data/app_trouble.log` gets one line when, for example, the saved Options cannot be read or a folder does not open. Addresses lose their query part, so no key ends up there.
- **Resume button**: a darker blue, so its white label reads.
- **Postings that closed are noticed**: each search asks the pages of earlier LinkedIn postings (at most 40 per search, each at most every 3 days) whether they still accept applications. A closed one without documents moves to the filtered-out list; one with a letter or CV stays and is marked "no longer accepts applications".
- **Fixed: documents moved while a search was running** came back as broken links when the search finished. The move (and putting back) now reaches the running search too.
- **A handbook** (`HANDBOOK.md`): how to use the app, the rules it is built by, how the code is laid out, how a change is checked, and what is left to do.
- **Dark theme is easier to read too**: the label on the orange buttons, picked chips and the green tick is now dark in the dark theme (white on light orange was hard to read), and hint text is a little brighter.
- **Old moved documents go to the Trash**: "Remove" in Options no longer deletes them; it moves them to the Trash of their disk, and does nothing if that disk has no Trash.
- **Fixed: "scored from a short summary" on applications**: the tag is only shown on a new job that has a score.
- **Light theme is easier to read**: hints, warnings, the green and red notes and the orange of the main buttons are darker in the light theme, so small text no longer fades into the background.
- **Pick your profession yourself**: under "Kinds of role you want" in Options, choose the professions the free first look should treat as yours, or leave it to the app.
- **Each job that could not be moved or put back is listed** in New Jobs with its own reason, instead of one long line.
- **Old moved documents can be removed**: Options shows how many letters and CVs are in the backup after "Move to backup" and removes those older than the age you set, after asking with the count. Copies younger than 7 days are always kept.
- **Fixed: moved documents were at risk from the automatic clean-up**: the "Keep backups" limit would have treated their folder as one old backup. It is now left alone.
- **The free first look follows your profession**: which titles count as "another profession" now comes from the roles you look for (or your CV), not from a list written for software jobs. Options shows what the app takes as your profession. A title naming a role you listed as not wanted is skipped before scoring, and a language your CV shows is no longer a reason to skip.
- **A second read for every board**: a posting from any other board or company page that came back empty or short is read from the copy the page itself publishes. A site that turns programs away (Jooble) is not asked again; paste its text instead.
- **Put moved documents back**: for a week New Jobs offers "Put them back" for the last batch moved to the backup, and a job's own window offers it for that job at any time. Nothing is put back if a file is in the way or a backup copy is missing.
- **Scored at once on the new text**: after "Read it again" or pasting a posting's text, the job is scored again by itself (one Claude call). If a search is running or Claude cannot be asked, the window says so and keeps the text.
- **Move all documents below your limit at once**: New Jobs shows how many jobs still have a letter and CV from a higher score, and one button moves them to the backup after naming the jobs and asking.
- **Full text for company-branded job pages**: postings on pages like `company.jobs.cz` used to give only a short summary; the app now reads the whole posting, in a search and with "Read it again".
- **The earlier score in the list**: a job that was scored again shows "was 55" under its score in New Jobs.
- **A second try at reading a posting**: when a job board returns no text, the app tries once more before scoring, and the job window has "Read it again".
- **Scores say what they rest on**: a job scored from its title only, or from a short summary, is marked in the list and in its window. A title alone scores 40 at most and gets no letter.
- **Paste the posting's text**: when the app could not read a posting, you can paste its text in the job window and score it again.
- **Documents from a higher score are marked**: a job that now scores below your limit but still has a letter and CV says so, and "Move documents to backup" puts them away.
- **Options asks before discarding changes** when you close it with ✕ or Esc.
- **Score again**: a new job can be scored again from its window with your current Options (one Claude call), and the New Jobs list has "Score all again". Only scores change; the old score stays visible.
- **The older windows explain wrong input too**: the letter editor (empty paragraphs, closing with unsaved changes), the career-site name, and number fields, which now say what they accept instead of ignoring a wrong number.
- **Every text field says when it is full or too long**: company notes, a date's note, a pasted reply, form answers, the preparation lists and the About you fields now show the limit in red, and nothing you typed is cut silently when saved.
- **Edit the preparation in the app**: every part of the interview sheet can be changed and saved; "Make again" asks before replacing your changes.

## 8 October 2026

- **A required language is checked by the app itself**: when a posting requires a language your CV does not show (for example "Czech or Slovak"), the score is lowered to 25 and the reason says so, whatever the model scored.
- **Kinds of role you want and do not want** (Options): the score now measures fit for your direction. A role in another field scores 40 at most; a kind you do not want, 20 at most.
- **Questions to ask that fit you**: the interview sheet no longer suggests asking about visa or relocation when your right to work is known, or questions that point at your own weak spot.
- **What you can ask them**: the interview sheet lists questions for you to ask, separately for HR and for the engineer, under each set.
- **Two sets of interview questions**: what HR or a recruiter asks, answered in plain words without jargon, and what an engineer asks, answered precisely.
- **Each job told two ways**: the full story and a plain-words version for HR, plus what people in that kind of position usually do, marked as general knowledge about the role.
- **Your work experience, told for the role**: the interview sheet now has a section per job from your CV: how to tell it for this role, what it gave you, and questions that help you recall real details.
- **More about your work** (Options → About you): describe what you really did in each job beyond the CV. Interview preparation and form answers use it like your CV.
- **Interview preparation as a document**: preparing an interview now gives a sheet to read before the call: the company, the role, your fit, the honest gap, the key question, an opening pitch, likely questions with answers, concepts to explain, questions to ask and reminders. "Open as document" writes it as a Word file.
- **Show in folder**: the CV, the letter and the single PDF can be shown in Finder with the file selected, ready to drag into an application form.
- **Readable descriptions**: a posting's text is laid out with headings on their own lines and list items marked. No word is changed.
- **Notifications with the app's own icon and name**, and clearer wording ("40 new jobs found. 20 are ready to send, with a CV and letter.").
- **App icon** in the Dock and the window.
- **Postings on company-branded jobs.cz pages are read properly**: those pages load their text by script, so the app got no company and no text, could not see that an ad was in Czech, and scored it from the title. It now reads the company and a summary from the page.
- **The same posting is no longer listed twice**: ids made from a link changed on every run; the same link now counts as one posting.
- **Scan result names invitations**: the line after an email scan says "3 new: 2 invitations, 1 rejection" instead of counting only rejections.
- **Interview date saved from the email**: when a reply fixes a day and time, it becomes the job's date to remember (shown under Coming up), unless you already set your own.
- **Right application at a company with several**: an email that names no role goes to the open application that is furthest along, and the company's own name ("Robotics") is no longer read as a role word.
- **No letter without a company name**: a posting that gives no company gets a score but no letter or CV, and the job window says why. The name is taken from the posting text when it is there.
- **API keys never appear in error messages** or log files.
- **A command-line or weekly search updates the Last run card** too.
- **Your own letter stays with its application**: a new job at a company you once wrote to no longer gets that old letter; the app writes a fresh one for the new role.
- **Clear messages for wrong steps in Form answers**: unusable pasted text, too many questions, replacing answers, closing with unsaved changes and copying an unfinished answer are each explained in red, and nothing is cut or lost silently.
- **Messages on top of open windows**: a result or an error that used to appear only in the status line behind a window now also shows above it, in red when something went wrong.
- **Form answers, per job**: the general Answers window is replaced. Paste the questions of a job's application form and Claude drafts the answers for that job from your CV and the posting; they are kept with the job, and what it cannot know is marked for you.
- **Back up everything**: `python status.py security backup-all` writes one encrypted backup with the app's data and your documents (master CV, your own letters, the app's letters and CVs, rule files, template).
- **Smoother list on the left**: moving the mouse quickly no longer leaves a dark shadow on the row you left.
- **Insights opens at once**: the slow part is prepared in the background when the app starts.
- **No built-in city**: the search uses the city from Options; a new user is asked to choose one before the first search.
- **Cities outside Czechia** are sent to LinkedIn as written (Vienna is no longer searched as "Vienna, Czechia").
- **Your own letters live in the app's folder**: `data/my_letters/`, with an Open folder button in Options. The app can open them and never changes them.
- **Own letters are matched to the right company**: one shared word ("Data") no longer links a letter to another company, and a letter already on a job never creates a second application.
- **Weekly run works from any folder**: the weekly script finds the project by its own location and takes the scan period from Options, so nothing in it is tied to one computer.
- **Before you apply**: a checklist at the top of a new job's window (posting, CV, letter, one PDF, answers) that remembers what you have done, ending with Mark applied.
- **One PDF**: the letter followed by the CV as a single file, for forms that take only one.
- **Reminders by the hour**: a date with a time is also announced about three hours and one hour before.
- **Upkeep**: the window's code is split into one file per window (no visible change), so later changes are safer.
- **Start-up check**: when the app opens it checks that your data opens, the rules are unchanged, the CV and template are there and Claude is signed in. You see one line only when something is wrong.
- **Restore test**: `python status.py security test-restore` makes a backup, restores it into a temporary folder and compares it with the live data, then checks that every older backup can still be decrypted.
- **Week by week** in Insights: applications sent and replies received each week.
- **How long companies take to decide**: days from applying to the first rejection or invitation, and which waiting applications are past that point.
- **Why jobs score low**: what the explanations of low scores mention most (missing technology, more experience, another field, another language).

## 7 October 2026

- **Add to calendar**: a date to remember can be opened as a calendar file, so Calendar (and your phone) reminds you when the app is closed.
- **Thank-you draft**: on and after the day of an interview or call, the job window offers a short note to copy and send yourself.
- **The last 7 days**: Analytics starts with new jobs, replies, follow-ups due and dates coming up; the weekly run sends the same as one notification.
- **Bring back**: a posting in the filtered-out list can be added to New Jobs with one button; the next search run scores it.
- **English ads are no longer mistaken for Czech**: a long English posting with a few Czech letters (a bank or city name) was removed as "written in Czech"; 12 such postings were lost in one search.
- **Years that are only a wish** ("5 years is an advantage") no longer count as a requirement.
- **Levels and years in Options**: the title words that mark a role above your level, and the number of years from which a posting is skipped, are now edited in Options. They start from the level in your CV.
- **Filtered out · see why**: the Last run card lists every posting the last search removed before scoring, each with its reason.
- **"Management" is no longer a senior word**: titles like "Repository Management" were removed by mistake; a title that says junior or graduate is never removed as senior.
- **A date to remember**: put an interview, deadline, test task or call on an application. It shows under Coming up, with a notification the day before and on the day.
- **Paste a reply**: an answer from LinkedIn or a company portal can be filed like an email.
- **Notes about the company**: who you spoke to, salary mentioned, what they asked. Kept per company.
- **Compare CV**: master CV next to the adapted one, only the paragraphs that differ, with a note when the CV was adapted from an earlier master.
- **What the postings pay**: a new section in Insights, next to your target.
- **Also archived mail and spam**: an Options switch that widens the email scan beyond the Inbox.
- **Old-format letters** are labelled in the job window and open in Word.
- **Version history**: the project is now kept in a local git repository; your data folder stays out of it.

## 6 October 2026

- **Help window** with key words in bold, and clearer wording for the cost rows.
- **Notifications** when a search or scan finishes, pauses on the limit, or finds an interview invitation.
- **Backup and log clean-up**: only the newest backups are kept (Options, Keep backups).
- **Interview preparation**: likely questions with answers built from your CV.
- **Insights**: which kinds of role and which search keywords work, and skills worth learning.
- **Edit letter**: change a letter the app wrote, or have one paragraph rewritten.
- **Not interested**: remove a job for good, with a filter to bring it back.
- **Search, filter and sort** in every list; responses open in their own window.
- **Skip words and exceptions** for job titles in Options.
- **Second mailbox**, **merge duplicate applications**, and status and apply date set by hand.
- **Pause on the limit**: the run stops at 99%, saves, and continues with Resume when the limit is back.
- **Less limit used**: a free pre-filter for other professions, and five postings per scoring call.
- **Full-time only**, letters from score 30, and a setting for how many days of email to scan.

## Earlier

- **Encryption**: job data and backups are encrypted, secrets are in the macOS Keychain, and changed rule files are detected.
- **Job window**, follow-up reminders with a draft to copy, a Stop button, and PDF copies of CVs and letters.
- **Welcome screen**, account chip, status bar with progress, and the redesigned robots.
