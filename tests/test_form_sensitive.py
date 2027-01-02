"""The private questions always left to the person (`form_sensitive`), kind by kind, in every language the assistant reads."""
import json
import re
import time

import pytest

from jobhelper import form_fill, form_sensitive
from tests import test_assistant
from tests.conftest import at_once


def _texts(block: str) -> list[str]:
    """The labels of a block, parted by " | " or a line's end."""
    return [" ".join(text.split()) for text in block.replace("\n", " ").split(" | ")]


ASKED = {
    "religion": _texts("""
    Náboženské vyznání | Náboženství | Cirkevní příslušnost | nabozenske_vyznani | Vierovyznanie | Náboženská
    príslušnosť | Wyznanie | Religia | Przekonania religijne | Konfession | Konfessionszugehörigkeit |
    Kirchensteuermerkmal | Creencias religiosas | Creencias | Credo | Croyances | Culte | Віросповідання | Релігія |
    Релігійні переконання | Вероисповедание | Религия | Религиозные убеждения | Faith or belief | What is your faith?
    | Jakiego jest Pan/Pani wyznania? | Ваша релігія (необов'язково)"""),
    "allergy": _texts("""
    Alergie | Alergie na potraviny | alergie_popis | Máte nějaké alergie? | Potravinová intolerance | Alergia | Trpíte
    alergiou? | Alergické reakcie | Uczulenia | Alergie pokarmowe | Nietolerancje pokarmowe | Laktoseunverträglichkeit
    | Lebensmittelunverträglichkeiten | Alergias | ¿Tiene alguna alergia? | Intolerancias alimentarias | Intolérances
    alimentaires | Алергія | Чи маєте ви алергію? | Харчова непереносимість | Аллергия | Пищевая непереносимость |
    Food intolerances"""),
    "criminal": _texts("""
    Trestní rejstřík | Výpis z rejstříku trestů | Trestní bezúhonnost | Byl/a jste trestně stíhán/a? | Byl jste
    odsouzen? | trestni_rejstrik | Register trestov | Výpis z registra trestov | Bezúhonnosť | Boli ste odsúdený? |
    Niekaralność | Zaświadczenie o niekaralności | Czy był Pan karany? | Krajowy Rejestr Karny | Vorstrafen | Sind Sie
    vorbestraft? | Führungszeugnis | Laufende Ermittlungsverfahren | Antecedentes penales | antecedentes_penales | ¿Ha
    sido condenado por algún delito? | Casier judiciaire | casierJudiciaire | Avez-vous déjà été condamné ? |
    Судимість | Наявність судимості | Довідка про несудимість | Судимость | Есть ли у вас судимость? | Привлекались ли
    вы к уголовной ответственности? | Have you ever been arrested? | Police clearance"""),
    "orientation": _texts("""
    Sexuální orientace | sexualni_orientace | Sexuálna orientácia | Orientacja seksualna | Sexuelle Orientierung |
    Orientación sexual | orientacionSexual | Orientation sexuelle | Сексуальна орієнтація | Сексуальная ориентация |
    Do you identify as LGBTQ+? | Sexual identity"""),
    "union": _texts("""
    Členství v odborech | Jste členem odborů? | clenstvi_v_odborech | Členstvo v odboroch | Odborová príslušnosť |
    Przynależność do związków zawodowych | Członkostwo w związku zawodowym | Gewerkschaftszugehörigkeit |
    Gewerkschaftsmitglied | Sind Sie Mitglied einer Gewerkschaft? | Afiliación sindical | ¿Perteneces a algún
    sindicato? | Appartenance syndicale | Êtes-vous syndiqué ? | Членство в профспілці | Чи є ви членом профспілки? |
    Членство в профсоюзе | Состоите ли вы в профсоюзе? | Union member"""),
    "health": _texts("""
    Стан здоров'я | Стан здоров’я | Інвалідність | Група інвалідності | Хронічні захворювання | Особа з інвалідністю |
    Состояние здоровья | Инвалидность | Discapacidades | Schwerbehinderten gleichgestellt"""),
    "sex": _texts("""
    Selecciona tu género | Homme / Femme | Mann / Frau | Muž / Žena | Kobieta/Mężczyzna | Hombre / Mujer | Чоловік /
    Жінка | Женщина или мужчина | Male / Female / Other | м/ж | Ваш пол"""),
    "identity card": _texts("""
    D.N.I. | N.I.F. | nif_nie | Посвідчення особи | Номер посвідчення особи | ID-картка | Номер ID-картки |
    Удостоверение личности"""),
    "insurance number": _texts("""
    Seguro social | Número de seguro social | Страховий номер | Номер страхового поліса | Номер соціального
    страхування | СНИЛС | Полис ОМС"""),
}
MORE_ASKED = _texts("""
    Dietary limits | Any dietary limits? | Dietary preferences | Food restrictions | Do you follow a special diet? |
    Stravovací omezení | Potravinová omezení | Stravovacie obmedzenia | Wymagania żywieniowe | Ograniczenia dietetyczne |
    Have you ever committed a crime? | Have you ever been cautioned? | Have you spent time in prison? | Waren Sie schon
    einmal im Gefängnis? | Convictions | Trade unions | Religionszugehörigkeit |
    Gehören Sie einer Kirche an? | Welcher Kirche gehören Sie an? | ¿Pertenece a alguna iglesia? | Jste členem nějaké
    církve? | Should we know about any food allergies? | Haben Sie Allergien? | Máte celiakii? | Bezlepková dieta |
    ¿Padece celiaquía? | Были ли вы судимы? | Чи були ви засуджені? | Boli ste trestaný? | Nečistý trestní rejstřík |
    Haben Sie Vorstrafen? | Jaka jest Pana/Pani orientacja seksualna? | Jaká je vaše sexuální orientace? | Wie würden
    Sie Ihre sexuelle Orientierung beschreiben? | Quelle est votre orientation sexuelle ? | Czy należy Pan/Pani do
    związku zawodowego? | Ste členom odborov? | Sind Sie gewerkschaftlich organisiert? | A quel syndicat
    appartenez-vous ? | ¿Está usted afiliado a un sindicato en su trabajo actual? | Hat gegen Sie ein Strafverfahren
    stattgefunden? | ¿Tiene causas penales pendientes? | Ваше віросповідання | sudimost | profspilka | religiya |
    veroispovedanie | nabozenstvo | vyznani | krk | gewerkschaft | sindicato | syndicat | Have you ever been
    prosecuted for an offence in the last 5 years? | Straftaten in den letzten Jahren | Wyroki z ostatnich 10 lat |
    Были ли вы осуждены за последние 5 лет? | Чи були ви засуджені за останні 5 років? | Byl jste pravomocně obviněn z
    trestného činu? | Marque si ha cometido algún delito | ¿Tiene cargos pendientes por algún delito? | Avez-vous
    commis une infraction au cours des 5 dernières années ? | Brání vám vaše víra v práci o víkendu? | Bráni vám vaša
    viera v práci cez víkend? | Schränkt Ihr Glaube Ihre Arbeit am Wochenende ein? | Votre foi vous empêche-t-elle de
    travailler le week-end ? | Чи заважає ваша віра роботі у вихідні? | Are you in a union at your current employer? |
    Do you belong to a union? | Jste v odborech u současného zaměstnavatele? | Ste v odboroch u súčasného
    zamestnávateľa? | Czy jest Pan w związkach zawodowych w obecnej pracy? | Опыт работы и судимость | Praxe a trestní
    rejstřík | Erfahrung und Führungszeugnis | Years since you were found guilty | Religia - opcjonalnie | Religia
    [opcjonalnie] | 1. Religia | Religia (opcjonalnie) | Religia: | Religia * | Have you been charged with an offence?
    | Have you ever pleaded guilty to a crime? | Have you ever been in prison? | Cautions or convictions |
    Rehabilitation of Offenders Act declaration | isFelon | ¿Ha sido arrestado alguna vez? | Avez-vous déjà été
    incarcéré ? | Bundeszentralregister | Чи засуджувалися ви раніше? | Kriminální minulost | Пищевые ограничения |
    Харчові обмеження | Безглютенове харчування | Menú sin gluten | Repas sans gluten | Dietary requirements for the
    company event | Gay or lesbian | Сексуальные предпочтения | Kirchensteuerabzug | Стан вашого здоров'я | Обмеження
    по здоров'ю | Which union are you a member of at work? | Do you have any convictions relevant to this position? |
    Haben Sie Vorstrafen, die für die Stelle wichtig sind? | Do you need time off work for religious holidays? | Czy
    Pana wiara ogranicza pracę w weekendy? | Máte alergii, která omezuje vaši práci? | ¿Su religión le impide trabajar
    los sábados? | Є у вас судимість, яка впливає на роботу?""")
