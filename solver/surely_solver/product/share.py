"""Share (spec 3.11): calendar export, WhatsApp text, and the agent's quote maths.

The quote has two views built from one calculation. The AGENT view shows net cost, markup, service fee and commission.
The CLIENT view only ever shows prices that already include them, spread across the lines, so the commission cannot be
read from anything a client sees (the page, the PDF, or the JSON they are sent).
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.product.brief import Brief, money
from surely_solver.product.costs import CostBreakdown
from surely_solver.product.dayplan import DayPlan

ICS_KINDS = {"flight", "transfer", "checkin", "checkout", "activity"}


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> list[str]:
    """RFC 5545 line folding at 75 octets (continuation lines start with one space)."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return [line]
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        limit = 75 if not out else 74
        if len(cur) + len(b) > limit:
            out.append(cur.decode("utf-8"))
            cur = b
        else:
            cur += b
    out.append(cur.decode("utf-8"))
    return [out[0], *(" " + x for x in out[1:])]


def _utc(local: datetime, tz: str) -> str:
    return local.replace(tzinfo=ZoneInfo(tz)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def to_ics(itn: Itinerary, plan: DayPlan, cat: Catalog, *, name: str, now: datetime) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Surely//Trip Workspace//EN", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{_esc(name)}"]
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    for day in plan.days:
        for b in day.blocks:
            if b.kind not in ICS_KINDS:
                continue
            city = b.city if b.city in cat.city else None
            start_tz = cat.city[city].tz if city else "UTC"
            end_tz = start_tz
            if b.kind == "flight" and b.ref in cat.flight:
                f = cat.flight[b.ref]
                start_tz, end_tz = cat.city[f.origin].tz, cat.city[f.dest].tz
            uid = hashlib.sha1(f"{itn.id}|{b.id}|{b.title}".encode()).hexdigest()[:20] + "@surely.local"
            desc = (b.detail + " " if b.detail else "") + "Simulated: synthetic inventory, nothing is really booked."
            lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", f"DTSTART:{_utc(b.start, start_tz)}",
                      f"DTEND:{_utc(b.end, end_tz)}", f"SUMMARY:{_esc(b.title)}", f"DESCRIPTION:{_esc(desc)}"]
            if city:
                lines.append(f"LOCATION:{_esc(cat.city[city].name)}")
            lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(x for raw in lines for x in _fold(raw)) + "\r\n"


def whatsapp_text(itn: Itinerary, brief: Brief, plan: DayPlan, cat: Catalog, costs: CostBreakdown) -> str:
    stays = sorted(itn.stays, key=lambda s: s.check_in)
    route = " > ".join(cat.city[s.city].name for s in stays)
    first, last = plan.days[0].date, plan.days[-1].date
    out = [f"*Trip plan: {route}*", f"{first.day} {first:%b} to {last.day} {last:%b %Y} | {brief.adults} adults" + (f", {brief.children} children" if brief.children else ""),
           f"Total (bookable): {money(itn.total_cost)} | with estimates about {money(costs.likely_total)}", ""]
    for d in plan.days:
        bits = [b.title for b in d.blocks if b.kind in ("flight", "activity", "checkin")]
        out.append(f"*{d.title}* ({d.date.day} {d.date:%b}): " + ("; ".join(bits) if bits else "free day"))
    out += ["", "Every trip is checked against 12 rules by an independent checker.",
            "SIMULATED: synthetic inventory, nothing is really booked."]
    return "\n".join(out)


# ---- agent quote ---------------------------------------------------------------------------------------------------

class Markup(BaseModel):
    kind: Literal["percent", "fixed"] = "percent"
    value: float = 0


class QuoteInput(BaseModel):
    agency_name: str = "Your agency name"
    agent_name: str = ""
    client_name: str = "Client"
    markup: Markup = Markup()
    service_fee: int = 0
    notes: str = ""
    valid_days: int = 7


class AgentView(BaseModel):
    net_cost: int
    markup_amount: int
    service_fee: int
    commission: int
    client_total: int
    margin_pct: float


class ClientLine(BaseModel):
    group: str
    label: str
    amount: int


class ClientView(BaseModel):
    quote_no: str
    valid_until: date
    agency_name: str
    client_name: str
    lines: list[ClientLine]
    total: int
    per_person: int
    notes: str
    approval_link: str  # simulated: it points at a local page


class QuoteResult(BaseModel):
    agent_view: AgentView
    client_view: ClientView


GROUP_LABEL = {"flights": "Flights", "hotels": "Hotels", "transfers": "Airport transfers", "activities": "Activities"}


def build_quote(itn: Itinerary, brief: Brief, q: QuoteInput, today: date, base_url: str = "http://127.0.0.1:5173") -> QuoteResult:
    net = itn.total_cost
    markup = round(net * q.markup.value / 100) if q.markup.kind == "percent" else round(q.markup.value)
    commission = markup + q.service_fee
    total = net + commission
    groups: dict[str, int] = {}
    for g in itn.flights:
        groups["flights"] = groups.get("flights", 0) + g.price_per_pax * itn.travellers
    groups["hotels"] = sum(s.total for s in itn.stays)
    groups["transfers"] = sum(t.price for t in itn.transfers)
    groups["activities"] = sum(a.price_per_pax * itn.travellers for a in itn.activities)
    groups = {k: v for k, v in groups.items() if v}
    scaled = {k: round(v * total / net) for k, v in groups.items()}
    scaled[max(scaled, key=scaled.get)] += total - sum(scaled.values())  # rounding lands on the largest line
    quote_no = "Q-" + hashlib.sha1(f"{itn.id}|{q.client_name}|{total}".encode()).hexdigest()[:8].upper()
    client = ClientView(
        quote_no=quote_no, valid_until=today + timedelta(days=q.valid_days), agency_name=q.agency_name, client_name=q.client_name,
        lines=[ClientLine(group=k, label=GROUP_LABEL[k], amount=v) for k, v in scaled.items()], total=total,
        per_person=round(total / max(1, itn.travellers)), notes=q.notes, approval_link=f"{base_url}/quote/{quote_no}")
    return QuoteResult(agent_view=AgentView(net_cost=net, markup_amount=markup, service_fee=q.service_fee, commission=commission,
                                            client_total=total, margin_pct=round(100 * commission / total, 1) if total else 0.0),
                       client_view=client)
