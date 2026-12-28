"""Which faction names of the Knesset's feed are one party, for its label on the site.

Kept by hand, as with the ministries: nothing is joined by guessing. A name that isn't here is a
label of its own. A joint list is what the feed says it is, never the parties in it.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Party:
    key: str
    name: str
    factions: tuple[str, ...]
    # How many logos were approved. A joint list has one of each party in it, side by side.
    logos: int = 0


PARTIES = (
    Party("likud", "הליכוד", ("הליכוד", "הליכוד בהנהגת בנימין נתניהו לראשות הממשלה"), logos=1),
    Party("yesh_atid", "יש עתיד", ("יש עתיד",), logos=1),
    Party("religious_zionism", "הציונות הדתית", ("הציונות הדתית", "הציונות הדתית בראשות בצלאל סמוטריץ'"), logos=1),
    Party("otzma", "עוצמה יהודית", ("עוצמה יהודית בראשות איתמר בן גביר",), logos=1),
    Party("noam", "נעם", ("נעם - בראשות אבי מעוז",), logos=1),
    Party("shas", 'ש"ס', ('התאחדות הספרדים שומרי תורה תנועתו של מרן הרב עובדיה יוסף זצ"ל',), logos=1),
    Party("yahadut_hatorah", "יהדות התורה", ("יהדות התורה",)),
    Party("yisrael_beitenu", "ישראל ביתנו", ("ישראל ביתנו", "ישראל ביתנו בראשות אביגדור ליברמן"), logos=1),
    Party("raam", 'רע"ם', ('רע"ם', 'הרשימה הערבית המאוחדת - רע"ם'), logos=1),
    Party("hadash_taal", 'חד"ש-תע"ל', ('חד"ש-תע"ל',), logos=2),
    Party("joint_list", "הרשימה המשותפת", ("הרשימה המשותפת",)),
    Party("labour", "העבודה", ("העבודה",), logos=1),
    Party("democrats", "הדמוקרטים", ("הדמוקרטים",)),
    Party("state_camp", "המחנה הממלכתי", ("המחנה הממלכתי",)),
    Party("blue_white", "כחול לבן", ("כחול לבן - המחנה הממלכתי",)),
    Party("state_right", "הימין הממלכתי", ("הימין הממלכתי",)),
    Party("beyahad", "ביחד", ("ביחד בראשות נפתלי בנט",)),
    Party("yashar", "ישר!", ("ישר!",)),
    Party("zehut", "זהות", ("זהות",), logos=1),
    # One member who left a party and joined no other.
    Party("single", "סיעת יחיד", ('חה"כ עידן רול',)),
)
_OF = {faction: party.name for party in PARTIES for faction in party.factions}


def party_of(faction: str) -> str:
    """The name on its label: of the party, or the faction's own."""
    return _OF.get(faction, faction)