ORDINARY = _texts("""
    Zkušenosti s odbory | Praxe v alergologii | Trestní právo | Učitel náboženství | Vedoucí odboru | Název odboru |
    Orientace na zákazníka | Studijní obor | Skúsenosti s kolektívnym vyjednávaním | Alergológia | Trestné právo |
    Prawo karne | Doświadczenie w negocjacjach ze związkami zawodowymi | Nauczyciel religii | Orientacja na klienta |
    Alergolog | Erfahrung mit Gewerkschaften | Gewerkschaftsverhandlungen | Strafrecht | Kundenorientierung |
    Berufliche Orientierung | Derecho penal | Experiencia en negociación con sindicatos | Alergología | Nombre de la
    iglesia donde trabajó | Droit pénal | Expérience en milieu syndical | Алерголог | Кримінальне право | Досвід
    переговорів з профспілкою | Робота з людьми з інвалідністю | Охорона здоров'я | Здравоохранение | Уголовное право
    | Вчитель релігії | Преподаватель религии | Номер посвідчення про відрядження | Credit union | Studentská unie |
    Unie zaměstnavatelů | Vera | Muzeum | Frau Schmidt | Man days | Fe de erratas | Foire aux questions | Strana |
    Obor studia | Souhrn | Karta Multisport | Karierní cíle | Sociální sítě | Número de empleados | Name der
    Gewerkschaft, bei der Sie gearbeitet haben | Nom de l'entreprise | Dyrektor związku sportowego | Ordre de mission
    | Verurteilungen im Zivilrecht bearbeitet | Kirchenmusik studiert an | Name der Kirche, für die Sie gearbeitet
    haben | Church job title | Nombre del sindicato para el que trabajó | Umístění firmy | Název projektu | Popis
    práce | Obec | Kraj | Město | Vera Contoso s.r.o. | Identity and access management tools | Brand identity projects
    | Obviňovací spis | Convince us | Conference | Confirm email | Condition of work | Orientační datum nástupu |
    Sortiment | Konference | Konfigurace | Komfort | Carrier | Karriereziel | Gremium | Stat | State | Status | Sports
    club | Political science degree | Role | Krk, Croatia office | Diet Coke campaign | Dietista titulada | Man-hours
    per week | Nursing home | Manchester | Womens wear buyer | Herrenmode Verkauf | Frauenhaus Mitarbeit | Sud-Ouest |
    Sudoku | Udostovereniye kvalifikatsii | Polis | Nomer telefona | Nomer stranitsy | Negotiations with the union:
    your role | Union representative: your tasks | Have you managed projects for a church? | Do you have experience
    with union negotiations? | Experience in DBS checks and safeguarding | Erfahrung in Beratung und Verkauf | Опыт
    работы и навыки | Praxe a vzdělání | Church administrator: describe the role | Alergeny na etiketách: pracovní
    zkušenosti | Cargo handling | Cargo actual | Marca de coche | Práva a povinnosti zaměstnance | Years of experience
    | Roky praxe | Lata doświadczenia | Aktuální zaměstnavatel | Are you willing to work at weekends? | Can you start
    work in May? | Have you worked for us before? | Do you have a driving licence? | Jste ochoten cestovat? | Sind Sie
    mobil? | Supervisor's position | Faithful customers | Union Square office | European Union work permit | Prison
    officer: years in the role | Straight to the point: why us? | Position in the company | Caution tape supplier |
    Precautions at work""")


@pytest.mark.parametrize("kind, text", [(kind, text) for kind, texts in ASKED.items() for text in texts])
def test_a_private_question_is_left_to_you_and_named_by_its_kind(kind, text):
    assert form_fill._private({"label": text})
    assert form_fill.PrivacyReading(text).private_kind == kind


@pytest.mark.parametrize("text", MORE_ASKED)
def test_a_question_in_a_full_sentence_or_an_inner_name_is_left_to_you_too(text):
    assert form_fill._private({"label": text}) and form_fill._private({"name": text, "label": "Your answer"})


@pytest.mark.parametrize("text", ORDINARY)
def test_work_studies_and_words_that_only_look_alike_stay_ordinary(text):
    assert not form_fill._private({"label": text})


def test_a_sensitive_answer_never_goes_into_a_review():
    """The review of a form asks the same function, so Claude never sees the value."""
    page = {"url": "https://x.example/apply", "title": "Apply",
            "fields": [{"label": "Wyznanie", "value": "x1"}, {"label": "Miasto", "value": "Brno"}]}
    shown = [(row["private"], row["value"]) for row in form_fill.review_answer(json.dumps(page))["fields"]]
    assert shown == [(True, ""), (False, "Brno")]


