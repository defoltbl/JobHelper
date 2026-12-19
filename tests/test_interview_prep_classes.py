"""The parts of an interview preparation as small classes (jobhelper/interview_prep.py)."""
import pytest

from jobhelper import interview_prep as ip


def test_each_part_cleans_itself_and_refuses_what_is_unusable():
    q = ip.Question.from_reply({"question": "Why us?", "answer": "I like robots.", "kind": "odd", "audience": ""})
    assert q.to_dict() == {"audience": "hr", "kind": "about you", "question": "Why us?", "why": "", "answer": "I like robots."}
    assert ip.Question.from_reply({"question": "No answer"}) is None
    assert ip.Question.from_reply({"question": "Tell me about PPO.", "answer": "I used it.", "kind": "technical"}).audience == "technical"
    assert ip.Tool.from_reply({"tool": "PyTorch", "use": ""}) is None                              # a tool that did nothing is no tool
    project = ip.Project.from_reply({"name": "Agent", "what": "I built it.", "tools": "PyTorch",
                                     "tech": [{"tool": "PyTorch", "about": "A library.", "use": "It trained the model.", "why": "It is fast."}, "junk"]})
    assert project.tools == ["PyTorch"] and [t.tool for t in project.tech] == ["PyTorch"]           # one sentence where a list was asked: one item
    assert project.to_dict()["tech"] == [{"tool": "PyTorch", "about": "A library.", "use": "It trained the model.", "why": "It is fast."}]
    assert ip.Project.from_reply({"name": "", "what": "x"}) is None and ip.Skill.from_reply({"skill": "Python", "proof": ""}) is None
    assert ip.WorkStory.from_reply({"job": "Intern, Acme", "story": "I wrote tests."}).to_dict()["gained"] == []


def test_a_preparation_holds_everything_said_in_your_voice_to_the_cv():
    prep = ip.Preparation.from_reply({
        "questions": [{"question": "Tech?", "answer": "I deployed it with Kubernetes.", "kind": "technical", "audience": "technical"},
                      {"question": "You?", "answer": "I am Alex and I like data.", "kind": "about you", "audience": "hr"}],
        "pitch": "I build agents.", "projects": [{"name": "Agent", "what": "I built it.", "plain": "A game program.",
                                                  "tech": [{"tool": "Kubernetes", "about": "Runs containers.", "use": "I ran it on Kubernetes.", "why": "It scales."}]}],
        "skills": [{"skill": "Python", "proof": "Every project.", "detail": "I wrote the loop."}]})
    saved = prep.as_dict()
    assert [q["audience"] for q in saved["questions"]] == ["hr", "technical"]                     # HR first, as the documents read them
    where = [w for w, _ in prep.voice()]
    assert "The opening pitch" in where and "The project Agent" in where and "The project Agent for HR" in where and "The skill Python" in where
    bad, third = prep.problems(["Kubernetes"], "Alex")
    # what the model is asked to fix is what the user sees marked: the tool's use too, not only the answers
    assert bad == [('The answer to "Tech?"', "Kubernetes"), ("What Kubernetes did in Agent", "Kubernetes")]
    assert third == ['The answer to "You?"']
    prep.mark(["Kubernetes"])
    assert saved["questions"][1]["check"] == "Kubernetes" and saved["questions"][0]["check"] == ""
    assert saved["checks"] == ["What Kubernetes did in Agent mentions Kubernetes as experience, which is not in your CV."]


def test_the_retry_and_the_marks_read_the_same_parts():
    """Before, the plain stories and the words about the company were sent back but never marked, and a skill's proof
    and a tool's use were marked but never sent back: one list now serves both."""
    prep = ip.Preparation.from_reply({
        "questions": [{"question": "Q", "answer": "A plain answer.", "kind": "about you", "audience": "hr"}],
        "company_say": "I have used Kafka in production for years.",
        "experience": [{"job": "Intern, Acme", "story": "I wrote tests.", "plain": "I ran Kafka every day."}],
        "skills": [{"skill": "Python", "proof": "I deployed Kafka with it.", "detail": ""}]})
    bad, _ = prep.problems(["Kafka"])
    prep.mark(["Kafka"])
    sent = [where for where, _ in bad]
    marked = [c.split(" mentions ")[0] for c in prep.as_dict()["checks"]]
    assert sent == marked == ["What to say about the company", "The plain story about Intern, Acme", "The skill Python"]


def test_an_honest_bridge_is_fine_in_an_interview_but_not_a_claim():
    assert ip.unbacked("I have not used Kafka; the closest I have done is RabbitMQ.", ["Kafka"]) == ""
    assert ip.unbacked("I have worked with Kafka for two years.", ["Kafka"]) == "Kafka"
    assert ip.unbacked("I would like to work with Kafka.", ["Kafka"]) == ""


