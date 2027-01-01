"""The private questions of a form that are always left to the person, kind by kind, in every language the assistant
reads: religion, allergies, criminal record, sexual orientation, union membership; and what the older rule
(`form_fill._PRIVATE`) leaves open of health, sex, identity card and insurance number. `form_fill._private` asks it
beside its own rules, so it only adds private answers. A kind repeats a few words of the older rule on purpose ("criminal
record"): a heading over a group of fields is read by this module alone (`heading_kind`)."""
import re

from .textfmt import unmarked


def plain(text: str) -> str:
    """The text in lower case and without accents, the Polish "ł" as "l" (it has no accent to take out)."""
    return _folded(text.lower())


def _folded(text: str) -> str:
    """The same for the words of a rule, which are written as the language writes them ("релігійні" becomes "релігиині").
    Never in lower case: that would turn the regex "\\S" into "\\s"."""
    return unmarked(text).replace("ł", "l")


class PrivateKind:
    """One kind of private question: its name and its words. `words` name your own fact and count anywhere in a text, as
    whole words, but not inside "Experience with …" (`_ASKS_WORK`). `topic` is what the question is about, by the start of a word: a text with one is private too, unless
    it speaks of work, study or a product (`_WORK`: "Jste v odborech?", not "Vyjednávání s odbory"). `both` are two
    topics that count only together, in any order ("orientaceSexualni"). `whole` counts only as the whole text
    ("Religia"), for a word that also means something else. When in doubt the field stays empty: the safe side.
    A `sensitive` kind is the person's in every form (the owner's decision), whatever a field under such a heading is
    called ("Details" under "Criminal record")."""

    # "Your …" before a word that counts only alone
    _YOURS = r"(?:(?:your|vase|vas|twoja|twoje|pana ?/? ?pani|ihre?|sus?|tus?|votre|vos|ваша|ваше|ваш|ваші|ваши) )?"
    # a text that opens with what you know or did asks about your work: "Erfahrung mit Gewerkschaften"; so does the name of
    # a project, a study or a course. Only up to a list sign or an "and": "Опыт работы / Судимость" asks for both. The
    # Czech "a" is an "and" only after a Czech or Slovak word, and the Polish "i" is one, its "o" ("about") is not
    _ASKS_WORK = re.compile(_folded(
        r"^\W*(?:\w+ )?(?:(?:praxe|praxi|prax|zkušenosti?|skúsenosti?|znalosti?)\b(?:(?! a )[^/,;?])*"
        r"|(?:(?:experience|years|knowledge|skills?|erfahrung(?:en)?|berufserfahrung|kenntnisse|doświadczenie|znajomość|wiedza"
        r"|experiencia|años|conocimientos?|expérience|connaissances?|досвід|стаж|знання|навички|опыт|знания|знание|навыки)\b"
        r"|(?:name|title|název|názov|nazwa|tytuł|nombre|título|nom|titre|назва|название) (?:of |del? |du |des |der |the |ihres )*"
        r"(?:project|projekt|proyecto|projet|проєкт|проект|stud|badani|исследовани|досліджен|curso|course|cours|kurs|курс)\w*)"
        r"(?:(?! (?:and|since|und|y|et|i|oraz|і|та|и) )[^/,;?])*)"))

    # what a text about your work, your studies or a product says, by the start of a word, in every language read
    _WORK = re.compile(_folded(
        r"\b(?:work|job|position|role|employer|compan|project|client|customer|product|brand|campaign|course|degree|stud(?:y|ies"
        r"|ium|ia|en)"
        r"|subject|field of|teach|research|thesis|negotiat|bargain|consult|advis|represent(?:ed|ing)|law\b|lawyer|clinic|laborator|label"
        r"|manag|depart|software|database|develop|task|experien|skill|knowledge|describ|train"
        # Czech, Slovak and Polish
        r"|prác|prac|zaměstnavatel|zamestnávateľ|firm|společnost(?!i)|spoločnosť|projekt|klient|zákazní|produkt|výrob|kampa"
        r"|kurz|školen|škol"
        r"|obor|odbor\b|předmět|predmet|učitel|lektor|výzkum|výskum|diplomov|vyjednáv|jednán[ií]|kolektívn|kolektivn|poraden"
        r"|práv(?!omocn)|prawo(?!mocn)|prawa"
        r"|advok|klini|ambulan|laborat|značen|označ|etyk|pozic|pozíc|stanowisk|zkušen|skúsen|doświadcz|znalost|znajomo"
        r"|wiedz[aęy]\b|popi[sš]"
        r"|databáz|baz[ay]? danych|vývoj|tvorb|úloh|rozwój|rola\b|zadani"
        r"|opis|nauczyciel|kierunek|przedmiot|badani|negocja|rokowa|układ|radc|doradz|szkolen|zarządz|vedouc|vedúc|prax|výu[čk]"
        r"|výchov|kierowni|oddział|odděl"
        # German
        r"|arbeit|gearbeitet|bearbeit|aufgabe|datenbank|entwickl|beruf|stelle|unternehmen|projekt|kund|produkt|marke|kampagne"
        r"|kurs|studi|fach|lehr|forsch|verhandl|berat|recht\b|anwalt"
        r"|klinik|labor|kennzeich|erfahr|kenntnis|beschreib|schulung|leit|abteilung|t(?:ä|ae)tig"
        # Spanish and French
        r"|trabaj|base de dat|desarroll|función|puesto|cargo(?!s)|empresa|proyecto|cliente|producto|campaña|curso|carrera"
        r"|estudi|asignatura|docen|profesor|investigaci"
        r"|negocia|asesor|derecho|abogad|clínic|laborator|etiquet|experienc|conocimient|descri|formaci|departament|jefe|gesti"
        r"|travail|base de donn|développ|rôle|tâche|poste\b|emploi|entreprise|projet|produit|campagne|cours(?! des )|filière|étud"
        r"|matière|enseign|recherch|négoci|conseil|droit"
        r"|avocat|cliniqu|expérienc|connaiss|maîtris|décri|responsab|service"
        # Ukrainian and Russian
        r"|робот|баз[аиу] дан|створен|розроб|роль|завдан|посад|роботодав|компан|проєкт|проект|клієнт|продукт|бренд|курс"
        r"|спеціальн|навчан|предмет|вчител|викладач|досліджен|перегов"
        r"|консульт|право\b|права\b|адвокат|юрист|клінік|лаборатор|маркув|досвід|знанн|навич|опиш|тренінг|відділ|керівн"
        r"|работ|создани|разработ|задач|должност|работодат|клиент|специальн|обучен|учител|преподават|исследован|клиник|маркиров"
        r"|опыт|знани|навык|отдел|руковод"
        r"|преговор|працюва[вл]|работал|сертиф|виробництв|производств|certif|diplom|diplôme|chantier|science|volunteer|voluntariado"
        r"|tarea|волонт|обязанност|обов.язк)"))
    # a question to you ("Do you …?", "Jste …?", "Чи ви …?") can name your work and still ask for the private fact: "Are you in
    # a union at your current employer?". There these words say nothing; "negotiate" or "experience" still do
    _TO_YOU = re.compile(_folded(
        r"^\W*(?:are|waren|war|do|does|did|have|has|were|was|would|will|is|can|could|jste|ste|jsi|máte|máš|mal[ai]? ste|měl[ai]? jste"
        r"|byl\w*|bol\w*"
        r"|brání|bráni|je|ma|czy|sind|bist|haben|hast|hat|wurden?|läuft|gehören|schränkt|hindert|besteh\w+|ist|tiene\w*|ha|has|está\w*"
        r"|es|eres"
        r"|pertenece\w*|le impide|êtes|avez|as tu|es tu|faites|votre|est ce|чи|ви|вы|есть ли|були|были|имеете|маєте|состоите|є|является\w*"
        r"|мешает|привлекались|patríte|patříte|vedie|vede se|platíte|proszę|koľko|kolik|vos|ihre?|отметьте) |\bли\b"))
    _AT_WORK = re.compile(_folded(
        r"\b(?:works?|working|jobs?|positions?|roles?|employers?|compan(?:y|ies)|prác[iue]|práce|prácou|prac[aęyą]|pozic\w*|pozíc\w*"
        r"|stanowisk\w*"
        r"|zaměstnavatel\w*|zamestnávateľ\w*|pracodawc\w*|firm\w*|arbeit|arbeitgebers?|stelle|beruf|pracować|pracova[tť]|arbeiten"
        r"|працювати|работать|trabajo|trabajar|puesto|cargo|empresa"
        r"|travail|travailler|poste|emploi|entreprise|робот[иіуа]|роботою|посад\w*|роботодав\w*|компані\w*|работ[аеуы]|работой|должност\w*"
        r"|работодат\w*|компани\w*)\b"))
    # the person the field is about, after a word that counts alone ("vira_uchazece", "religiaKandydata")
    _OF_YOU = (r"(?: (?:del? |de la |du |des )?(?:applicant|uchaze[cč]\w*|uch[aá]dza[cč]\w*|kandidat\w*|kandyda[tc]\w*|candidat\w*"
               r"|bewerber\w*"
               r"|postulante|solicitante|aspirante|кандидат\w*|заявник\w*|соискател\w*|здобувач\w*|poshukach\w*|soiskatel\w*))?")

    # a number before a whole label and a note after it ("1. Religia", "Religia – opcjonalnie")
    _NUMBERED = r"(?:\d+ )?"
    _NOTE = (r"(?:[\s–,/]*(?:optional|if any|volitelné|nepovinné|dobrovolné|voliteľné|opcjonalnie|nieobowiązkowe|dobrowolnie|freiwillig"
             r"|opcional"
             r"|voluntario|facultatif|facultative|optionnel(?:le)?|необов.язково|за бажанням|необязательно|по желанию))?")

    def __init__(self, name: str, words: str, topic: str = "", both: tuple[str, str] | None = None, whole: str = "",
                 sensitive: bool = False) -> None:
        self.name, self.sensitive = name, sensitive
        self._words = re.compile(_folded(r"\b(?:" + words + r")\b"))
        self._topics = [[re.compile(_folded(word)) for word in group] for group in ((topic,), both) if group and all(group)]
        self._whole = re.compile(_folded(r"^[\s*¿]*" + self._NUMBERED + self._YOURS + "(?:" + whole + ")" + self._OF_YOU
                                            + self._NOTE + r"[\s*?]*$")) if whole else None

    def asked(self, text: str) -> bool:
        """Does this text (already `plain`, as words) ask for it?"""
        if self._whole and self._whole.match(text):
            return True
        if self._words.search(text):                # somewhere outside "Experience with …"
            return bool(self._words.search(self._ASKS_WORK.sub(" ", text)))
        if not any(all(word.search(text) for word in group) for group in self._topics):
            return False
        return not self._WORK.search(self._AT_WORK.sub(" ", text) if self._TO_YOU.search(text) else text)

    def heads(self, text: str) -> bool:
        """Is this the heading of such questions ("Criminal record")? Only for a sensitive kind, as "Personal details,
        health insurance" also stands over a name, and only by its own words: a topic alone is also the name of a job
        ("Church administrator")."""
        return self.sensitive and bool(self._whole and self._whole.match(text) or self._words.search(self._ASKS_WORK.sub(" ", text)))