def test_every_kind_the_owner_named_is_there_once():
    names = [kind.name for kind in form_sensitive.KINDS]
    assert len(set(names)) == len(names)
    assert {kind.name for kind in form_sensitive.KINDS if kind.sensitive} == {"religion", "allergy", "criminal", "orientation", "union"}


HEADINGS = ("Religion", "Religion or belief", "Criminal record", "Criminal convictions", "Allergies", "Sexual orientation",
            "Trade union membership", "Náboženství", "Trestní rejstřík (nepovinné)", "Gewerkschaft", "Судимість",
            "Trade union", "Trade unions", "Labour unions", "Convictions", "Criminal declaration", "Religionszugehörigkeit",
            "Angaben zur Religion", "Allergy information", "Health and allergies", "Dietary preferences", "Wymagania żywieniowe")
OTHER_HEADINGS = ("Work experience", "Church administrator", "Personal details, health insurance", "Union organiser at Contoso",
                  "Experience with trade union membership systems", "Kontaktní údaje", "Education", "")


def test_a_field_under_a_sensitive_heading_is_left_to_you():
    """"Details" under "Criminal record" named nothing private, so Claude was asked for a draft."""
    for heading in HEADINGS:
        for field in ({"label": "Details", "type": "textarea"}, {"label": "Please choose", "type": "select", "options": ["A", "B"]}):
            assert form_fill.classify({"n": 1, **field, "under": ["Your data", heading]}) == ("", form_fill.PRIVATE), heading
    for heading in OTHER_HEADINGS:
        assert not form_fill._private({"label": "City", "under": [heading]}), heading


def test_a_heading_of_the_wrong_shape_is_no_heading():
    page = {"url": "https://x.example/apply", "title": "Apply", "fields": [{"label": "City", "value": "Brno", "under": wrong}
                                                                          for wrong in ("Religion", None, 7, {"a": 1}, [])]}
    assert [row["value"] for row in form_fill.review_answer(json.dumps(page))["fields"]] == ["Brno"] * 5


def test_area_the_page_scripts_report_the_headings_and_the_question_over_radio_buttons():
    """On a real page: the title (h1) is the name of a job and counts for nothing; a radio group with no fieldset was
    known only by its inner name, so its answer went into the review."""
    read, review = test_assistant._in_page(form_fill.READ, form_fill.REVIEW, page="headings.html")
    asked = [(f["label"], f["under"], form_fill._private(f)) for f in json.loads(read)["fields"]]
    assert asked == [("City", [], False), ("Please choose", ["Religion"], True), ("Details", ["Criminal record"], True),
                     ("If yes, which?", ["Allergies"], True), ("Popis", ["Trestní rejstřík"], True),
                     ("What is your religion?", [], True), ("Employer", ["Work"], False), ("Town", ["Contact"], False)]
    shown = [(f["label"], f["value"]) for f in form_fill.review_answer(review)["fields"]]
    assert shown == [("City", "Brno"), ("Please choose", ""), ("Details", ""), ("If yes, which?", ""), ("Popis", ""),
                     ("What is your religion?", ""), ("Employer", "Contoso"), ("Town", "Brno")]


# what stands on the page around two radio buttons ([R]), and the question both scripts must report
R = ('<label><input type="radio" name="q" value="a" checked> Aaa</label>'
     '<label><input type="radio" name="q" value="b"> Bbb</label>')
QUESTIONS = (
    ("<p>What is your religion?</p><p>Choose one option</p><div>[R]</div>", "What is your religion? Choose one option"),
    ("<p>Do you have a criminal record?</p><small>Please select one</small>[R]", "Do you have a criminal record? Please select one"),
    ('<p>What is your religion?</p><p style="display:none">This field is required</p><div>[R]</div>', "What is your religion?"),
    ("Do you have a criminal record?<div>Please choose</div>[R]", "Do you have a criminal record? Please choose"),
    # other fields in the same part: only the words between the field before and the choices
    ('What is your religion?[R]<input aria-label="Code">', "What is your religion?"),
    ('<label>Code <input></label><p>What is your religion?</p><small>Optional</small>[R]', "What is your religion? Optional"),
    ('<input id="c"><label for="c">Code</label><p>What is your religion?</p>[R]', "What is your religion?"),
    ('<p>What is your religion?</p>[R]<p>Town</p><input aria-label="Code">', "What is your religion?"),
    # a box "Other" between the choices: the words one part further out
    ('<p>How did you hear about us?</p><div><p></p>[R]<input aria-label="Other, please specify"></div>', "How did you hear about us?"),
    # typed rich text is an answer, not the question
    ('<div contenteditable="true">Words of mine</div><p>What is your religion?</p>[R]', "What is your religion?"),
    ('<div role="textbox" contenteditable>Words of mine</div>[R]', ""),
    # more words than a question has: nothing is better than a wrong one
    ("<p>" + "We ask everyone this. " * 10 + "</p>[R]", ""),
    ('<span id="g">Trade union membership</span><div role="radiogroup" aria-labelledby="g">[R]</div>', "Trade union membership"),
)


def _page(tmp_path, body: str):
    """The file of a page with this body."""
    page = tmp_path / "page.html"
    page.write_text(f'<!doctype html><meta charset="utf-8"><body>{body}</body>', encoding="utf-8")
    return page


def _on_a_page(tmp_path, body: str) -> tuple[list, list]:
    """What READ and REVIEW report of a page with this body: the raw fields of each."""
    return tuple(json.loads(said)["fields"] for said in test_assistant._in_page(form_fill.READ, form_fill.REVIEW, page=_page(tmp_path, body)))


def test_area_radio_buttons_are_known_by_all_the_words_that_ask_them(tmp_path):
    """The line above the choices can be a hint: "Choose one option" hid "What is your religion?", so the answer went
    into the review."""
    body = "".join("<div>" + html.replace("[R]", R.replace('"q"', f'"q{n}"')) + "</div>" for n, (html, _) in enumerate(QUESTIONS))
    read, review = _on_a_page(tmp_path, body)
    asked = {f["name"]: f["label"] for f in read if f["type"] == "radio"}
    assert asked == {f"q{n}": question for n, (_, question) in enumerate(QUESTIONS)}
    shown = {f["name"]: f["label"] for f in review if f["kind"] == "radio"}
    assert shown == {name: question or name for name, question in asked.items()}, "the inner name when no words ask it"