def test_who_asks_a_question_is_one_rule_for_the_sheet_and_the_documents():
    from jobhelper import prep_doc
    assert prep_doc.audience_of is ip.audience_of and prep_doc.AUDIENCES == ip.AUDIENCES
    assert ip.audience_of({"kind": "technical"}) == "technical" and ip.audience_of({"kind": "about you"}) == "hr"
    assert ip.audience_of({"audience": "HR ", "kind": "technical"}) == "hr" and ip.audience_of({"audience": "odd", "kind": "your projects"}) == "technical"


def test_editing_by_hand_runs_the_same_check_as_making_it():
    prep = ip.Preparation.from_reply({"questions": [{"question": "Q", "answer": "A plain answer.", "kind": "about you", "audience": "hr"}],
                                      "projects": [{"name": "Agent", "what": "I built it.",
                                                    "tech": [{"tool": "Docker", "about": "Containers.", "use": "It packed the app.", "why": "Same everywhere."}]}]}).as_dict()
    new, problem = ip.apply_parts(prep, [{"key": "projects.0.what", "text": "I built it and ran it on Kubernetes."}], cv_text="I know Python and Docker.")
    assert problem == "" and new["checks"] == ["The project Agent mentions Kubernetes as experience, which is not in your CV."]
    # the CV could not be read this time: the checks stay as they were, they are not wiped
    again, problem = ip.apply_parts(new, [{"key": "projects.0.what", "text": "I built it and ran it on Kubernetes, at scale."}], cv_text="")
    assert problem == "" and again["checks"] == new["checks"]



def test_editing_by_hand_knows_the_company_the_preparation_is_for(isolate_data):
    """Review of #149: after an edit, "Contoso Labs" (the company written to) was read as the former "Fabrikam Labs"."""
    from tests.test_claims import TWO_JOBS
    prep = ip.Preparation.from_reply({"questions": [{"question": "Why us?", "answer": "A plain answer.", "kind": "about you", "audience": "hr"}]}).as_dict()
    edit = [{"key": "questions.0.answer", "text": "At Contoso Labs I would build REST APIs."}]
    new, problem = ip.apply_parts(prep, edit, TWO_JOBS, company="Contoso Labs")
    assert problem == "" and new["checks"] == []
    blind, _ = ip.apply_parts(prep, edit, TWO_JOBS)
    assert any("at Fabrikam Labs" in c for c in blind["checks"]), "without the company the same edit is marked"


def test_saving_edited_parts_passes_the_job_s_company(isolate_data, monkeypatch):
    from jobhelper import api_core, config, store, ui_api
    from tests.test_claims import TWO_JOBS
    config.ensure_dirs()
    monkeypatch.setattr(api_core.CvSource, "text", lambda self: TWO_JOBS)
    store.save_jobs([store.new_job(id="a", title="Developer", company="Contoso Labs", status="interview")])
    api = ui_api.Api()
    prep = ip.Preparation.from_reply({"questions": [{"question": "Why us?", "answer": "A plain answer.", "kind": "about you", "audience": "hr"}]}).as_dict()
    api.editor.change("a", lambda jobs, j: j.update(interview_prep=prep), render=False)
    assert api.save_prep_parts("a", [{"key": "questions.0.answer", "text": "At Contoso Labs I would build REST APIs."}]) == {"ok": True, "to_check": 0}


PLACED_CV = """Mira Testova
Junior Developer
EXPERIENCE
Junior Developer – Kestrel Freight (2023 – present): built Django REST endpoints and wrote pytest suites.
KEY SKILLS
Python, Docker, Git
"""
_PLACED = {"summary": "s", "pitch": "I build web services in Python.",
           "questions": [{"kind": "technical", "question": "How do you work with others?", "why": "",
                          "answer": "In my current role I branch and review every change in Git."}]}
_FIXED = {"summary": "s", "pitch": "I build web services in Python.",
          "questions": [{"kind": "technical", "question": "How do you work with others?", "why": "",
                         "answer": "I know Git well and review changes with care."}]}


def test_a_skills_only_tool_placed_in_my_current_role_is_sent_back_once(isolate_data, monkeypatch):
    """#149: the sheet put a tool of the skills list "in my current role"; the model is told so once, and a fixed sheet
    keeps no check."""
    from jobhelper import llm
    prompts, replies = [], [_PLACED, _FIXED]
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: prompts.append(prompt) or replies.pop(0))
    prep = ip.generate({"title": "Python Developer", "company": "Contoso", "description": "Python."}, PLACED_CV)
    assert len(prompts) == 2 and "'Git' at Kestrel Freight" in prompts[1] and "'Git' at" not in prompts[0]
    assert prep["checks"] == []