def _pairs(men: str, women: str) -> str:
    """A list of the two sexes in either order ("Homme / Femme", "Frau oder Mann"), and a third choice after it."""
    joined = r"(?: (?:вы|ви))? ?(?:/|,|\|) ?(?:nebo |alebo )?|(?: (?:вы|ви))? (?:or|oder|ou|o|czy|nebo|alebo|lub|або|чи|или) "
    article = r"(?:une? |eine? |una? )?"
    return rf"(?:(?:{men})(?:{joined}){article}(?:{women})|(?:{women})(?:{joined}){article}(?:{men}))(?:(?:{joined})\w+)*"


KINDS = (
    PrivateKind(
        "religion",
        r"faith or belief|(?:your|what) (?:faith|beliefs?|religion)|church (?:membership|affiliation)"
        r"|religions? (?:or|and|&) (?:beliefs?|faith)|religious (?:beliefs?|affiliation|observances?|holidays?|practices?|denomination)"
        # your faith, whatever the rest of the question says: "Brání vám vaše víra v práci o víkendu?"
        r"|vaš(?:e|i|í|a|u|ej) (?:vír\w+|vier\w+|náboženství|náboženstvo|vyznání|vyznanie)"
        r"|(?:twoj\w+|pana|pani|państwa) (?:wiar\w+|religi\w+)|ihr(?:e[nrms]?)? (?:glauben?|religion|religiös\w+)"
        r"|(?:tu|su) (?:fe|religión)|(?:votre|ta) (?:foi|religion)|ваш\w* (?:вір[аіиу]|вер[аеуы]|релігі\w+|религи\w+)"
        # its holidays and prayers
        r"|(?:náboženské|cirkevné|církevní) (?:svátky|sviatky)|świ(?:ęta|ąt) religijn\w+|religiöse\w* feiertage?n?"
        r"|(?:fiestas|festividades) religiosas|fêtes religieuses|релігійн\w+ свят\w*|религиозн\w+ праздник\w*"
        r"|prayers? (?:times?|breaks?|rooms?)"
        # Czech and Slovak: "Náboženské vyznání", not "Náboženská výchova"
        r"|nábožensk(?:é|ého|á|ú|ej|ému) ?(?:vyznani[ea]?|přesvědčení|presvedčeni[ea]|příslušnosti?|príslušnosti?|víra|viera|cítění)"
        r"|(?:církevní|cirkevná) ?(?:příslušnost|príslušnosť)|příslušnost k církvi|príslušnosť k cirkvi|vierovyznani[ea]"
        r"|(?:jste|ste) (?:věřící|veriaci)"
        # Polish and German
        r"|religionszugeh(?:ö|oe)rigkeit|angaben zur (?:religion|konfession)|religious information"
        r"|wyznani[ea]|(?:przekonani[ae]|przynależność|poglądy|praktyki) ?(?:religijn\w+|wyznaniow\w+)|wyznawan\w+ (?:religi\w+|wiar\w+)"
        r"|konfession(?:s(?:zugeh(?:ö|oe)rigkeit|angeh(?:ö|oe)rigkeit|los))?|weltanschauung"
        r"|kirchen(?:zugeh(?:ö|oe)rigkeit|mitglied(?:schaft)?)"
        r"|glaubens(?:bekenntnis|richtung|gemeinschaft|zugeh(?:ö|oe)rigkeit|(?:ü|ue)berzeugung)"
        r"|kirchensteuer(?:merkmal|abzug|pflicht(?:ig)?)"
        # Spanish and French
        r"|creencias?|creyente|croyances?|croyante?|(?:appartenance|pratique) ?(?:confessionnelle|religieuse)|convictions? ?religieuses?"
        # Ukrainian and Russian
        r"|віросповідання|релігійн\w* (?:переконан|погляд|приналежн|належн)\w*|релігію (?:ви )?сповіду\w*|яку релігію|віруюч(?:ий|а)"
        r"|вероисповедани[ея]|религиозн\w* (?:убежден|взгляд|принадлежн)\w*|религию (?:вы )?исповеду\w*|какую религию|верующ(?:ий|ая)"
        r"|конфес(?:ійн|сиональн)\w* (?:приналежн|належн|принадлежн)\w*"
        # Ukrainian and Russian written in Latin letters, as a page's inner names are ("veroispovedanie")
        r"|vir[oy]spovidann\w*|veroispovedani\w*|reli[gh]i\w+ ?(?:perekonann|ubezhdeni|pryn?alezhn|prinadlezhn)\w*",
        topic=r"\b(?:church|faith\b|kirche\b|iglesia|église|církev|cirkev|církv|cirkv|nábožensk|náboženst|wierząc|religijn|wyznan|konfess"
              r"|konfesi|glaub|religieu|церкв|конфес|віруюч|верующ|релігі|религи)",
        whole=r"religions?|faith|beliefs?|náboženstv[íio]|vyznání|vyznanie|víra|viera|církev|cirkev|religia|wiara|glaube|bekenntnis"
              r"|kirchensteuer"
              r"|credo|culto|fe|confesión|confession|culte|foi|relihiia|religiya|релігія|віра|конфесія|религия|вера|конфессия",
        sensitive=True),
    PrivateKind(
        "allergy",
        # not "Alergologia", the line of work; the older rule has every word with "allerg"
        r"alergi(?:[aeiu]|as|ou|ami|ach|ím|iam|ám|c[oa]s?|ck\w+|czn\w+|k|ci)|uczuleni[ea]?|uczulon[ya]"
        r"|(?:any|your|food|known) allerg(?:y|ies)|allerg(?:y|ies) information|health (?:and|&) allergies"
        r"|dietary (?:requirements?|restrictions?|needs|limits?|limitations?|preferences?)|food (?:restrictions?|preferences?)"
        r"|special diets?|(?:stravovac|potravinov)\w+ (?:omezen|obmedzen)\w+"
        r"|(?:wymagania|ograniczenia|preferencje) (?:żywieniow|dietetyczn|pokarmow)\w+"
        r"|(?:food|dietary|lactose|gluten) intoleran(?:ce|ces|t)|intolerances? (?:alimentaires?|au)"
        r"|intolerancias? (?:alimentari[oa]s?|al?)"
        r"|intoleranc(?:e|i) ?(?:potravin|laktózy|lepku)|(?:potravinov[áéýou]+|laktózov[áéou]+) ?intoleranc(?:e|i|ia|ie|iu)"
        r"|nesnášenlivosti? (?:potravin|laktózy|lepku)|(?:potravinová|potravinové) ?(?:nesnášenlivosti?|neznášanlivosti?)"
        r"|neznášanlivosti? (?:potravín|laktózy|lepku)|nietolerancj[aei] ?(?:pokarmow\w+|laktozy|glutenu)"
        r"|(?:харчов|пищев)\w* непереносим\w*|непереносим\w* (?:\S+ ){0,2}(?:продукт|їжі|пищи|лактоз|глютен)\w*|alerhi\w+",
        topic=r"unvertr(?:ä|ae)glichkeit|\bбезглют|\bалл?ерг[іи]|\b(?:sin|sans) gluten|\b(?:пищев|харчов)\w* (?:ограничен|обмежен)"
              r"|\b(?:alergen|alérgen|алл?ерген|c(?:o)?eliac|coeliaque|cœliaque|celi[aá]k|z(?:ö|oe)liakie|целиак|целіак|intoleran"
              r"|nietoleran|непереносим|bezlepk|bezgluten|glutenfrei|glutenfree"
              r"|diet(?:ary|ní|ne|a|y)? (?:require|restrict|need|omezen|obmedzen|z powod)|ern(?:ä|ae)hrungseinschr|nahrungs"
              r"|(?:restriccion\w*|restrictions?|régime|dieta) (?:alimenta|dieté)"
              r"|(?:ограничени|обмеженн)\w* (?:в|у|по|щодо) (?:питани|харчуванн|пище|їж))",
        whole=r"allerg(?:y|ies|ien?)|intoleranc(?:e|es|ia|ias|ie|ja|je)|непереносимість|непереносимость|diet|dieta|dietary requirements?",
        sensitive=True),
    PrivateKind(
        "criminal",
        # the record, the sentence, the certificate; not the law as a subject ("Trestní právo", "Strafrecht")
        r"(?:is ?)?felon(?:y|ies|s)?|misdemeanou?rs?|been arrested|(?:found|pleaded|plead|pled) guilty|(?:been|time) (?:in|to) (?:prison|jail)"
        r"|commit(?:ted)? (?:an?|any) (?:crimes?|(?:criminal )?offen[cs]es?)|been cautioned"
        r"|(?:waren|sind|saßen) (?:sie|du) (?:\w+ ){0,3}im gef(?:ä|ae)ngnis"
        r"|charged with (?:an?|any)(?: criminal)? (?:offen[cs]e|crime)|criminal (?:records?|convictions?|history|offen[cs]es?|charges?"
        r"|background)"
        r"|(?:unspent|spent|previous|prior) convictions?|police cautions?|cautions? (?:or|and) (?:convictions?|reprimands?|warnings?)"
        r"|rehabilitation of offenders|pending (?:charges?|prosecutions?)|charges? pending"
        r"|police (?:record|clearance)"
        r"|dbs (?:check|certificate|number)"
        r"|trestní(?:ho|m|mu)? ?(?:rejstřík(?:u|em)?|bezúhonnosti?|minulosti?|stíhání|záznam[uy]?)|rejstřík(?:u|em)? ?trestů"
        r"|trestně stíhán[ay]?"
        r"|trestn(?:ý|ého|ej|á|ú|é) ?(?:register|registra|bezúhonnosť|bezúhonnosti|minulosť|stíhani[ea]|záznam)"
        r"|regist(?:er|ra|ri) ?trestov"
        r"|(?:záznam v|čistý|výpis z) rejstříku?|trestne stíhan[ýáí]|bezúhonnos(?:ti?|ť)|(?:bez|ne)?úhonn(?:ý|á|í)"
        r"|(?:ne)?trestan[ýá]?|(?:od)?souzen[ay]?|odsúden[ýáíe]"
        r"|(?:nie)?karalnoś(?:ć|ci)|(?:nie)?karan[ya]|skazan[ya]|tocz(?:y się|ące|ącego) ?postępowani[ea]"
        r"|postępowani[ea] ?karne (?:w toku|przeciwko)|rejestr(?:u|ze)? ?karn(?:y|ego|ym)"
        r"|vorstrafen?|vorbestraft|bundeszentralregister(?:auszug)?|f(?:ü|ue)hrungszeugnis(?:ses)?|strafregister(?:auszug)?"
        r"|leumundszeugnis|straffrei(?:heit)?"
        r"|verurteilt|(?:fr(?:ü|ue)here|strafrechtliche|gerichtliche|bisherige|rechtskr(?:ä|ae)ftige) verurteilung(?:en)?"
        r"|(?:laufende[sn]?|anh(?:ä|ae)ngige[sn]?|offene[sn]?) (?:straf|ermittlungs|gerichts)?verfahren"
        r"|(?:sido )?(?:arrestad|detenid)[oa] (?:alguna vez|por)|(?:sido|estado) (?:arrestad|detenid|encarcelad)[oa]|estado en prisión"
        r"|(?:tiene|tienes|posee|posees) antecedentes|antecedentes? ?(?:penales?|policiales?|judiciales?)|condenad[oa]"
        r"|condenas?(?: penal(?:es)?)?|(?:causas?|procesos?) (?:penal(?:es)?|judicial(?:es)?)"
        r"|antécédents ?judiciaires|casier ?judiciaire|(?:un|votre|extrait d[eu]) casier|condamn(?:ations?|ée?)"
        r"|poursuites (?:pénales|judiciaires)|mise? en examen|(?:été|déjà) (?:arrêtée?|incarcérée?)"
        r"|(?:не)?судим(?:ість|ості|ий|а|і|ость|ости|ый|ая|ы)|кримінальн\w* (?:відповідальн|минул)\w*"
        r"|уголовн\w* (?:ответственн|преследовани|прошл)\w*|під слідством|под следствием"
        r"|(?:притяга|привлека)\w* до (?:кримінальн|криминальн)\w*|привлека\w* к уголовн\w*"
        r"|(?:ви|вас|вы) (?:коли.небудь |когда.либо )?засудж\w*|kriminální minulost|kriminálna minulosť"
        r"|(?:ne)?sud[iy]m(?:ist|ost)\w*",
        topic=r"\b(?:prosecut|convict|trestní(?:ho)? (?:řízení|věc)|trestné(?:ho)? konani|odsouzen|odsúden|obvin[eě]n|wyrok"
              r"|postępowani\w* karn|skazan|przestępstw"
              r"|strafverfahren|ermittlungsverfahren|straftat|verurteil|delito|condena|condamn|procédure pénale|proceso penal|infraction"
              r"|вирок|розслідуван|засудж|злочин|приговор|следстви|осужд[её]н|преступлен|уголовн\w* дел)",
        whole=r"antecedentes|casier|krk|rejstřík|verurteilung(?:en)?|convictions?|criminal declaration",
        sensitive=True),
    PrivateKind(
        "orientation",
        r"sexual ?(?:identity|preferences?|orientation)|(?:gay|lesbian|bisexual|heterosexual|straight)(?:,| or|/) ?(?:gay|lesbian"
        r"|bisexual|straight)"
        r"|сексуальн\w* (?:предпочт|вподобан|переваг)\w*|sexuality|(?:sexuální|sexuáln[aeu]|sexuálnej) ?(?:orientac(?:e|i|ia|ie|iu)"
        r"|identit[ay])"
        r"|orientac(?:ja|ji|ję) ?seksualn(?:a|ej|ą)|seksualn(?:a|ej) ?orientacj[ai]"
        r"|sexuellen? ?(?:orientierung|ausrichtung|identit(?:ä|ae)t)"
        r"|orientaci(?:ó|o)n ?sexual|identité sexuelle|identidad sexual"
        r"|сексуальн\w* (?:орієнтац|ориентац|ідентичн|идентичн)\w*|seksual\w+ ?ori{1,2}[ey]?ntat?[sc]\w*"
        r"|(?:hetero|homo|bi)(?:sexu[aáeè]l|seksualn)\w*|(?:гетеро|гомо|бі|би)сексуал\w*"
        r"|(?:as|als|jako|como|comme) (?:an? |osob[ay] )?(?:lgbt|lgtb|gay|gej|lesb)\w*",
        topic=r"\b(?:lgbt|lgtb|лгбт)",
        both=(r"se(?:x|ks)u[aeá]l|сексуал", r"orient|ausricht|identit|identidad|attract|орієнт|ориент|ідент|идент|приваблю|привлека"),
        whole=r"lgbt\w*\+?|lgtb\w*\+?|лгбт\w*\+?|sexualit(?:ät|aet|é|a)|sexualidad|seksualność|орієнтація|ориентация",
        sensitive=True),
    PrivateKind(
        "union",
        # you as a member, or the bare word; not the work with unions ("Gewerkschaftsverhandlungen")
        r"(?:trades? |labou?r )?union (?:member(?:ship)?s?|affiliation|status|reps?)|in an? (?:trades? |labou?r )?union"
        r"|belong to (?:an?|any)(?: \w+)? union"
        r"|which (?:trades? )?union (?:are|do) you|(?:jste|jsi|ste|si) (?:členem |členkou |členom |členkou )?(?:v )?odbor(?:ech|och|ů|ov)"
        r"|(?:jest|jesteś|należy|należysz)(?: \w+){0,2} (?:w|do) związk(?:ach|ów|u) zawodow\w+|labou?r union membership"
        r"|member of (?:an?|any|the)(?: \w+)? union"
        r"|člen(?:ství|em|kou|ka|stvo|om|kyňou)? ?(?:ve? )?odbor(?:ů|ech|och|ov|ové organizac[ei]|ovej organizáci[ei])"
        r"|odborov(?:á|é|ého) ?(?:příslušnosti?|príslušnosť|členství|členstvo)|příslušnost k odborům|príslušnosť k odborom"
        r"|(?:przynależności?|członkostw[oa]|członek|członkiem|członkinią|należ\w+)(?: (?:do|w|jest|pan|pani"
        r"|pan/pani)){0,3} ?związk(?:u|ów|ach|iem)(?: ?zawodow\w+)"
        r"|przynależność ?(?:do )?(?:związkowa|związków)"
        r"|gewerkschaft(?:s|lich|liche)? ?(?:mitglied(?:schaft)?|zugeh(?:ö|oe)rigkeit|angeh(?:ö|oe)rigkeit|organisiert)"
        r"|(?:mitglied(?:schaft)?|geh(?:ö|oe)ren sie)(?: (?:in|bei|einer|der|zu)){0,2} gewerkschaft"
        r"|(?:afiliación|afiliad[oa]|pertenencia|perteneces?|militancia|miembro)(?: (?:a|de|en|al|un"
        r"|alg[uú]n)){0,3} ?(?:sindical|sindicatos?)"
        r"|(?:appartenance|adhésion|affiliation|adhérente?|membre|affiliée?)(?: (?:à|a|au|un|d.un)){0,2} ?(?:syndicale?"
        r"|syndicat)|syndiquée?"
        r"|(?:член(?:ство|ом|кинею|ства)?|належ\w+|приналежн\w+|принадлежн\w+|состоите)(?: (?:в|у|до|к|ли|вы"
        r"|ви)){0,3} (?:профспіл|профсоюз)\w*"
        r"|профспілков\w* (?:членств|приналежн|належн)\w*|профсоюзн\w* (?:членств|принадлежн)\w*"
        r"|(?:chlen\w*|prynalezhn\w*) ?(?:[uv] ?)?(?:profspil|profsoyuz|profsouz)\w*",
        topic=r"\b(?:trades? union|labou?r union|(?:the|your|which|what|any) union|odborech|odboroch|odborov|odborom|odborář|odborár"
              r"|związ(?:ek|k\w*) zawodow|związkow"
              r"|gewerkschaft(?:en|lich\w*)?\b|sindica|gremio|syndica|syndiqu|профспіл|профсоюз)",
        whole=r"(?:(?:trades?|labou?r) )?unions?|odbory|odborová organizáci?a|odborová organizace|odborář(?:ka)?|związ(?:ek|ki) zawodow[ye]|gewerkschaft(?:en)?"
              r"|sindicatos?|syndicats?|profspilka|profsoyuz|профспілк[аи]|профсоюз",
        sensitive=True),
    PrivateKind(
        "health",
        # Ukrainian and Russian: yours, not the people you work with ("Робота з людьми з інвалідністю")
        r"chronische\w* (?:erkrankung|krankheit)\w*|sick(?:ness)? (?:absence|leave|days)|práceneschopn\w*|pracovn\w+ neschopn\w*"
        r"|у вас (?:є |есть )?(?:\w+ )?(?:захворюванн|заболевани)\w*|miera invalidity|long.?term (?:illness|condition)"
        r"|przeciwwskazani\w+ zdrowotn\w+|taux d.incapacité"
        r"|стан(?:у|ом)?(?: вашого| твого)? здоров.?я|здоров.?ям? (?:кандидата|працівника)"
        r"|(?:обмежен\w+|проблем\w*)(?: (?:за|зі|із|по|станом)){0,2} здоров.?(?:ям?|ю)"
        r"|(?<!людьми з )(?<!людей з )(?<!особами з )(?<!осіб з )(?<!дітьми з )(?<!дітей з )(?<!людям з )(?<!особам з )інвалідн(?:ість"
        r"|ості|істю"
        r")"
        r"|хронічн\w* (?:захворюван|хвороб)\w*|груп[аи] крові|вагітн(?:ість|ості|а)"
        r"|(?:медичн|медицинск)\w* (?:протипоказан|противопоказан)\w*"
        r"|состояни[ея] здоровья|(?:ограничени[яй]|проблем\w*)(?: (?:по|со|с)){0,1} здоровь(?:ю|ем)"
        r"|хроническ\w* (?:заболевани|болезн)\w*|групп[аы] крови"
        r"|(?<!людьми с )(?<!людей с )(?<!лицами с )(?<!лиц с )(?<!детьми с )(?<!детей с )инвалидност(?:ь|и|ью)|беременн(?:ость|ости|а)"
        r"|stan ?zdorov\w*|sostoyanie ?zdorov\w*|invalidn(?:ist|ost)\w*"
        # German: made equal to a severely disabled person
        r"|(?:schwer)?behinderten? (?:menschen )?gleichgestellt\w*",
        whole=r"здоров.?я|здоровье|(?:alguna )?discapacidades|handicaps|gleichgestellt|gleichstellung"),
    PrivateKind(
        "sex",
        _pairs(r"male|man|muž(?:em)?|mann|mężczyzn[aą]|hombre|varón|homme|чоловік"
               r"|мужчина", r"female|woman|žen(?:a|ou)|frau|kobiet[aą]|mujer|femme|жінка|женщина")
        + r"|(?:selecciona|seleccione|elige|elija|indica|indique|cuál es|especifica) (?:tu|su|el) (?:género|sexo)|(?:tu|su) género"
        r"|(?:sélectionnez|indiquez|choisissez|précisez|quel est) (?:votre|le) genre|votre genre"
        r"|(?:ваш|укажите|выберите|укажите ваш|выберите ваш) пол|пол (?:кандидата|соискателя|заявителя)"
        r"|(?:género|genre) ?(?:del? |de la |du )?(?:candidat[oae]?|postulante|solicitante|aspirante)"
        r"|(?:stat|pol) ?(?:kandydata|kandidata|soiskatelya|poshukacha)",
        whole=_pairs(r"male|man|muž|mužské|mann|m(?:ä|ae)nnlich|herr|mężczyzna|hombre|masculino|varón|homme|masculin|monsieur|чоловік|чоловіча"
                     r"|чоловічий|мужчина|мужской|м|m",
                     r"female|woman|žena|ženské|frau|weiblich|kobieta|mujer|femenino|femme|féminin|madame|жінка|жіноча|жіночий|женщина"
                     r"|женский|ж|w|f|k|ž")
              + r"|civilité genre|стать (?:кандидата|заявника|працівника|особи)"),
    PrivateKind(
        "identity card",
        r"d n i|n i [ef]|(?:dni|nif|nie)(?:dni|nif|nie)|nif (?:nie|dni)|(?:nie|dni) nif"
        r"|посвідчен(?:ня|ні|нням) особи|(?:номер|сері[яї]|№)(?: (?:та|і|й|номер|вашого)){0,3} посвідчення(?! про)"
        r"|(?:id|ід) ?картк[аиу]|унзр"
        r"|посвідчує особу|удостоверени[ея] личности|удостоверяющ\w+ личность"
        r"|(?:номер|серия)(?: (?:и|номер|вашего)){0,3} удостоверения|id ?карт[аыу]"
        r"|индивидуальн\w* идентификационн\w* номер|иин|registre national|national d.identité|identity (?:document|card)"
        r"|id card|nomer ?pasporta|pasport|posvidchenn\w* ?osoby|udostovereni\w* ?lichnosti",
        whole=r"dni nie|посвідчення|удостоверение"),
    PrivateKind(
        "insurance number",
        r"(?:n[uú]mero|num|nro|no|n ?°|nº) ?(?:de )?(?:tu |su |la )?seguro ?social"
        r"|страхов(?:ий|ого|ой|ый) номер"
        r"|номер(?:а|у)?(?: (?:медичного|медицинского|вашого|вашего|соціального|социального|обов.язкового)){0,2}"
        r" (?:страхов|страхуван|поліс|полис)\w*|снилс|соцстрах\w*|свидетельств\w* социальн\w* страховани\w*"
        r"|свідоцтв\w* (?:\S+ ){0,3}соціальн\w* страхуванн\w*"
        r"|nhs (?:no|number)|numéro avs|immatriculation (?:à la )?sécu\w*|(?:numer|nr) (?:\w+ )?w (?:nfz|zus)"
        r"|krankenkassen ?nummer|nummer bei (?:der|ihrer) krankenkasse"
        r"|полис (?:омс|дмс)|поліс (?:омс|дмс)|(?:медичн|медицинск)\w+ (?:поліс|полис)"
        r"|(?:nomer|polis) ?(?:med\w+ ?|sots\w+ ?)?stra(?:kh|h)\w*|stra(?:kh|h)ov\w+ ?nomer|snils",
        whole=r"seguro ?social|страхов(?:ий|ой) (?:поліс|полис)|страхов(?:е|ое) (?:свідоцтво|свидетельство)"),
)

def kind_of(text: str) -> str:
    """The kind of private question this text asks ("religion"), or ''. Give it the words of one part of a field's name."""
    text = plain(text)
    return next((kind.name for kind in KINDS if kind.asked(text)), "")


def heading_kind(text: str) -> str:
    """The kind of private questions this heading stands over, or '' (`PrivateKind.heads`)."""
    text = plain(text)
    return next((kind.name for kind in KINDS if kind.heads(text)), "")