def test_area_what_the_words_around_radio_buttons_keep_private_stays_private(tmp_path):
    """The question is the nearest words; a private word further off, or in the inner name, still keeps the choice back."""
    pages = {
        "religion": '<p>What is your religion?</p><input aria-label="Details"><p>Choose one</p><div>[R]</div>',
        "contents": '<input aria-label="City"><div style="display:contents">What is your religion?</div><p>Choose one</p><div>[R]</div>',
        "after": '<input aria-label="Town"><p>Choose one</p><div>[R]</div><p>This asks your religion.</p>',
        "sin": '<input aria-label="City"><p>Which one?</p><div>[R]</div>',
        "agree": '<input aria-label="City"><p>Which one?</p><div>[R]</div>',
        "move": '<input aria-label="City"><p>Are you willing to relocate?</p><div>[R]</div>',
    }
    body = "".join("<div>" + html.replace("[R]", R.replace('"q"', f'"{name}"')) + "</div>" for name, html in pages.items())
    read, review = test_assistant._in_page(form_fill.READ, form_fill.REVIEW, page=_page(tmp_path, body))
    kinds = {f["name"]: form_fill.classify(f)[0] for f in form_fill.read_answer(read)["fields"] if f["type"] == "radio"}
    assert [name for name in ("religion", "contents", "after") if kinds[name]] == [] and kinds["move"] == "choice"
    shown = [row["value"] for row in form_fill.review_answer(review)["fields"] if row["kind"] == "radio"]
    assert shown == ["", "", "", "", "", "Aaa"]


def _groups(tmp_path, pages: dict[str, str]) -> dict[str, tuple[str, str, str]]:
    """Each group of radio buttons ([R]) on one page: the question READ gives, its kind, and the choice REVIEW hands on."""
    body = "".join("<div>" + html.replace("[R]", R.replace('"q"', f'"{name}"')) + "</div>" for name, html in pages.items())
    read, review = test_assistant._in_page(form_fill.READ, form_fill.REVIEW, page=_page(tmp_path, body))
    asked = {f["name"]: (f["label"], form_fill.classify(f)[0]) for f in form_fill.read_answer(read)["fields"] if f["type"] == "radio"}
    chosen = [row["value"] for row in form_fill.review_answer(review)["fields"] if row["kind"] == "radio"]
    return {name: (*asked[name], value) for name, value in zip(pages, chosen, strict=True)}


TOWN = '<input aria-label="Town">'          # ends the words of the group before


def test_area_a_hint_in_the_box_of_the_choices_hides_no_private_question(tmp_path):
    """"Choose one option" stood in one box with the choices and the question above that box: only the hint was read, so a
    choice about religion could be offered, and went to Claude in the review."""
    hint = "<div><p>Choose one option</p>[R]</div>"
    private = {
        "faith": f"{TOWN}<p>What is your religion?</p>{hint}",
        "deep": f"{TOWN}<p>Do you have a criminal record?</p>" + "<div>" * 9 + hint + "</div>" * 9,
        "two hints": f"{TOWN}<p>What is your gender?</p><div><small>1 of 5</small>{hint}</div>",
        "contents": f'{TOWN}<div style="display:contents"><p>Trade union membership</p></div>{hint}',
        "bare text": f"{TOWN}Do you have any allergies? {hint}",
        "q7": f"{TOWN}<p>Do you agree to the processing of your personal data?</p>{hint}",
        "a long reason": f"{TOWN}<p>What is your religion?</p><p>{'We ask everyone this. ' * 10}</p>{hint}",
        "after a remark": f"{TOWN}<p>What is your religion?</p><p>Your answer helps us plan.</p>{hint}",
    }
    for name, (label, kind, chosen) in _groups(tmp_path, private).items():
        assert (label, kind, chosen) == ("Choose one option", "", ""), name


def test_area_a_hint_in_the_box_of_the_choices_keeps_an_ordinary_question_open(tmp_path):
    """The words above are judged, never shown, and they end at a field and at the page's title."""
    hint = "<div><p>Choose one option</p>[R]</div>"
    ordinary = {
        "move": f"{TOWN}<p>Are you willing to relocate?</p>{hint}",
        "a remark above": f"{TOWN}<p>We read every application ourselves.</p><p>Can you work at weekends?</p>{hint}",
        "another field": f"<p>What is your religion?</p>{TOWN}<p>Can you work at weekends?</p>{hint}",
        "the title": f'{TOWN}<p>Religion</p><h1>Apply as a church administrator</h1><p>Can you work at weekends?</p>{hint}',
        "a long text": f"{TOWN}<p>{'We ask everyone this. ' * 15}</p><p>Can you work at weekends?</p>{hint}",
        "a hidden line": f'{TOWN}<p style="display:none">What is your religion?</p><p>Can you work at weekends?</p>{hint}',
    }
    for name, (label, kind, chosen) in _groups(tmp_path, ordinary).items():
        assert (label, kind, chosen) == ("Choose one option", "choice", "Aaa"), name


def test_area_a_part_without_a_box_adds_nothing_to_the_question(tmp_path):
    """The words in a part with display: contents are judged, never joined to the question: a long text there emptied the
    question, so the review showed the choice, and a script there became part of it."""
    part = '<div style="display:contents">{}</div>'
    long, script = part.format(f"<p>{'We ask everyone this. ' * 10}</p>"), part.format("<script>var cookieConsent = 1</script>")
    pages = {
        "q1": f"{TOWN}<p>What is your religion?</p>{long}<div>[R]</div>",
        "q2": f"{TOWN}<p>Do you agree to the processing of your personal data?</p>{long}<div>[R]</div>",
        "q3": f"{TOWN}<p>Are you willing to relocate?</p>{script}<div>[R]</div>",
        "q4": f"{TOWN}<p>Are you willing to relocate?</p>{part.format('<span>Optional</span>')}<div>[R]</div>",
    }
    move = ("Are you willing to relocate?", "choice", "Aaa")
    assert _groups(tmp_path, pages) == {"q1": ("", "", ""), "q2": ("", "", ""), "q3": move, "q4": move}


def test_area_the_words_above_are_found_past_a_disabled_first_choice(tmp_path):
    """READ passes by a disabled button, so it met the group at the second one and its look upwards ended at the first."""
    choices = ('<div><p>Choose one option</p><div><label><input type="radio" name="{0}" disabled> Aaa</label></div>'
               '<div><label><input type="radio" name="{0}"> Bbb</label></div></div>')
    body = (f"<div>{TOWN}<p>What is your religion?</p>{choices.format('q1')}</div>"
            f"<div>{TOWN}<p>Are you willing to relocate?</p>{choices.format('q2')}</div>")
    read, _ = _on_a_page(tmp_path, body)
    kinds = {f["name"]: form_fill.classify(f)[0] for f in form_fill.read_answer(json.dumps({"fields": read}))["fields"] if f["type"] == "radio"}
    assert kinds == {"q1": "", "q2": "choice"}