def test_a_skills_only_tool_still_placed_after_the_retry_is_in_the_checks_in_your_words(isolate_data, monkeypatch):
    """#149: the saved check used the words the model is sent back with ("the CV does not name that work under that
    position"); the person reads the job window's words, and the model keeps its own."""
    from jobhelper import llm
    prompts = []
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: prompts.append(prompt) or dict(_PLACED))
    prep = ip.generate({"title": "Python Developer", "company": "Contoso", "description": "Python."}, PLACED_CV)
    assert [c for c in prep["checks"] if "'Git' at Kestrel Freight" in c] == [
        "The answer to \"How do you work with others?\" puts 'Git' at Kestrel Freight, where your CV does not show that "
        "work. Keep each piece of work with the job where you did it."]
    assert "puts 'Git' at Kestrel Freight, but the CV does not name that work under that position. Keep each piece of work " \
        "with the job where it was done." in prompts[1], "the model's feedback keeps its words"


def test_a_sheet_edit_that_places_work_wrongly_is_checked_in_your_words(isolate_data):
    """#149: the check after an edit of the sheet is the person's too, never the model's retry words."""
    prep = ip.Preparation.from_reply({"summary": "s", "questions": [{"kind": "technical", "question": "Why us?", "why": "",
                                                                    "answer": "A plain answer."}]}).as_dict()
    new, err = ip.apply_parts(prep, [{"key": "questions.0.answer", "text": "In my current role I branch and review every change in Git."}],
                              PLACED_CV, posting="Python.", company="Contoso")
    assert err == "" and [c for c in new["checks"] if "'Git' at Kestrel Freight" in c] == [
        "The answer to \"Why us?\" puts 'Git' at Kestrel Freight, where your CV does not show that work. Keep each piece of "
        "work with the job where you did it."]
    assert not [c for c in new["checks"] if "the candidate" in c or "the CV does not name" in c]


def test_a_question_asked_twice_of_one_listener_is_kept_once():
    """Issue #145: the sheet asked "Tell me about your last project" twice. Case, spaces and punctuation do not make it
    another question; the same words for the other listener do, since each listener's file answers it in its own way."""
    ask = lambda audience, question, answer: {"audience": audience, "kind": "about you", "question": question, "answer": answer}  # noqa: E731
    prep = ip.Preparation.from_reply({"questions": [
        ask("hr", "Tell me about your last project.", "I built a planner for delivery vans."),
        ask("hr", "Why Contoso?", "The work matches what I build."),
        ask("hr", "  tell me about YOUR last project? ", "A second answer to the same question."),
        ask("technical", "Tell me about your last project.", "A route planner in Python with a test suite.")]})
    assert [(q["audience"], q["question"], q["answer"]) for q in prep.questions] == [
        ("hr", "Tell me about your last project.", "I built a planner for delivery vans."),
        ("hr", "Why Contoso?", "The work matches what I build."),
        ("technical", "Tell me about your last project.", "A route planner in Python with a test suite.")]


def test_a_question_with_curly_quotes_or_other_end_punctuation_is_the_same_question():
    ask = lambda audience, question: {"audience": audience, "kind": "about you", "question": question, "answer": "I have an answer."}  # noqa: E731
    prep = ip.Preparation.from_reply({"questions": [
        ask("hr", 'Why do you want the "Contoso" role?'), ask("hr", "Why do you want the \u201cContoso\u201d role!"),
        ask("hr", "What is your plan?"), ask("hr", "What is your plan..."),
        ask("technical", "What is your plan?")]})
    assert [(q["audience"], q["question"]) for q in prep.questions] == [
        ("hr", 'Why do you want the "Contoso" role?'), ("hr", "What is your plan?"), ("technical", "What is your plan?")]


def _saved_with_a_repeated_question():
    saved = ip.Preparation.from_reply({"questions": [
        {"audience": "hr", "kind": "about you", "question": "Why Contoso?", "answer": "First answer."},
        {"audience": "hr", "kind": "about you", "question": "Why Fabrikam?", "answer": "Second answer."}]}).as_dict()
    saved["questions"][1]["question"] = "Why Contoso?"
    return saved


def test_old_saved_data_with_a_repeated_question_still_loads_whole():
    saved = _saved_with_a_repeated_question()
    assert [q["answer"] for q in ip.Preparation(saved).questions] == ["First answer.", "Second answer."]
    assert [t for k, t in ((p["key"], p["text"]) for p in ip.parts(saved)) if k in ("questions.0.answer", "questions.1.answer")] == [
        "First answer.", "Second answer."]


