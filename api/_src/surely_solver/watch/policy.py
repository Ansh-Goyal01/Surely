"""When to look, and who decides.

Two policies live here:

1. The polling cadence. Supplier APIs are paid per call and do not push changes, so checking every
   booking every day is the expensive default. Surely checks rarely when departure is far away and
   nothing is at stake, and often when it matters: close to departure, around a free-cancellation
   deadline, and for legs that are part of a same-day connection (the ones a retime can break).

2. The platform rules. TBO, not each agent, decides what may happen automatically, what needs an
   agent, and how money found after booking (a price drop) is shared. The agent works inside those
   rules; the traveller sees the outcome.
"""

from __future__ import annotations

from datetime import date, timedelta

from surely_models import Frozen


def status_interval(days_to_item: int, connection: bool) -> int:
    """Days until the next GetBookingDetails / BookingDetail for an item."""
    if days_to_item > 120:
        days = 14
    elif days_to_item > 45:
        days = 7
    elif days_to_item > 14:
        days = 3
    else:
        days = 1
    return max(1, days // 2) if connection else days


def price_interval(days_to_deadline: int) -> int | None:
    """Days until the next price search for a refundable hotel; None once it can no longer be
    cancelled for free (a cheaper rate is then worth nothing)."""
    if days_to_deadline < 0:
        return None
    return 7 if days_to_deadline > 30 else 3


def reconfirmation_check(check_in: date) -> date:
    """Hotels reconfirm about 7 days before arrival; look the day after."""
    return check_in - timedelta(days=6)


class PlatformRules(Frozen):
    """Set by TBO for the whole platform (illustrative defaults)."""

    auto_accept_safe_retimes: bool = True  # airline retime that keeps every connection valid: accept, notify traveller
    auto_rebook_price_drops: bool = True  # same room, cheaper, still free to cancel: no reason to ask anyone
    price_drop_min_inr: int = 2000
    price_drop_min_pct: float = 0.04
    share_traveller: float = 0.60  # how a price-drop saving is split
    share_agent: float = 0.25
    share_platform: float = 0.15
    self_serve_change_max_inr: int = 15000  # traveller may approve their own change request up to this extra cost
    deadline_warning_days: int = 3  # warn this many days before a free-cancellation deadline
    auto_keep_at_deadline: bool = True  # nothing on the trip at risk: keep the booking and just log it
    upgrade_offers: bool = True  # offer premium rooms that are on deal to travellers already booked in that city
    upgrade_min_discount_pct: float = 0.15  # the premium room must be at least this far below its published rate
    upgrade_max_extra_pct: float = 0.35  # and cost at most this much more than what the traveller paid
    agent_markup_pct: float = 0.08  # agent's markup on the upgrade's extra cost

    def split(self, saving: int) -> dict[str, int]:
        t = int(saving * self.share_traveller)
        a = int(saving * self.share_agent)
        return {"traveller": t, "agent": a, "platform": saving - t - a}

    def worth_rebooking(self, paid: int, now_price: int) -> bool:
        saving = paid - now_price
        return saving >= self.price_drop_min_inr and saving >= paid * self.price_drop_min_pct