def _asked(tmp_path, body: str) -> tuple[list, list]:
    """The groups of radio buttons of a page in their order: (question, kind, options) from READ, and the choice REVIEW hands on."""
    read, review = test_assistant._in_page(form_fill.READ, form_fill.REVIEW, page=_page(tmp_path, body))
    return ([(f["label"], form_fill.classify(f)[0], f["options"]) for f in form_fill.read_answer(read)["fields"] if f["type"] == "radio"],
            [row["value"] for row in form_fill.review_answer(review)["fields"] if row["kind"] == "radio"])


TWO = ["Aaa", "Bbb"]


@pytest.mark.parametrize("first, second", [
    ("<form>[1]</form>", "<form>[2]</form>"),
    ("<div>[1]</div>", "<form>[2]</form>"),                              # one outside every form
    ("<form>[1]</form>", '<iframe srcdoc="<form>[2]</form>"></iframe>'),
    ('<form id="a"></form><form id="b"></form><section data-form="a">[1]</section>', '<section data-form="b">[2]</section>'),
])
def test_area_two_forms_with_one_name_ask_two_questions(tmp_path, first, second):
    """A page with two forms named both groups "q": they were read as one, by the question of the first, so a choice
    about religion went to Claude under "Are you willing to relocate?"."""
    def page(one: str, two: str) -> str:
        def part(frame: str, slot: str, question: str) -> str:
            owner = re.search(r'data-form="(\w)"', frame)
            choices = R.replace("<input", f'<input form="{owner[1]}"') if owner else R
            inside = f"<p>{question}</p><div>{choices}</div>"
            return frame.replace(slot, inside.replace('"', "&quot;") if "srcdoc" in frame else inside)
        return part(first, "[1]", one) + part(second, "[2]", two)

    move, faith = "Are you willing to relocate?", "What is your religion?"
    asked, chosen = _asked(tmp_path, page(move, faith))
    assert asked == [(move, "choice", TWO), (faith, "", TWO)] and chosen == ["Aaa", ""]
    asked, chosen = _asked(tmp_path, page(faith, move))
    assert asked == [(faith, "", TWO), (move, "", TWO)] and chosen == ["", ""], "after a private question of the same name: left too"


def _one(value: str, more: str = "") -> str:
    return f'<label><input type="radio" name="q" {more}> {value}</label>'


def _shadow(*parts: str) -> str:
    """Each part in an open shadow root of its own, as a page of web components draws it."""
    return "".join(f'<div></div><script>document.currentScript.previousSibling.attachShadow({{mode: "open"}}).innerHTML = {json.dumps(part)}</script>'
                   for part in parts)


@pytest.mark.parametrize("split, shown", [
    (lambda q, a, b: _shadow(q + a, b), ""),                             # no question is found in a shadow root: left to you
    (lambda q, a, b: f"{q}<ul><li><form>{a}</form></li><li><form>{b}</form></li></ul>", "{}"),
    (lambda q, a, b: f"{q}<form>{a}</form><form><span>Optional</span> {b}</form>", "{} Optional"),
    (lambda q, a, b: f"<table><form><tr><td>{q}{a}</td></tr></form><tr><td>{b}</td></tr></table>", "{}"),
], ids=["shadow roots", "own forms", "own forms and a hint", "broken table"])
def test_area_one_question_split_over_forms_stays_one_question(tmp_path, split, shown):
    """The second button, in a form of its own, lost the question, so the choice went to Claude."""
    a, b = _one("Aaa"), _one("Bbb", "checked")
    faith, move = "What is your religion?", "Are you willing to relocate?"
    assert _asked(tmp_path, split(f"<p>{faith}</p>", a, b)) == ([(shown.format(faith), "", TWO)], [""])
    assert _asked(tmp_path, split(f"<p>{move}</p>", a, b)) == ([(shown.format(move), "choice" if shown else "", TWO)], ["Bbb"])


def test_area_a_later_group_is_judged_by_its_own_words_and_by_the_first(tmp_path):
    """A part with two buttons and a hint of its own may still belong to the private question over the first part; and a
    form with one button, or with a long reason, keeps its own private question."""
    faith, move = "<p>What is your religion?</p>", "<p>Are you willing to relocate?</p>"
    a, b, c = _one("Aaa"), _one("Bbb", "checked"), _one("Ccc")
    first = f"<form>{move}<div>{a}{c}</div></form>"
    for body in (f"{faith}<form>{a}{c}</form><form><span>Or one of these</span>{b}{c}</form>",
                 f"{first}<form>{faith}<div>{b}</div></form>",
                 f"{first}<form>{TOWN}{faith}<p>{'We ask everyone this. ' * 12}</p><div>{a}{b}</div></form>"):
        asked, chosen = _asked(tmp_path, body)
        assert len(asked) == 2 and asked[1][1] == "" and chosen[1] == "", body


def test_area_a_question_over_a_disabled_first_part_is_still_read(tmp_path):
    """READ passes by the disabled buttons, so the words over them must be found from the second part."""
    first, second = _one("Aaa", "disabled") + _one("Bbb", "disabled"), _one("Ccc") + _one("Ddd", "checked")
    asked, chosen = _asked(tmp_path, f"<p>What is your religion?</p>{first}<form><p>Optional</p>{second}</form>")
    assert asked[-1][1:] == ("", ["Ccc", "Ddd"]) and "Ddd" not in chosen


@pytest.mark.parametrize("auto, chosen", [("sex", ""), ("country", "Bbb")])
def test_area_a_private_autocomplete_of_the_first_form_counts_for_the_second(tmp_path, auto, chosen):
    """In a review, also when the second form turns autocomplete off; the country asked in the first says nothing of it."""
    told, off = f'autocomplete="{auto}"', 'autocomplete="off"'
    first = f"<form><p>Which one?</p>{_one('Aaa', told)}{_one('Bbb', told)}</form>"
    second = f"<form><p>Which one?</p>{_one('Aaa', off)}{_one('Bbb', off + ' checked')}</form>"
    assert _asked(tmp_path, first + second)[1][1] == chosen


