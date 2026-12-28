"""Rows of roles in the Knesset's feed that we know to be wrong, and its spelling mistakes.

Kept by hand. The import applies both. Every report lists the corrected rows and says when the
feed has changed one, so that someone looks again.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from typing import NamedTuple

from .covered import FIRST_COVERED_DAY

# In titles, wherever they appear.
SPELLING = (
    # The feed has two kinds of dash.
    ("–ראש", "-ראש"),
    ("ראש הממשלה החילופי", "ראש הממשלה החלופי"),
    ("ראש הממשלה החליפי", "ראש הממשלה החלופי"),
    ("סגן שר בראש הממשלה", "סגן שר במשרד ראש הממשלה"),
    ("השר לבטחון הפנים", "השר לביטחון הפנים"),
    ("השר לבטחון פנים", "השר לביטחון הפנים"),
    ("שר המדע, והטכנולוגיה", "שר המדע והטכנולוגיה"),
    ("לנושאים אזרחים וחברתיים", "לנושאים אזרחיים וחברתיים"),
    ("צעירים,סטודנטים", "צעירים, סטודנטים"),
    ("סגו שר", "סגן שר"),
    ("השיניו והשיכון", "הבינוי והשיכון"),
)


class MinistryName(NamedTuple):
    wrong: str
    right: str
    source: str


# The feed calls the ministry of the 34th government by the name it had in the 32nd. The minister's
# own title in the feed is "שר האנרגיה".
MINISTRY_NAMES = {1202: MinistryName("משרד האנרגיה והמים", "משרד האנרגיה", "התואר של השר במאגר עצמו.")}


def public_link(source_url: str) -> str | None:
    """Only to pages that were opened: of the government's site, and one in Wikipedia."""
    return source_url if source_url.startswith("https://www.gov.il/he/pages/") or source_url in IN_WIKIPEDIA.values() else None


def spelled(title: str) -> str:
    for wrong, right in SPELLING:
        title = title.replace(wrong, right)
    return title


@dataclass(frozen=True, kw_only=True)
class Correction:
    """What is wrong in one row. Everything that isn't set stays as in the feed."""

    # The row as it was when we looked. The title is in the feed's own spelling.
    person_id: int
    title: str
    start: date
    end: date
    ministry_id: int | None = None

    why: str
    basis: str
    source_url: str
    # The basis in Hebrew, for the site.
    source: str

    # The right title.
    shown: str | None = None
    # Not stored at all.
    left_out: bool = False
    # Also if it is earlier than the feed's.
    starts_on: date | None = None
    # The right last day, also if it is later than the feed's.
    ended_on: date | None = None
    # It ended by then, and a row that starts later isn't stored.
    ends_on: date | None = None
    # We don't know the day itself, only that it wasn't later. The site says so.
    at_the_latest: bool = False
    # The feed's id and name of the right ministry, and the government.
    ministry: tuple[int, str] | None = None
    government: int | None = None
    # The site shows the title alone, since the feed names a ministry that it didn't belong to.
    without_ministry: bool = False
    # What the feed has instead, where we show another ministry, none, or another government.
    feed_ministry: str | None = None
    feed_government: int | None = None

    @property
    def older(self) -> bool:
        return self.start < FIRST_COVERED_DAY


_CLOSED = date(2021, 8, 3)
_ENERGY = "משרד האנרגיה"
_STRATEGIC = dict(
    person_id=23594, title="השר לנושאים אסטרטגיים", ends_on=_CLOSED,
    why="the Knesset approved that day that Lapid stops being its minister, and the government had closed the ministry",
    basis="The Knesset's vote record 34870, read in its feed, and government decision 136 of 19 July 2021. Both read by AI.",
    source_url="https://www.gov.il/he/pages/dec136_2021",
    source="הצבעת הכנסת מ־3 באוגוסט 2021 והחלטת ממשלה 136 מ־19 ביולי 2021. שתיהן נקראו בעזרת בינה מלאכותית.")
