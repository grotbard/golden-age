"""Who counts as what, among everyone we store. The two meanings have names of their own, so that
someone from 1950 never gets into a vote because their page needs them."""

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import EarlierFaction, EarlierService, FactionMembership, Person, Role, ServicePeriod

# A member in the covered Knessets. The only condition for anything that counts votes.
COULD_VOTE = Person.service.any()
# Who was ever a member, since the first Knesset, and has a page. Never where votes are counted.
HAS_PAGE = or_(COULD_VOTE, Person.id.in_(select(EarlierService.person_id)))


async def forget_people(db: AsyncSession) -> None:
    """Delete those that nothing refers to any more. Each part of the import writes only its own
    rows, so none of them can tell alone."""
    await db.execute(delete(Person).where(
        Person.id.not_in(select(ServicePeriod.legislator_id)), Person.id.not_in(select(FactionMembership.legislator_id)),
        Person.id.not_in(select(EarlierService.person_id)), Person.id.not_in(select(EarlierFaction.person_id)),
        Person.id.not_in(select(Role.person_id))))