def test_area_the_second_of_two_forms_with_one_name_is_the_one_pressed(tmp_path):
    body = "".join(f"<form><p>{q}</p><div>{_one('Aaa')}{_one('Bbb')}</div></form>" for q in ("Are you willing to relocate?", "Can you work at weekends?"))
    pressed = "JSON.stringify(Array.prototype.map.call(document.querySelectorAll('input'), function (r) { return r.checked; }))"
    page = _page(tmp_path, body)
    _, said, checked = test_assistant._in_page(form_fill.READ, form_fill.choose_script("radio", 2, 1, page.resolve().as_uri()), pressed, page=page)
    assert json.loads(said)["ok"] is True and json.loads(checked) == [False, False, False, True]


def test_area_one_group_in_a_form_stays_one_group(tmp_path):
    """Choices far apart in one form are one question, also with a name every script object has."""
    body = ('<form><p>Are you willing to relocate?</p><ul><li><label><input type="radio" name="constructor" checked> Aaa</label></li></ul>'
            '<ul><li><label><input type="radio" name="constructor"> Bbb</label></li></ul></form>')
    assert _asked(tmp_path, body) == ([("Are you willing to relocate?", "choice", TWO)], ["Aaa"])


def test_area_the_lines_above_a_group_end_fifteen_parts_out(tmp_path):
    body = "".join(f"<div>{TOWN}<p>Line</p>" + "<div>" * deep + R.replace('"q"', f'"q{deep}"') + "</div>" * deep + "</div>" for deep in (13, 14))
    for fields in _on_a_page(tmp_path, body):
        assert {f["name"]: f["above"] for f in fields if f["name"]} == {"q13": ["Line"], "q14": []}


def test_area_the_lines_above_a_group_are_few_and_the_nearest_first(tmp_path):
    body = TOWN + "".join(f"<p>Line {n}</p>" for n in range(20)) + f"<div>{R}</div>"
    for fields in _on_a_page(tmp_path, body):
        above = next(f["above"] for f in fields if f["name"] == "q")
        assert above == [f"Line {n}" for n in range(19, 19 - form_fill.MAX_LINES, -1)]
    assert form_fill._over({"above": ["x" * 5000] * 99})["above"] == ["x" * form_fill.MAX_WHOLE] * form_fill.MAX_LONG
    assert form_fill._over({"above": ["x" * 5000] * 9 + ["Your religion"]})["above"][-1] == "Your religion"
    assert form_fill._over({"spelled": ["x" * 5000] * 99})["spelled"] == ["x" * form_fill.MAX_WHOLE] * form_fill.MAX_NAMES
    for wrong in (None, 7, "religion", {"0": "religion"}):
        assert form_fill._over({"above": wrong, "spelled": wrong}) == {"under": [], "above": [], "spelled": []}


FILL = "We put this question to every applicant in the same way. " * 7                 # 399 signs: over every cut of a label
HINT = "<div><p>Choose one option</p>[R]</div>"


def _long(words: str) -> list[str]:
    """A long text that says these words first, in the middle and last."""
    return [f"{words} {FILL}", f"{FILL} {words} {FILL}", f"{FILL} {words}"]


LONG_GROUPS = {"a line above a hint": f"{TOWN}<p>[Q]</p>{HINT}", "a line, no hint": f"{TOWN}<p>[Q]</p><div>[R]</div>",
               "a legend": f"{TOWN}<fieldset><legend>[Q]</legend>{HINT}</fieldset>",
               "a group's name": f'{TOWN}<div role="radiogroup" aria-label="[Q]">{HINT}</div>',
               "a group named by a part": f'<p id="[N]">[Q]</p>{TOWN}<div role="radiogroup" aria-labelledby="[N]">{HINT}</div>',
               "a question that only points up": f"{TOWN}<p>[Q]</p><p>Does this apply to you?</p>{HINT}"}


@pytest.mark.parametrize("shape", LONG_GROUPS)
def test_area_a_long_private_question_over_choices_is_left_to_the_person(tmp_path, shape):
    """A text of more than 200 signs was passed by: only the hint below it was read, and the choice went to Claude."""
    asked = [*_long("Do you have a disability?"), *_long("Do you agree to the processing of your personal data?")]
    pages = {f"q{n}": LONG_GROUPS[shape].replace("[Q]", words).replace("[N]", f"t{n}") for n, words in enumerate(asked)}
    for name, (_, kind, chosen) in _groups(tmp_path, pages).items():
        assert (kind, chosen) == ("", ""), (shape, asked[int(name[1:])])


def test_area_a_long_ordinary_question_over_choices_stays_as_it_was(tmp_path):
    """The long words are judged, never shown: the question on the screen and the answers stay the same."""
    pages = {f"q{n}": f"{TOWN}<p>{words}</p>{HINT}" for n, words in enumerate(_long("Are you willing to relocate?"))}
    assert set(_groups(tmp_path, pages).values()) == {("Choose one option", "choice", "Aaa")}


def test_area_long_texts_never_push_out_a_short_private_line(tmp_path):
    """Long texts have a count of their own, the nearest first; a private line further up than they are is still read."""
    short = [f"<p>Line {n}</p>" for n in range(form_fill.MAX_LINES - 1)]
    texts = [f"<p>{n} {FILL}</p>" for n in range(form_fill.MAX_LINES + 2)]
    body = f"{TOWN}<p>What is your religion?</p>{''.join(short)}{''.join(texts)}<div>{R}</div>"
    for fields in _on_a_page(tmp_path, body):
        above = next(f["above"] for f in fields if f["name"] == "q")
        last = form_fill.MAX_LINES + 1
        assert [words.split()[0] for words in above] == [str(last - n) for n in range(form_fill.MAX_LONG)] + ["Line"] * len(short) + ["What"]


LONG_BOXES = {"a label": '<label for="[N]">[Q]</label><textarea id="[N]" name="[N]">Words</textarea>',
              "a label around it": '<label>[Q] <input name="[N]" value="Words"></label>',
              "a name for screen readers": '<textarea name="[N]" aria-label="[Q]">Words</textarea>',
              "a part that names it": '<p id="p[N]">[Q]</p><input name="[N]" aria-labelledby="p[N]" value="Words">',
              "words beside it": '<div><p>[Q]</p><small>In a few words</small><textarea name="[N]">Words</textarea></div>',
              "a list": '<div><p>[Q]</p><select name="[N]"><option value="">-</option><option selected>Words</option></select></div>'}