_DECISION_134 = "https://www.gov.il/he/pages/dec134_2021"
_WATER = dict(
    person_id=23631, title="שרת משאבי המים", ministry_id=1204, ends_on=_CLOSED, without_ministry=True, feed_ministry=_ENERGY,
    why="the Knesset approved that day closing the ministry, which was one of its own, and that Elharar stops being its minister",
    basis="The Knesset's vote records 34875 and 34876, read in its feed, and section 4 of government decision 134 of "
          "19 July 2021. Both read by AI.",
    source_url=_DECISION_134,
    source="הצבעות הכנסת מ־3 באוגוסט 2021 והחלטת ממשלה 134 מ־19 ביולי 2021. כולן נקראו בעזרת בינה מלאכותית.")
_IN_THE_24TH = dict(start=date(2021, 6, 13), end=date(2022, 11, 15))
_IN_THE_25TH = dict(start=date(2022, 11, 15), end=date(2022, 12, 29))
_KATZ, _LEVIN, _GALANT, _GANTZ = 556, 12951, 30077, 30657


def _acting_2025(person_id: int, title: str, ends_on: date, end: date = date(2025, 11, 24)) -> Correction:
    """Those who stood in for the ministers who left in July 2025."""
    return Correction(
        person_id=person_id, title=title, start=date(2025, 7, 29), end=end, ends_on=ends_on, at_the_latest=True,
        why="government decision 3290 of 29 July 2025 limits it to three months from the day the previous minister left",
        basis="AI read the decision. The day is our own calculation, from the end of the previous "
              "minister's role in the feed.",
        source_url="https://www.gov.il/he/pages/dec3290-2025",
        source="החלטת ממשלה 3290 מ־29 ביולי 2025, שנקראה בעזרת בינה מלאכותית. את היום חישבנו לפי סיום הכהונה של השר הקודם במאגר.")


_OWN_MINISTRY = "it was a ministry of its own, and not the ministry of energy"


def _page_of(government: int) -> str:
    return f"עמוד הממשלה ה־{government} באתר משרד ראש הממשלה, שנקרא בעזרת בינה מלאכותית."


def _by_the_government(government: int, person_id: int, title: str, start: date, end: date, *,
                       starts_on: date | None = None, ends_on: date | None = None, ended_on: date | None = None,
                       shown: str | None = None, without_ministry: bool = False, feed_ministry: str | None = None) -> Correction:
    """With the days that the Prime Minister's Office gives, mostly of someone who stood in for a minister."""
    return Correction(
        person_id=person_id, title=title, start=start, end=end, starts_on=starts_on, ends_on=ends_on, ended_on=ended_on,
        shown=shown, without_ministry=without_ministry, feed_ministry=feed_ministry,
        why=f"the Prime Minister's Office gives other days on its page of government {government}"
            + (f". The feed puts it under energy, but {_OWN_MINISTRY}" if without_ministry else ""),
        basis="AI read the page.", source_url=f"https://www.gov.il/he/pages/gov{government}",
        source=_page_of(government))


_NEW_KNESSET = date(2021, 4, 6)
_JUSTICE = dict(government=35, person_id=_GANTZ, title="ממלא מקום שר המשפטים", ends_on=date(2021, 4, 1))
_EDUCATION = dict(government=35, person_id=_GALANT, title="ממלא מקום שר ההשכלה הגבוהה והמשלימה", ends_on=date(2021, 3, 27))
_STEINITZ = dict(government=35, person_id=477, title="ממלא מקום שר משאבי המים", ends_on=date(2021, 3, 27), without_ministry=True,
                  feed_ministry=_ENERGY)
_EQUALITY = dict(government=35, person_id=23568, ends_on=date(2021, 4, 8))


