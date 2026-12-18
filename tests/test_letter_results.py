"""#149 part 1: a result is backed only by a result about the same thing (D1), a size with no intensifier is a result (D2),
and a number word that counts people is a figure, also in the warnings after Save. Every test goes through the public
path: ImpactCheck.unbacked, claims.unbacked_figures, cover_letter.letter_warnings and cover_letter.LetterNotes."""
import pytest

from jobhelper import claims, cover_letter

# the folder is a temporary one: figure_sources reads the person's notes, which must never be the real ones
pytestmark = pytest.mark.usefixtures("isolate_data")

DEPOT_CV = """Maya Sample
Warehouse Coordinator
EXPERIENCE
Warehouse Coordinator – Northwind Traders, Brno (2021 – present): reduced order errors at the depot, kept the stock sheets and trained new pickers.
SKILLS
Excel, Barcode scanners, Forklift licence
"""


# ---- D1: the same thing -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("letter", [
    "I greatly reduced order errors on every shift.",
    "Order errors were greatly reduced by my checks.",
    "I significantly reduce order errors for each client.",
    "My new routine dramatically reducing order errors made the depot calmer.",
])
def test_a_result_about_the_thing_the_cv_names_is_backed_in_any_form(letter):
    assert claims.ImpactCheck(DEPOT_CV).unbacked(letter) == []


def test_the_same_result_word_about_another_thing_is_noted():
    check = claims.ImpactCheck(DEPOT_CV)
    assert check.unbacked("I massively reduced waiting times at the dock.") == ["massively reduced"]
    assert check.unbacked("I hugely reduced the packing costs.") == ["hugely reduced"]


def test_a_result_that_names_no_thing_is_backed_by_its_word_alone():
    check = claims.ImpactCheck("Warehouse Coordinator: made it easier for new pickers to find the shelves.")
    assert check.unbacked("My labels made it far easier.") == [], "the CV says 'made'"
    assert claims.ImpactCheck(DEPOT_CV).unbacked("My labels made it far easier.") == ["far easier"], "no source says 'made'"


def test_a_comparative_is_said_of_the_thing_before_it():
    cv = "Dispatcher: kept the radio room calmer during peak hours."
    check = claims.ImpactCheck(cv)
    assert check.unbacked("I changed the rota and the radio room got vastly calmer.") == [], "the same thing"
    assert check.unbacked("I changed the rota and the loading bay got vastly calmer.") == ["vastly calmer"], "another thing"


def test_a_role_word_is_backed_by_the_thing_it_is_for():
    cv = "Analyst: built the pricing sheet, a foundation for the quarterly reports."
    check = claims.ImpactCheck(cv)
    assert check.unbacked("The pricing sheet I built became the foundation for the quarterly reports.") == []
    assert check.unbacked("The pricing sheet I built became the foundation for the onboarding course.") == ["became the foundation"]


# ---- D2: a size is a result ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("letter, noted", [
    ("I saved hundreds of hours on the monthly payroll.", "hundreds of"),
    ("I supported dozens of clients every week.", "dozens of"),
    ("I handled thousands of orders in the peak season.", "thousands of"),
])
def test_a_size_with_no_intensifier_is_a_result(letter, noted):
    assert claims.ImpactCheck(DEPOT_CV).unbacked(letter) == [noted]


def test_a_size_is_backed_by_the_same_size_with_the_same_thing():
    check = claims.ImpactCheck("Clerk: processed hundreds of invoices a month.")
    assert check.unbacked("I handled hundreds of invoices for the finance team.") == []
    assert check.unbacked("I handled hundreds of complaints for the finance team.") == ["hundreds of"]


def test_a_size_is_backed_by_a_figure_big_enough_right_before_the_thing():
    assert claims.ImpactCheck("Clerk: booked about 300 invoices a month.").unbacked("I booked hundreds of invoices.") == []
    assert claims.ImpactCheck("Clerk: booked about 30 invoices a month.").unbacked("I booked hundreds of invoices.") == ["hundreds of"]
    assert claims.ImpactCheck("Clerk: served 90 clients a week.").unbacked("I served dozens of clients.") == []


