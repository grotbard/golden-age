import pytest

from app.titles import plain_name, repealed_name, same_name_repeals

# The four known repeals, exactly as the feed writes both names.
PAIRS = {
    'חוק התקשורת (שידורים) (ביטול), התשפ"ז-2026': 'חוק התקשורת (שידורים), התשפ"ו-2026',
    'חוק היועץ המשפטי לממשלה (חוות דעת, ייצוג ופיקוח) (ביטול), התשפ"ז–2026':
        'חוק היועץ המשפטי לממשלה (חוות דעת, ייצוג ופיקוח), התשפ"ו–2026',
    'חוק בתי המשפט (תיקון מס\' 105) (ביטול), התשפ"ז-2026': 'חוק בתי המשפט (תיקון מס\' 105), התשפ"ה-2025',
    "חוק-יסוד: השפיטה (תיקון מס׳ 4) (ביטול)": "חוק-יסוד: השפיטה (תיקון מס' 4)",
}
# They contain the word, and repeal no law by its name.
OTHERS = [
    'חוק לביטול אזרחותו או תושבותו של פעיל טרור שמקבל תגמול עבור ביצוע מעשה הטרור (תיקוני חקיקה), התשפ"ג-2023',
    'חוק עדכון סכומי תגמולים לנכי רדיפות הנאצים ולנכי המלחמה בנאצים וביטול המרת תגמולים (תיקוני חקיקה), התשפ"ד-2024',
    'חוק שירותי תעופה (פיצוי וסיוע בשל ביטול טיסה או שינוי בתנאיה) (תיקון מס\' 2 והוראת שעה – חרבות ברזל), התשפ"ה–2025',
]


def test_finds_the_four_known_repeals_and_nothing_else():
    laws = dict(enumerate([*PAIRS, *PAIRS.values(), *OTHERS]))
    ids = {title: id_ for id_, title in laws.items()}
    assert same_name_repeals(laws, laws.items()) == {ids[new]: [ids[old]] for new, old in PAIRS.items()}


def test_names_every_law_that_fits():
    laws = {1: "חוק א (ביטול)", 2: 'חוק א, התשפ"ג-2023', 3: 'חוק א, התשפ"ד-2024', 4: "חוק ב (ביטול)"}
    assert same_name_repeals(laws, laws.items()) == {1: [2, 3], 4: []}


@pytest.mark.parametrize("title", ['חוק התקציב לשנת הכספים 2024, התשפ"ג-2023', "חוק התקציב לשנת הכספים 2024"])
def test_only_the_year_of_the_law_is_left_out(title):
    assert plain_name(title) == "חוק התקציב לשנת הכספים 2024"
    assert repealed_name(title) is None