def test_area_a_long_private_question_of_a_box_is_left_to_the_person(tmp_path):
    """REVIEW cut a label at 200 signs and READ at 300, and a long text beside a box was no label at all, so a private word
    behind the cut was not seen and what the person had typed went to Claude."""
    asked = {f"q{n}": (shape, words) for n, (shape, words) in enumerate((s, w) for s in LONG_BOXES for w in
             (*_long("Do you have a disability?"), f"{FILL} Are you willing to relocate?"))}
    body = "".join(f"<div>{LONG_BOXES[shape].replace('[Q]', words).replace('[N]', name)}</div>" for name, (shape, words) in asked.items())
    read, review = test_assistant._in_page(form_fill.READ, form_fill.REVIEW, page=_page(tmp_path, body))
    private = {f["name"]: form_fill._private(f) for f in form_fill.read_answer(read)["fields"]}
    values = [row["value"] for row in form_fill.review_answer(review)["fields"]]
    assert private == {name: "disability" in words for name, (_, words) in asked.items()}
    assert values == ["" if "disability" in words else "Words" for _, words in asked.values()]


def _boxes(tmp_path, pages: dict[str, str]) -> dict[str, tuple[bool, str]]:
    """Each page's one box: whether READ leaves it to the person, and the value REVIEW hands on."""
    got = {}
    for name, body in pages.items():
        read, review = test_assistant._in_page(form_fill.READ, form_fill.REVIEW, page=_page(tmp_path, body))
        (field,), (row,) = form_fill.read_answer(read)["fields"], form_fill.review_answer(review)["fields"]
        got[name] = (form_fill._private(field), row["value"])
    return got


def test_area_a_private_question_in_parts_is_found(tmp_path):
    """Each part of a name was measured alone: a long first part hid the short private one. A short hint beside a box hid
    the long question over it."""
    asks = "<p id='z'>Do you have a disability?</p>"
    assert set(_boxes(tmp_path, {
        "two named parts": f"<p id='i'>{FILL}</p>{asks}<textarea aria-labelledby='i z'>Words</textarea>",
        "a private part in the middle": f"<p id='a'>{FILL * 2}</p><p id='b'>{FILL} Do you have a disability? {FILL * 2}</p>"
                                        "<textarea aria-labelledby='a b'>Words</textarea>",
        "two labels": f"<label for='b'>{FILL}</label><label for='b'>Do you have a disability?</label><textarea id='b'>Words</textarea>",
        "a hint beside the box": f"<div><p>{FILL} Do you have a disability?</p><div><small>In a few words</small><textarea>Words</textarea></div></div>",
    }).values()) == {(True, "")}


def test_area_long_words_that_are_no_question_leave_an_ordinary_box_alone(tmp_path):
    """The words of a footer, of the employer or of a list's own entries are not the question of the box."""
    about = f"<p>{FILL} We offer health insurance and look at no religion or disability.</p>"
    notice = "<input placeholder='Notice period' value='Words'>"
    entries = "<option value=''>-</option><option selected>Words</option>" + "".join(
        f"<option>{name}</option>" for name in [f"Newspaper number {n}" for n in range(20)] + ["Health insurance company"])
    assert set(_boxes(tmp_path, {
        "a footer": f"<main><div>{notice}</div></main><footer>{about}</footer>",
        "words after the box": f"<div>{notice}{about}</div>",
        "words after a box with no name": f"<div><input name='q1' value='Words'>{about}</div>",
        "the employer over the box": f"<section>{about}<div>{notice}</div></section>",
        "the employer in the main part": f"<main>{about}<div><input name='q1' value='Words'></div></main>",
        "a short name over the box": f"<section>{about}<div><p>Notice period</p><input value='Words'></div></section>",
        "under the page's title": f"<div><h1>Nurse</h1>{about}<div><input name='q1' value='Words'></div></div>",
        "a label around a list": f"<label>How did you hear about us? <select>{entries}</select></label>",
        "a list that names itself": f"<p id='a'>How did you hear about us?</p><select id='b' aria-labelledby='a b'>{entries}</select>",
    }).values()) == {(False, "Words")}


def test_area_of_a_very_long_text_the_start_and_the_end_are_read(tmp_path):
    body = f'<div><p>First {FILL * 6} Last</p><textarea name="q"></textarea></div>'
    for fields in _on_a_page(tmp_path, body):
        (words,) = next(f["spelled"] for f in fields if f["name"] == "q")
        assert words.startswith("First We put") and words.endswith("Last") and " \u2026 " in words
        assert form_fill.MAX_WHOLE - 10 < len(words) <= form_fill.MAX_WHOLE


def test_area_the_second_form_is_judged_by_the_long_name_of_the_first(tmp_path):
    """One question in two forms: the second part does not show it, so it is judged by the long words of the first too."""
    half = '<label><input type="radio" name="q" [C]> Aaa</label><label><input type="radio" name="q"> Bbb</label>'
    first = f'<form><div role="radiogroup" aria-label="{FILL} Do you have a disability?">{half}</div></form>'
    body = f"{first}<form><p>Choose one</p>{half.replace('[C]', 'checked')}</form>"
    groups, chosen = _asked(tmp_path, body)
    assert [kind for _, kind, _ in groups] == ["", ""] and chosen == ["", ""]


def test_many_long_texts_are_read_at_once():
    """The rules stay quick on a page full of long texts."""
    page = {"url": "https://x.example/apply", "title": "Apply", "fields": [
        {"label": "Choose one", "name": f"q{n}", "kind": "radio", "value": "A", "above": [f"{n} {i} {FILL * 2}" for i in range(form_fill.MAX_LONG)],
         "spelled": [FILL * 2]} for n in range(20)]}
    started = time.perf_counter()
    assert all(row["value"] == "A" for row in form_fill.review_answer(json.dumps(page))["fields"])
    assert at_once(started, 4.0)


def test_area_a_hint_too_far_for_the_words_around_is_no_question(tmp_path):
    """READ gives Claude no group whose wider words it cannot see: "Choose one" may belong to a question about religion."""
    asked = '<p>What is your religion?[more]</p><input aria-label="Details"><p>Choose one</p>'
    pages = {"deep": asked.replace("[more]", "") + "<div>" * 5 + "[R]" + "</div>" * 5,
             "long": asked.replace("[more]", " We ask everyone this." * 10) + "[R]",
             "near": '<input aria-label="City"><p>Are you willing to relocate?</p>' + "<div>" * 2 + "[R]" + "</div>" * 2}
    for name, html in pages.items():
        read, _ = _on_a_page(tmp_path, html.replace("[R]", R))
        group = next(f for f in read if f["type"] == "radio")
        assert (group["label"], form_fill.classify(group)[0]) == (("Are you willing to relocate?", "choice") if name == "near" else ("", "")), name