# The one article whose address was opened. No other is guessed, so they are named without a link.
IN_WIKIPEDIA = {14: "https://he.wikipedia.org/wiki/ממשלת_ישראל_הארבע_עשרה"}


def _in_wikipedia(government: int) -> dict:
    return dict(
        source_url=IN_WIKIPEDIA.get(government, ""),
        basis=f"AI read the list of government {government} in the Hebrew Wikipedia. No official document was found.",
        source=f"הערך על הממשלה ה־{government} בוויקיפדיה, שנקרא בעזרת בינה מלאכותית. לא מצאנו מסמך רשמי.")


def _on_the_page(government: int, more: str = "", source: str | None = None, basis: str = "") -> dict:
    return dict(
        source_url=f"https://www.gov.il/he/pages/gov{government}",
        basis=f"AI read the Prime Minister's Office's page of government {government}.{basis}",
        source=source or f"{_page_of(government)}{more}")


def _another_minister(government: int, office: str, minister: str, basis: str) -> dict:
    return _on_the_page(government, basis=basis, source=(
        f"לפי עמוד הממשלה ה־{government} באתר משרד ראש הממשלה, שנקרא בעזרת בינה מלאכותית, {office} היה {minister}. "
        "התפקיד „סגן שר” רשום במאגר עצמו."))


def _titled(person_id: int, title: str, start: date, end: date, shown: str, why: str,
            basis: str = "The feed itself.", source: str = "המאגר עצמו.", source_url: str = "") -> Correction:
    return Correction(person_id=person_id, title=title, start=start, end=end, shown=shown, why=why, basis=basis, source_url=source_url, source=source)


_ELDERLY = dict(
    person_id=1041, title="השרה לאזרחים ותיקים", shown="סגנית השר לאזרחים ותיקים",
    why="the feed's own position for it is a deputy minister", **_in_wikipedia(32))
_ENVIRONMENT = dict(
    person_id=1037, title="מופקד על הקשר בין הממשלה לבין הכנסת", shown="השר להגנת הסביבה",
    why="the feed's title is only what they were also in charge of, beside this ministry", **_on_the_page(32))
_NO_PORTFOLIO = dict(shown="שר בלי תיק", why="the feed's title lacks the word minister")
_WORDS_OF_THE_FEED = " המילים „בלי תיק” הן מהמאגר."


def _information(start: date, end: date, twin: int) -> Correction:
    """One post that the feed has twice. Both rows in one ministry are shown as one."""
    return Correction(
        person_id=1037, title="השר לנושאים אסטרטגיים והסברה", ministry_id=1077, start=start, end=end,
        ministry=(1303, "המשרד לנושאים אסטרטגיים והסברה"), why=f"it is the same post as in row {twin}, not a second ministry",
        feed_ministry="משרד ההסברה", **_on_the_page(34))


def _decided(number: int, starts_on: date, title: str, start: date, end: date) -> Correction:
    """Katz stood in from the day of the government's decision, and not from the feed's."""
    return Correction(
        person_id=_KATZ, title=title, start=start, end=end, starts_on=starts_on,
        why=f"government decision {number} of {starts_on.day} {starts_on:%B} 2025 took effect that day",
        basis="AI read the decision.", source_url=f"https://www.gov.il/he/pages/dec{number}-2025",
        source=f"החלטת ממשלה {number}, שנקראה בעזרת בינה מלאכותית.")


def _stood_in(government: int, person_id: int, title: str, start: date, end: date, starts_on: date | None = None) -> Correction:
    """The feed calls them the minister. The title after "ממלא מקום" is the feed's own."""
    return Correction(
        person_id=person_id, title=title, start=start, end=end, shown=f"ממלא מקום {title}", starts_on=starts_on,
        why=f"the Prime Minister's Office says on its page of government {government} that they only stood in for the minister"
            + (f", by a decision of {starts_on.day} {starts_on:%B %Y}" if starts_on else ""),
        **_on_the_page(government))