def test_editing_the_second_of_two_saved_equal_questions_edits_that_one():
    saved = _saved_with_a_repeated_question()
    new, problem = ip.apply_parts(saved, [{"key": "questions.1.answer", "text": "A better second answer."}])
    assert problem == "" and [q["answer"] for q in new["questions"]] == ["First answer.", "A better second answer."]


def test_c_cplusplus_and_csharp_are_three_questions():
    """C++ and C# lost their signs in the key and became the same question as C."""
    ask = lambda question: {"audience": "technical", "kind": "skills", "question": question, "answer": "Yes, in my CV project."}  # noqa: E731
    prep = ip.Preparation.from_reply({"questions": [ask("Do you know C?"), ask("Do you know C++?"), ask("Do you know C#?"),
                                                    ask("do you know c++ ?")]})
    assert [q["question"] for q in prep.questions] == ["Do you know C?", "Do you know C++?", "Do you know C#?"]


def test_the_skills_lines_are_asked_for_in_the_first_person_like_the_rest_of_your_voice(isolate_data, monkeypatch):
    """Issue #145: the skills list mixed "you" and "I": the prompt asked for "what you did" in one part and named no
    person in the other. The sheet holds the skills to the CV as your own voice, so both parts are in the first person."""
    from jobhelper import llm
    prompts = []
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: prompts.append(prompt) or dict(_FIXED))
    ip.generate({"title": "Python Developer", "company": "Contoso", "description": "Python."}, PLACED_CV)
    skills = prompts[0][prompts[0].index('- "skills":'):prompts[0].index('- "ask_hr" must include')]
    template = prompts[0][prompts[0].index('"skills": [{'):prompts[0].index('"concepts": [{')]
    assert "first person" in skills and '"I used it at' in skills
    assert template.count("first person") == 2 and "you did" not in template and "you can" not in template


def _skills(proof="", detail=""):
    skill = ip.Preparation.from_reply({"skills": [{"skill": "Python", "proof": proof, "detail": detail}]}).as_dict()["skills"][0]
    return skill["proof"], skill["detail"]


@pytest.mark.parametrize("said, kept", [
    ("You used pytest at Northwind Traders.", "I used pytest at Northwind Traders."),
    ("Your tests at Contoso ran in CI.", "My tests at Contoso ran in CI."),
    ("You are comfortable with Docker.", "I am comfortable with Docker."),
    ("You were the only tester.", "I was the only tester."),
    ("You've used it daily.", "I've used it daily."),
    ("You\u2019re able to explain fixtures.", "I\u2019m able to explain fixtures."),
    ("You wrote your own fixtures yourself.", "I wrote my own fixtures myself."),
    ("I used it at Contoso. You can explain the fixtures.", "I used it at Contoso. I can explain the fixtures."),
    ("It ran well! Your tests were fast? You kept them.", "It ran well! My tests were fast? I kept them."),
    ("You aren't sure about Kafka.", "I'm not sure about Kafka."),
    ("You weren't the only tester.", "I wasn't the only tester."),
    ("You aren\u2019t sure about Kafka.", "I\u2019m not sure about Kafka."),
    ("- You used pytest.", "- I used pytest."),
    ("\u2022 Your tests ran.", "\u2022 My tests ran."),
    ("\u201cYou used pytest.\u201d", "\u201cI used pytest.\u201d"),
    ("- You used pytest\n- You wrote tests", "- I used pytest\n- I wrote tests"),
    ("The CV shows I built a test suite at Contoso.", "My CV shows I built a test suite at Contoso."),
    ("The CV states that I used Docker.", "My CV states that I used Docker."),
    # hard negatives: "you" is the listener, the sentence is already first person
    ("I can show you the test suite.", "I can show you the test suite."),
    ("I can walk you through it.", "I can walk you through it."),
    ("I can help your team with it.", "I can help your team with it."),
    ("The CV parser I wrote reads PDFs.", "The CV parser I wrote reads PDFs."),
    ("I listed it in the CV.", "I listed it in the CV.")])
def test_a_skill_sentence_that_starts_with_you_is_said_in_the_first_person(said, kept):
    assert _skills(proof=said, detail=said) == (kept, kept)


def test_saved_skills_in_the_second_person_stay_as_they_were():
    saved = ip.Preparation.from_reply({"skills": [{"skill": "Python", "proof": "x", "detail": "y"}]}).as_dict()
    saved["skills"][0].update(proof="You used pytest.", detail="Your tests ran.")
    skill = ip.Preparation(saved).as_dict()["skills"][0]
    assert (skill["proof"], skill["detail"]) == ("You used pytest.", "Your tests ran.")
