"""What the archive may read, and what it never keeps because it is about people and not about their public role.

A name that the feed never had stops the command, so a misspelt one can't pass for done.
"""

import json
from pathlib import Path

# The only tables that any command asks for. The report names every other one that the feed has, with its
# fields: a person looks whether it is about private people, and adds it here or to NEVER.
MAY_READ: frozenset[str] = frozenset("""
    KNS_Agenda KNS_Bill KNS_BillHistoryInitiator KNS_BillInitiator KNS_BillName KNS_BillSplit KNS_BillUnion
    KNS_BroadcastCommitteSession KNS_CmtSessionItem KNS_CmtSiteCode KNS_Committee KNS_CommitteeSession
    KNS_DocumentAgenda KNS_DocumentBill KNS_DocumentCommitteeSession KNS_DocumentIsraelLaw
    KNS_DocumentPlenumSession KNS_DocumentQuerie KNS_DocumentSecondaryLaw KNS_Faction KNS_GovMinistry
    KNS_IsraelLaw KNS_IsraelLawBinding KNS_IsraelLawClassificiation KNS_IsraelLawLawCorrections
    KNS_IsraelLawMinistry KNS_IsraelLawName KNS_ItemType KNS_JointCommittee KNS_KnessetDates KNS_LawBinding
    KNS_LawCorrections KNS_MkSiteCode KNS_Person KNS_PersonToPosition KNS_PlenumSession KNS_PlenumVote
    KNS_PlenumVoteResult KNS_PlmSessionItem KNS_Position KNS_Query KNS_SecLawAuthorizingLaw
    KNS_SecLawRegulator KNS_SecToSecBinding KNS_SecondaryLaw KNS_Status
""".split())

# Their fields as a person saw them, by table. A field that isn't here is held back until `seen`.
KNOWN: dict[str, list[str]] = json.loads((Path(__file__).parent / "known_fields.json").read_text())

# Fields, by table and name. They aren't asked for, and what was stored before a field came onto this
# list is removed from the rows and from their earlier versions at the next command.
LEFT_OUT: dict[str, frozenset[str]] = {
    # Until the owner of the site has decided.
    "KNS_Person": frozenset({"Email", "GenderID", "GenderDesc"}),
    # May name a worker of the Knesset.
    "KNS_IsraelLawLawCorrections": frozenset({"LastUpdatedBy"}),
    "KNS_LawCorrections": frozenset({"LastUpdatedBy"}),
}

# Looked at, and refused: they are about private people, and one has their identity numbers.
NEVER: frozenset[str] = frozenset({"V_Lobbyists", "V_LobbyistsClients"})