def _mistyped(person_id: int, title: str, start: date, end: date, shown: str) -> Correction:
    return _titled(person_id, title, start, end, shown, "the feed has a typing mistake", source="הכתיב הנכון ברור מהתואר עצמו.")


_NETANYAHU = 965
_LABOUR_AND_WELFARE = "שר העבודה, הרווחה והשירותים החברתיים"
_IN_JANUARY_2025 = dict(number=2699, starts_on=date(2025, 1, 23), start=date(2025, 1, 27), end=date(2025, 3, 19))
_RESIGNED_IN_2008 = date(2008, 1, 22)

# By the feed's id of the row.
CORRECTIONS = {
    32122: _decided(**_IN_JANUARY_2025, title="ממלא מקום השר לביטחון לאומי"),
    32123: _decided(**_IN_JANUARY_2025, title="ממלא מקום שר המורשת"),
    32124: _decided(**_IN_JANUARY_2025, title="ממלא מקום שר הנגב, הגליל והחוסן הלאומי"),
    32262: _decided(3151, date(2025, 6, 16), "ממלא מקום שר הבינוי והשיכון", date(2025, 6, 15), date(2025, 9, 17)),
    21205: _by_the_government(
        34, _NETANYAHU, f"ממלא מקום {_LABOUR_AND_WELFARE}", date(2019, 8, 15), date(2019, 11, 18), starts_on=date(2019, 8, 18)),
    23324: _by_the_government(
        31, 1064, "ממלא מקום שר התיירות", date(2008, 1, 18), date(2008, 4, 18), starts_on=_RESIGNED_IN_2008, ended_on=date(2008, 4, 22)),
    # The minister before.
    3426: _by_the_government(31, 4413, "שר התיירות", date(2007, 3, 21), date(2008, 1, 18), ended_on=_RESIGNED_IN_2008),
    23399: _stood_in(33, _NETANYAHU, "שר הרווחה והשירותים החברתיים", date(2014, 12, 5), date(2015, 3, 5)),
    18087: _stood_in(34, _NETANYAHU, "שר הפנים", date(2015, 12, 28), date(2016, 1, 11)),
    21338: _stood_in(34, _NETANYAHU, _LABOUR_AND_WELFARE, date(2020, 1, 1), date(2020, 1, 26)),
    22958: _stood_in(35, _NETANYAHU, "שר הבינוי והשיכון", date(2020, 9, 15), date(2020, 10, 14)),
    23312: _stood_in(35, _NETANYAHU, "שר הבינוי והשיכון", date(2020, 11, 15), date(2020, 11, 18)),
    18549: _stood_in(34, 1034, "השר להגנת הסביבה", date(2016, 5, 31), date(2016, 8, 1), starts_on=date(2016, 6, 2)),
    20148: _stood_in(34, 2291, "השר לשירותי דת", date(2018, 10, 14), date(2019, 1, 1)),
    23284: Correction(
        person_id=474, title="ממלא מקום שר התיירות", start=date(2004, 8, 31), end=date(2005, 1, 10), shown="שר התיירות",
        why="the Knesset approved them as the minister on 31 August 2004", **_on_the_page(30)),
    23201: _titled(470, "שר המדע, התרבות והספורט", date(2003, 2, 17), date(2003, 2, 27), "שרת המדע, התרבות והספורט",
                   "the feed's own position for it says שרה"),
    3628: _mistyped(456, "שר החווץ", date(2001, 3, 7), date(2002, 11, 2), "שר החוץ"),
    4251: _mistyped(510, "שר החינוך, התרבות והספוורט", date(1995, 11, 22), date(1996, 6, 17), "שר החינוך, התרבות והספורט"),
    21911: _mistyped(2375, "שר החלקאות", date(1949, 3, 22), date(1950, 11, 1), "שר החקלאות"),
    4287: _mistyped(2216, "שר התעשיייה והמסחר", date(1972, 3, 6), date(1974, 1, 21), "שר התעשייה והמסחר"),
    3805: _mistyped(2668, "שר התשעייה והמסחר", date(1966, 11, 22), date(1969, 3, 17), "שר התעשייה והמסחר"),
    3844: _mistyped(2590, "שר התעשייה והמסחר.", date(1949, 3, 22), date(1950, 11, 1), "שר התעשייה והמסחר"),
    4425: _mistyped(567, "סגן שר החינוך, התרבות והספורט.", date(1998, 11, 2), date(1999, 6, 7), "סגן שר החינוך, התרבות והספורט"),
    3507: _mistyped(12963, "משנה לראש הממשלה ושר לעניינים אסטרטגים", date(2009, 3, 31), date(2013, 2, 5),
                    "משנה לראש הממשלה ושר לעניינים אסטרטגיים"),
    3587: _mistyped(12963, "משנה לראש הממשלה ושר לעניינים אסטרטגים", date(2013, 2, 5), date(2013, 3, 18),
                    "משנה לראש הממשלה ושר לעניינים אסטרטגיים"),
    4325: _mistyped(2642, "סגן שר לעניינים פרלמנטרים במשרד ראש הממשלה", date(1981, 8, 11), date(1983, 10, 10),
                    "סגן שר לעניינים פרלמנטריים במשרד ראש הממשלה"),
    22834: _mistyped(2642, "סגן שר לעניינים פרלמנטרים במשרד ראש הממשלה", date(1984, 8, 13), date(1984, 9, 13),
                     "סגן שר לעניינים פרלמנטריים במשרד ראש הממשלה"),
    3372: _mistyped(435, "שר התעשיה המסחר והתעסוקה", date(2009, 3, 31), date(2011, 1, 19), "שר התעשיה, המסחר והתעסוקה"),
    3563: _mistyped(479, "שר התשתיות הלאומיות האנרגיה והמים", date(2013, 8, 25), date(2015, 3, 31), "שר התשתיות הלאומיות, האנרגיה והמים"),
    17086: _mistyped(479, "שר התשתיות הלאומיות האנרגיה והמים", date(2015, 3, 31), date(2015, 5, 14), "שר התשתיות הלאומיות, האנרגיה והמים"),
    4624: _mistyped(865, "סגנית שר במשרד התעשייה מסחר ותעסוקה", date(2009, 4, 1), date(2011, 1, 19),
                    "סגנית שר במשרד התעשייה, המסחר והתעסוקה"),
    16524: Correction(
        person_id=2409, title="חבר ועדה המיוחדת לזכויות הילד", start=date(2013, 2, 5), end=date.max, left_out=True,
        why="this member was in the Knesset only from 1969 to 1981 and died in 1986. Whose row it is isn't known",
        basis="The other rows of the feed, and an article in the Hebrew Wikipedia that AI read.",
        source_url="https://he.wikipedia.org/wiki/אברהם_כץ",
        source="שאר השורות במאגר, וערך בוויקיפדיה שנקרא בעזרת בינה מלאכותית."),
    4109: _titled(2655, "שר התיירות", date(1969, 12, 22), date(1974, 1, 21), "סגן שר התיירות",
                  "the feed's own position for it is a deputy minister", **_another_minister(15, "שר התיירות", "משה קול", " The minister was another one. In the feed, the next row, 22556, says so too.")),
    22825: _titled(2285, "שר החלקאות", date(1984, 8, 13), date(1984, 9, 13), "סגן שר החקלאות",
                   "the feed's own position for it is a deputy minister", **_another_minister(20, "שר החקלאות", "פסח גרופר", " The minister was another one. In the feed, the row before, 4366, says so too.")),
    23343: _titled(**_ELDERLY, start=date(2010, 9, 2), end=date(2013, 2, 5)),
    23344: _titled(**_ELDERLY, start=date(2013, 2, 5), end=date(2013, 3, 18)),
    3545: _titled(**_ENVIRONMENT, start=date(2009, 3, 31), end=date(2013, 2, 5)),
    4632: _titled(**_ENVIRONMENT, start=date(2013, 2, 5), end=date(2013, 3, 18)),
    23282: _titled(1067, "ממלא מקום המדע והטכנולוגיה", date(2005, 8, 28), date(2005, 11, 7), "ממלא מקום שר המדע והטכנולוגיה",
                   "the feed's title lacks the word minister"),
    3599: _titled(2226, "ושר הביטחון", date(2013, 2, 5), date(2013, 3, 18), "שר הביטחון", "the feed's title is the end of a longer one"),
    3493: _titled(535, "אחראי על ענייני ירושלים, חברה ותפוצות.", date(2003, 3, 3), date(2005, 5, 4),
                  "השר המופקד על ענייני ירושלים, חברה ותפוצות", "the feed's title lacks the word minister", **_on_the_page(30)),
    3675: _titled(546, "בלי תיק", date(2001, 8, 29), date(2003, 2, 17), **_NO_PORTFOLIO, **_on_the_page(29, _WORDS_OF_THE_FEED)),
    4454: _titled(474, "בלי תיק - השר המתאם בין הממשלה לבין הכנסת", date(2003, 2, 27), date(2003, 3, 4),
                  "שר בלי תיק, המתאם בין הממשלה לבין הכנסת", _NO_PORTFOLIO["why"], **_on_the_page(30, _WORDS_OF_THE_FEED)),
    4502: _titled(458, "בלי תיק", date(2005, 1, 10), date(2005, 11, 23), **_NO_PORTFOLIO, **_on_the_page(30, _WORDS_OF_THE_FEED)),
    4503: _titled(1067, "בלי תיק", date(2005, 1, 10), date(2005, 8, 28), **_NO_PORTFOLIO, **_on_the_page(30, _WORDS_OF_THE_FEED)),
    22425: Correction(
        person_id=2513, title="שר במשרד ראש הממשלה", start=date(1969, 3, 17), end=date(1969, 3, 17), ended_on=date(1969, 11, 17),
        why="the feed has it for no time at all, and the next row, 22451, goes on from the later day",
        **_in_wikipedia(14)),
    18051: _information(date(2015, 5, 25), date(2019, 4, 30), 17291),
    20340: _information(date(2019, 4, 30), date(2019, 10, 3), 20336),
    20904: _information(date(2019, 10, 3), date(2020, 3, 16), 20906),
    21496: _information(date(2020, 3, 16), date(2020, 5, 17), 21498),
    24216: Correction(**_STRATEGIC, **_IN_THE_24TH),
    30321: Correction(**_STRATEGIC, **_IN_THE_25TH),
    24217: Correction(**_WATER, **_IN_THE_24TH),
    30343: Correction(**_WATER, **_IN_THE_25TH),
    22241: Correction(
        person_id=4397, title="שר משאבי המים", ministry_id=1203, start=date(2020, 5, 17), end=date(2020, 12, 27),
        without_ministry=True, feed_ministry=_ENERGY, why=_OWN_MINISTRY,
        basis="Section 4 of government decision 134 of 19 July 2021 closes it by its name. AI read it.",
        source_url=_DECISION_134, source="החלטת ממשלה 134 מ־19 ביולי 2021, שנקראה בעזרת בינה מלאכותית."),
    32366: _acting_2025(_KATZ, "ממלא מקום שר הבריאות", date(2025, 10, 20)),
    32367: _acting_2025(_KATZ, "ממלא מקום שר הרווחה והביטחון החברתי", date(2025, 10, 20)),
    32368: _acting_2025(_LEVIN, "ממלא מקום שר הפנים", date(2025, 10, 22), end=date(2025, 12, 24)),
    32369: _acting_2025(_LEVIN, "ממלא מקום שר העבודה", date(2025, 10, 20)),
    32370: _acting_2025(_LEVIN, "ממלא מקום השר לשירותי דת", date(2025, 10, 20)),
    23503: _by_the_government(**_EDUCATION, start=date(2020, 12, 27), end=_NEW_KNESSET, starts_on=date(2021, 1, 8)),
    23721: _by_the_government(**_EDUCATION, start=_NEW_KNESSET, end=date(2021, 5, 3)),
    23505: _by_the_government(**_JUSTICE, start=date(2021, 1, 1), end=_NEW_KNESSET),
    23692: _by_the_government(**_JUSTICE, start=_NEW_KNESSET, end=date(2021, 4, 28)),
    # It goes on from row 23506, which ends in time.
    23713: _by_the_government(
        35, _GANTZ, "ממלא מקום שר המדע והטכנולוגיה", _NEW_KNESSET, date(2021, 5, 3), ends_on=date(2021, 4, 12)),
    30176: _by_the_government(
        36, 23511, "ממלא מקום השר לשירותי דת", date(2022, 5, 15), date(2022, 5, 18), ended_on=date(2022, 8, 15)),
    23502: _by_the_government(**_STEINITZ, start=date(2020, 12, 27), end=_NEW_KNESSET, starts_on=date(2021, 1, 8)),
    23722: _by_the_government(**_STEINITZ, start=_NEW_KNESSET, end=date(2021, 5, 3)),
    23504: _by_the_government(**_EQUALITY, title="ממלא מקום השרה לשוויון חברתי", start=date(2021, 1, 8), end=_NEW_KNESSET),
    # The feed's title has a typing mistake.
    23726: _by_the_government(**_EQUALITY, title="ממלר מקום השרה לשוויון חברתי", shown="ממלא מקום השרה לשוויון חברתי",
                        start=_NEW_KNESSET, end=date(2021, 6, 13)),
    24044: Correction(
        person_id=477, title="שר משאבי המים", ministry_id=1203, start=date(2021, 5, 3), end=date(2021, 6, 13), without_ministry=True,
        feed_ministry=_ENERGY, why=_OWN_MINISTRY, basis="Section 4 of government decision 134 of 19 July 2021 closes it by its name. AI read it.",
        source_url=_DECISION_134, source="החלטת ממשלה 134 מ־19 ביולי 2021, שנקראה בעזרת בינה מלאכותית."),
    21260: Correction(
        person_id=965, title="ממלא מקום שר החינוך", ministry_id=987, start=date(2019, 6, 4), end=date(2019, 6, 23),
        ministry=(1001, "משרד החינוך"), government=34, feed_ministry="משרד החינוך והתרבות", feed_government=21,
        why="the feed puts it in the 21st government, which ended decades earlier",
        basis="In the feed, the ministry's own rows in the 34th government leave exactly this gap: 20344 ends and 20657 starts.",
        source_url="", source="שאר השורות של המשרד במאגר."),
    21262: Correction(
        person_id=23511, title="השר לירושלים והתפוצות", ministry_id=580, start=date(2015, 5, 14), end=date(2015, 5, 19),
        ministry=(579, "המשרד לירושלים והתפוצות"), feed_ministry="משרד ירושלים ומורשת",
        why="the feed puts it in משרד ירושלים ומורשת, which was set up later, by government decision 46 of 31 May 2015",
        basis="AI read decision 46.", source_url="https://www.gov.il/he/pages/2015_dec46",
        source="החלטת ממשלה 46 מ־31 במאי 2015, שנקראה בעזרת בינה מלאכותית."),
    14376: Correction(
        person_id=_LEVIN, title='יו"ר ועדה', start=date(2013, 2, 13), end=date(2015, 3, 31), starts_on=date(2015, 1, 1),
        why="until then others chaired the committee: Liberman, Edelstein in place of a chair, and Elkin",
        basis="AI read the list of its chairs in the Hebrew Wikipedia. In the feed, Elkin's row 14345 ends on 31 December 2014, "
              "and Levin's as chair of ועדת הכנסת, 14217, on 1 January 2015. No official document was found.",
        source_url="https://he.wikipedia.org/wiki/ועדת_החוץ_והביטחון",
        source="רשימת יושבי ראש הוועדה בוויקיפדיה, שנקראה בעזרת בינה מלאכותית, ושורות נוספות במאגר. לא מצאנו מסמך רשמי."),
}