def test_a_size_in_a_wish_or_said_of_their_work_is_not_noted():
    check = claims.ImpactCheck(DEPOT_CV)
    assert check.unbacked("I hope to save hundreds of hours for your team.") == [], "a wish"
    assert check.unbacked("Your depot handles thousands of orders each day.") == [], "theirs"


# ---- number words are figures -------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "I led a team of five engineers.",
    "I joined a team of five in the warehouse.",
    "I worked in a five-person team.",
    "I managed five senior engineers.",
])
def test_a_number_word_that_counts_people_is_a_figure_the_sources_must_give(text):
    assert claims.unbacked_figures(text, ("Maya Sample, Coordinator, 2021",), ()) == ["5"]
    assert claims.unbacked_figures(text, ("I worked with five people in 2021",), ()) == [], "the source gives it"


@pytest.mark.parametrize("text", [
    "The five of us shipped it.",
    "I can give two main reasons.",
    "I joined one team.",
    "We closed the books in Q4 and planned H2.",
])
def test_a_number_word_that_counts_nothing_is_no_figure(text):
    assert claims.unbacked_figures(text, ("Maya Sample, Coordinator, 2021",), ()) == []


# ---- the warnings after Save and the job's notes ------------------------------------------------------------------

def test_the_warnings_after_save_name_an_unbacked_figure():
    warnings = cover_letter.letter_warnings(["I joined a team of five at Northwind Traders and kept the stock sheets."],
                                            DEPOT_CV, "Contoso", "We hire a coordinator.")
    figure = [w for w in warnings if w.startswith("Paragraph 1:") and "figure 5" in w]
    assert len(figure) == 1, warnings


def test_the_warnings_stay_quiet_for_a_figure_the_cv_gives_or_the_posting_states():
    cv = DEPOT_CV + "I led a team of five pickers in 2022.\n"
    assert not [w for w in cover_letter.letter_warnings(["I led a team of five pickers at Northwind Traders."], cv, "Contoso", "")
                if "figure" in w], "the CV gives it"
    posting = "Join our warehouse team of 50 people."
    assert not [w for w in cover_letter.letter_warnings(["I would be glad to join your team of 50 at Contoso."], DEPOT_CV,
                                                        "Contoso", posting) if "figure" in w], "the posting's own figure, as a reference"


def test_the_postings_figure_never_backs_the_candidates_own_amount():
    posting = "We need seven years of warehouse experience."
    warnings = cover_letter.letter_warnings(["I bring seven years of warehouse experience."], DEPOT_CV, "Contoso", posting)
    assert [w for w in warnings if "figure 7" in w], warnings


def test_the_letter_notes_put_the_figure_and_the_result_on_the_job():
    paragraphs = ["I led a team of five at Northwind Traders. My new labels massively reduced waiting times at the dock."]
    job = {"company": "Contoso", "description": "We hire a coordinator.", "letter_impact": ["old"]}
    cover_letter.LetterNotes(job, paragraphs, DEPOT_CV).put_on(job)
    assert job["letter_figures"] == ["5"]
    assert job["letter_impact"] == ["massively reduced"]


def test_the_letter_notes_leave_no_note_for_a_backed_letter():
    job = {"company": "Contoso", "description": "", "letter_figures": ["9"], "letter_impact": ["old"]}
    cover_letter.LetterNotes(job, ["I greatly reduced order errors at Northwind Traders."], DEPOT_CV).put_on(job)
    assert "letter_figures" not in job and "letter_impact" not in job


# ---- tries to break the rules -------------------------------------------------------------------------------------

def test_a_line_listing_verbs_before_their_things_backs_each_result_with_its_own_thing():
    check = claims.ImpactCheck("Built the portal and the rota, reduced order errors")
    assert check.unbacked("I greatly reduced order errors.") == []
    assert check.unbacked("I greatly reduced the rota.") == ["greatly reduced"], "built, not reduced"
    assert check.unbacked("I greatly reduced portal outages.") == ["greatly reduced"]


def test_a_thing_listed_after_the_backed_verb_is_backed_too():
    check = claims.ImpactCheck("Built the portal, reduced order errors and the rota")
    assert check.unbacked("I greatly reduced the rota.") == []