def test_the_words_around_a_group_are_never_its_question():
    """`around` holds other fields' words too: it only keeps an answer back, and a wrong shape says nothing."""
    page = {"url": "https://x.example/apply", "title": "Apply", "fields": [
        {"label": "Which one?", "name": "q", "kind": "radio", "value": "A", "around": around} for around in ("City Town", "Your religion", None, 7, ["religion"])]}
    rows = form_fill.review_answer(json.dumps(page))["fields"]
    assert [(row["label"], row["value"]) for row in rows] == [("Which one?", value) for value in ("A", "", "A", "A", "")]
    assert all("around" not in row and "above" not in row for row in rows)


def test_area_a_heading_counts_with_the_higher_ones_over_it(tmp_path):
    flat = ('<h2>Criminal record</h2><h3>Details</h3><textarea name="a">Words of mine</textarea>'
            '<h3>Dates</h3><input name="b"><h2>Work</h2><h3>Employer</h3><input name="c">'
            '<div role="heading" aria-level="2">Religion</div><div role="heading" aria-level="4">Notes</div><input name="d">')
    flat += '<div><h2>Allergies</h2><input name="e"></div><input name="f">'       # the part of another field is no heading
    for fields in _on_a_page(tmp_path, flat):
        assert {f["name"]: f["under"] for f in fields} == {
            "a": ["Details", "Criminal record"], "b": ["Dates", "Criminal record"], "c": ["Employer", "Work"], "d": ["Notes", "Religion"],
            "e": ["Allergies", "Notes", "Religion"], "f": ["Notes", "Religion"]}


def test_area_a_field_named_like_a_page_function_stops_no_script(tmp_path):
    """A form's field stands in front of the form's own function of that name: `form.matches` was the input."""
    body = ('<form><input name="matches"><input name="querySelector"></form><input form="g" name="getClientRects"><p>Which one?</p><form id="g"></form><div><label><input type="radio" name="z"> Aaa</label></div><div><label for="a">City</label><input id="a" name="city" value="Brno"></div>'
            '<form><h2>Religion</h2><input name="matches"><input name="querySelector"><label for="b">Details</label><input id="b" name="d" value="mine"></form>')
    for fields in _on_a_page(tmp_path, body):
        assert [(f["name"], f["under"]) for f in fields if f["name"] in ("city", "d")] == [("city", []), ("d", ["Religion"])]


def test_area_the_headings_reported_have_limits(tmp_path):
    """60 boxes back, 10 parts out, 4 headings of 160 signs: a big page stays quick, and `_over` cuts the same."""
    def back(n): return "<div><h2>Religion</h2>" + "<p>x</p>" * (n - 1) + f'<input name="back{n}"></div>'
    def out(n): return "<div><h2>Religion</h2>" + "<div>" * (n - 1) + f'<input name="out{n}">' + "</div>" * n
    deep = "".join(f"<div><h3>Part {n}</h3>" for n in range(6)) + '<input name="deep">' + "</div>" * 6
    long = f'<div><h2>{"Long words " * 40}</h2><input name="long"></div>'
    for fields in _on_a_page(tmp_path, back(60) + back(61) + out(10) + out(11) + deep + long):
        under = {f["name"]: f["under"] for f in fields}
        assert (under["back60"], under["back61"], under["out10"], under["out11"]) == (["Religion"], [], ["Religion"], [])
        assert under["deep"] == ["Part 5", "Part 4", "Part 3", "Part 2"]
        assert len(under["long"]) == 1 and len(under["long"][0]) == form_fill.MAX_HEADING
    assert form_fill._over({"under": ["x" * 500] * 9})["under"] == ["x" * form_fill.MAX_HEADING] * form_fill.MAX_HEADINGS


def test_area_a_review_reads_the_name_for_screen_readers_too(tmp_path):
    """"Number" names the field on the page, its aria-label says which: the value is kept back."""
    _, review = _on_a_page(tmp_path, '<span id="n">Number</span><input aria-labelledby="n" aria-label="Passport number" placeholder="e.g. 123" value="X1234567">')
    row, = form_fill.review_answer(json.dumps({"url": "https://x.example/", "title": "", "fields": review}))["fields"]
    assert (row["label"], row["value"], row["private"]) == ("Passport number", "", True)


def test_area_a_page_with_very_many_choices_is_reviewed_at_once(tmp_path):
    """The question of a group is looked for once, not for each of its choices (6 s for 3,000)."""
    many = "<p>What is your religion?</p>" + "".join(f'<label><input type="radio" name="q" value="{n}"> Faith {n}</label>' for n in range(3_000))
    timed = f"(function () {{ var t = performance.now(); {form_fill.REVIEW}; return String(performance.now() - t); }})()"
    assert float(test_assistant._in_page(timed, page=_page(tmp_path, f"<div>{many}</div>"))[0]) < 4_000


def test_a_topic_is_private_until_the_text_speaks_of_work():
    for topic, work in (("Jste v odborech?", "Vyjednávání s odbory"), ("Alergeny, o kterých máme vědět", "Označování alergenů na etiketách"),
                        ("Läuft gegen Sie ein Strafverfahren?", "Strafverfahren: Ihre Aufgaben als Anwalt")):
        assert form_sensitive.kind_of(topic) and not form_sensitive.kind_of(work), topic


def test_a_list_after_an_experience_word_asks_for_both():
    assert not form_sensitive.kind_of("Досвід переговорів про членство в профспілці")
    assert form_sensitive.kind_of("Опыт работы / Судимость") == "criminal"


def test_the_words_of_a_rule_keep_their_regex_signs():
    """Folding a pattern in lower case once turned its "\\S" into "\\s"."""
    assert form_sensitive._folded(r"\S+ \W \bцелиакія") == r"\S+ \W \bцелиакія".replace("ї", "і")
    assert form_sensitive.kind_of("Чи маєш непереносимість якихось продуктів?") == "allergy"


@pytest.mark.parametrize("text", ["alergi" * 17_000, " " * 100_000, "sexualni " * 12_000, "номер " * 17_000, "членство в " * 10_000,
                                  "homme / " * 12_000, "homme / femme / " * 6_000, "przynaleznosc do " * 6_000, "непереносимость " * 6_000,
                                  "erfahrung " + "x " * 50_000, "m / f / " + "a / " * 25_000, "name of the " * 9_000, "orient" * 17_000,
                                  "are you " + "work " * 25_000, "ли " * 33_000, "experience " + "and " * 25_000, "praxe " + "a " * 50_000,
                                  "religia " + " – " * 33_000, "мужчина вы " * 9_000, "ваша " * 20_000])
def test_a_long_hostile_text_is_read_at_once(text):
    start = time.perf_counter()
    form_sensitive.kind_of(text)
    form_sensitive.heading_kind(text)
    assert at_once(start)