def ends_at_the_latest(id_: int, end: date) -> bool:
    """Whether this stored end is only the latest possible one."""
    known = CORRECTIONS.get(id_)
    return known is not None and known.at_the_latest and end == known.ends_on


def without_ministry(id_: int, title: str) -> bool:
    """Whether the ministry of this stored role isn't shown."""
    known = CORRECTIONS.get(id_)
    return known is not None and known.without_ministry and title == spelled(known.title)


@dataclass(frozen=True)
class Corrected:
    start: date
    # None if the row isn't stored.
    end: date | None
    # What to replace in the feed's row.
    fields: dict
    # For the report.
    said: str


def correct(id_: int, person_id: int, title: str, start: date, end: date, ministry_id: int | None) -> Corrected | None:
    """The row as we store it, or None if we have nothing to correct in it."""
    known = CORRECTIONS.get(id_)
    if known is None:
        return None
    if (person_id, title) != (known.person_id, known.title):
        # No longer the role that we know to be wrong.
        return Corrected(start, end, {}, f"LOOK AGAIN: the row is now of person {person_id}, „{title}”, so it is shown as in the feed")
    changed = (start, end) != (known.start, known.end)
    if changed and (known.ended_on or known.starts_on and known.starts_on < known.start):
        # The feed may have put it right, so a longer role isn't made of other days.
        return Corrected(start, end, {}, f"LOOK AGAIN: „{title}” was {known.start} to {known.end} in the feed and is now "
                                         f"{start} to {end}, so it is shown as in the feed")
    begins = known.starts_on if known.starts_on and not changed else max(start, known.starts_on or start)
    ends: date | None = known.ended_on or min(end, known.ends_on or end)
    done = []
    if known.left_out or ends < begins:
        ends = None
        done.append("not shown")
    else:
        if known.starts_on:
            done.append(f"starts on {begins}")
        if known.ended_on:
            done.append(f"ends on {ends}")
        if known.ends_on:
            done.append(f"ends on {ends}" + (" at the latest" if ends_at_the_latest(id_, ends) else ""))
        if known.without_ministry:
            done.append("shown without a ministry")
    fields: dict = {}
    if known.shown:
        fields["DutyDesc"] = known.shown
        done.append(f"shown as „{known.shown}”")
    if known.ministry:
        fields |= {"GovMinistryID": known.ministry[0], "GovMinistryName": known.ministry[1]}
        done.append(f"in {known.ministry[1]}")
    if known.government:
        fields["GovernmentNum"] = known.government
        done.append(f"in government {known.government}")
    said = f"„{title}”, {start} to {'no end' if end == date.max else end} in the feed: {', '.join(done)}, since {known.why}. {known.basis} {known.source_url}".rstrip()
    if changed:
        said = f"LOOK AGAIN, the feed had {known.start} to {known.end}: {said}"
    if known.ministry_id and ministry_id != known.ministry_id:
        said = f"LOOK AGAIN, the feed had ministry {known.ministry_id} and now has {ministry_id}: {said}"
    return Corrected(begins, ends, fields, said)


def missing(ids: Collection[int], older: bool) -> list[str]:
    """Corrected rows that the feed no longer has."""
    return [f"row {id_}: LOOK AGAIN, the feed no longer has it („{known.title}”)"
            for id_, known in CORRECTIONS.items() if known.older == older and id_ not in ids]