def test_a_size_word_in_a_wish_or_a_hope_is_not_noted_though_the_same_words_said_as_done_are():
    check = claims.ImpactCheck("")
    assert check.unbacked("I would love to save hundreds of hours for your team.") == []
    assert check.unbacked("I hope I can help thousands of customers.") == []
    assert check.unbacked("I saved hundreds of hours for my team.") == ["hundreds of"]


# ---- a size or a result in a clause about someone else is not the candidate's ------------------------------------

@pytest.mark.parametrize("letter", [
    "The Analyst role at Contoso caught my attention because of the work itself: booking tools where accuracy and speed "
    "come first, running inside a platform that thousands of clinics rely on for their daily visits.",
    "My interest in Contoso grew because its platform serves millions of patients.",
    "I rebuilt the booking page, and thousands of clinics now use it.",
    "My team sits close to the front desk, where hundreds of guests check in every day.",
])
def test_a_size_said_of_someone_elses_work_is_not_noted(letter):
    assert claims.ImpactCheck(DEPOT_CV).unbacked(letter) == []


def test_a_result_in_a_clause_after_my_attention_is_not_the_candidates():
    letter = "The role caught my attention because the platform greatly improved booking times for clinics."
    assert claims.ImpactCheck(DEPOT_CV).unbacked(letter) == []


@pytest.mark.parametrize("letter, noted", [
    ("I saved hundreds of hours for my team.", "hundreds of"),
    ("My scripts handled thousands of orders a day.", "thousands of"),
    ("I served hundreds of guests every weekend.", "hundreds of"),
    ("I built a booking tool that saved hundreds of hours.", "hundreds of"),
    ("I rewrote the rota and greatly reduced waiting times.", "greatly reduced"),
])
def test_a_size_or_result_the_candidates_own_work_states_is_still_noted(letter, noted):
    assert claims.ImpactCheck(DEPOT_CV).unbacked(letter) == [noted]


# ---- fix round 1: a measure before the thing, verbs of one direction, the words right after a figure --------------

@pytest.mark.parametrize("letter", [
    "I greatly reduced the number of order errors.",
    "I significantly reduced the amount of order errors on the night shift.",
    "My checks dramatically reduced the rate of order errors.",
])
def test_a_measure_of_the_thing_is_read_through_to_the_thing(letter):
    """#149 fix round: "the number of order errors" was a result about "number", which the CV never names."""
    assert claims.ImpactCheck(DEPOT_CV).unbacked(letter) == []


def test_a_measure_of_another_thing_is_still_noted():
    assert claims.ImpactCheck(DEPOT_CV).unbacked("I greatly reduced the number of late trucks.") == ["greatly reduced"]


PACKING_CV = """Ola Sample
Shift Lead
EXPERIENCE
Shift Lead – Tailwind Packaging, Brno (2020 – present): cut packing costs by 15 % and increased picking speed with new trolleys.
"""


@pytest.mark.parametrize("letter", [
    "I greatly reduced packing costs.",
    "I significantly lowered our packing costs.",
    "My new routine greatly decreased packing costs.",
    "I markedly boosted picking speed.",
])
def test_a_result_verb_of_the_same_direction_about_the_same_thing_is_backed(letter):
    """#149 fix round: "cut packing costs" backs "greatly reduced packing costs" (D1: the same thing, the same way)."""
    assert claims.ImpactCheck(PACKING_CV).unbacked(letter) == []


@pytest.mark.parametrize("letter, noted", [
    ("I greatly increased packing costs.", "greatly increased"),          # the other direction
    ("I drastically cut picking speed.", "drastically cut"),
    ("I greatly reduced delivery delays.", "greatly reduced"),            # the same direction about another thing (D1)
    ("I significantly boosted staff morale.", "significantly boosted"),
])
def test_a_result_verb_of_the_other_direction_or_about_another_thing_is_noted(letter, noted):
    assert claims.ImpactCheck(PACKING_CV).unbacked(letter) == [noted]


def test_only_the_two_words_right_after_a_figure_are_counted():
    """#149 fix round: "250 parcels a shift" counted 250 shifts, so "hundreds of shifts" was backed."""
    check = claims.ImpactCheck("Depot Hand – Northwind Traders, Brno (2022 – present): packed about 250 parcels a shift.")
    assert check.unbacked("I packed hundreds of parcels at the depot.") == []
    assert check.unbacked("I covered hundreds of shifts at the depot.") == ["hundreds of"]
