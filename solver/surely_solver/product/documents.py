"""Documents (spec 3.9 and 3.11): itinerary, visa-support itinerary, wallet (tickets and vouchers) and the agent quote.

PDFs use only built-in fonts (no font files to license or lose) in the Surely palette: cream page, burgundy ink, thin
rules. Amounts are written "INR 4,00,000" because the built-in fonts have no rupee sign. Everything is labelled
SIMULATED. The QR areas are placeholders and say so: no real QR or ticket is produced. Page compression is off so the
text stays readable to tools that check what a document does and does not say.
"""

from __future__ import annotations

import io
from datetime import date
from typing import Any

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas
from surely_models import Itinerary

from surely_solver.catalog import Catalog
from surely_solver.product.brief import Brief, money
from surely_solver.product.costs import CostBreakdown
from surely_solver.product.dayplan import DayPlan
from surely_solver.product.labels import Labeler
from surely_solver.product.share import QuoteResult

INK, CREAM, ROSE = HexColor("#722F37"), HexColor("#F8F4E7"), HexColor("#D7A7B1")
W, H = A4
M = 48
SIM = "SIMULATED: synthetic inventory. Nothing here is a real booking, ticket or price."


def t(s: str) -> str:
    """Text the built-in (WinAnsi) fonts can draw."""
    s = s.replace("→", ">").replace("₹", "INR ").replace("★", "*").replace("’", "'").replace("…", "...")
    return s.encode("cp1252", "replace").decode("cp1252")


def inr(n: int) -> str:
    return money(n).replace("₹", "INR ")


class Doc:
    def __init__(self, title: str, footer: str = SIM, brand: str = "Surely") -> None:
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=A4, pageCompression=0, title=t(title), author=t(brand))
        self.title, self.footer, self.brand, self.n = title, footer, brand, 0
        self.y = 0.0
        self._page()

    def _page(self) -> None:
        if self.n:
            self.c.showPage()
        self.n += 1
        c = self.c
        c.setFillColor(CREAM)
        c.rect(0, 0, W, H, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 13)
        c.drawString(M, H - 40, t(self.brand))
        c.setFont("Courier", 8)
        c.drawRightString(W - M, H - 38, t(self.title.upper()))
        c.setStrokeColor(INK)
        c.setLineWidth(0.5)
        c.line(M, H - 48, W - M, H - 48)
        c.line(M, 40, W - M, 40)
        c.setFont("Courier", 7)
        c.drawString(M, 28, t(self.footer)[:120])
        c.drawRightString(W - M, 28, f"page {self.n}")
        self.y = H - 72

    def need(self, h: float) -> None:
        if self.y - h < 60:
            self._page()

    def gap(self, h: float = 8) -> None:
        self.y -= h

    def text(self, s: str, size: float = 10, font: str = "Helvetica", indent: float = 0, color=INK, leading: float | None = None) -> None:
        lead = leading or size * 1.35
        self.c.setFillColor(color)
        self.c.setFont(font, size)
        for line in simpleSplit(t(s), font, size, W - 2 * M - indent):
            self.need(lead)
            self.c.drawString(M + indent, self.y, line)
            self.y -= lead

    def h1(self, s: str) -> None:
        self.need(34)
        self.text(s, 20, "Helvetica-Bold", leading=26)

    def h2(self, s: str) -> None:
        self.need(26)
        self.gap(6)
        self.text(s, 12, "Helvetica-Bold", leading=16)
        self.c.setStrokeColor(INK)
        self.c.setLineWidth(0.4)
        self.c.line(M, self.y + 4, W - M, self.y + 4)
        self.gap(2)

    def row(self, cols: list[tuple[str, float]], size: float = 9, font: str = "Helvetica") -> None:
        """One table row: (text, width) per column, wrapping inside each cell."""
        cells = [simpleSplit(t(s), font, size, w - 6) or [""] for s, w in cols]
        h = max(len(x) for x in cells) * size * 1.3
        self.need(h + 3)
        self.c.setFillColor(INK)
        self.c.setFont(font, size)
        x = M
        for lines, (_s, w) in zip(cells, cols):
            for i, line in enumerate(lines):
                self.c.drawString(x, self.y - i * size * 1.3, line)
            x += w
        self.y -= h + 3
        self.c.setStrokeColor(ROSE)
        self.c.setLineWidth(0.3)
        self.c.line(M, self.y + 2, W - M, self.y + 2)

    def box(self, label: str, h: float = 70, w: float = 70) -> None:
        self.need(h + 8)
        self.c.setStrokeColor(INK)
        self.c.setDash(2, 2)
        self.c.rect(W - M - w, self.y - h, w, h, fill=0, stroke=1)
        self.c.setDash()
        self.c.setFont("Courier", 6)
        self.c.setFillColor(INK)
        self.c.drawCentredString(W - M - w / 2, self.y - h / 2, t(label))

    def watermark(self, s: str) -> None:
        self.c.saveState()
        self.c.setFillColor(ROSE)
        self.c.setFont("Helvetica-Bold", 56)
        self.c.translate(W / 2, H / 2)
        self.c.rotate(32)
        self.c.setFillAlpha(0.22)
        self.c.drawCentredString(0, 0, t(s))
        self.c.restoreState()

    def end(self) -> bytes:
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


def _route(itn: Itinerary, lab: Labeler) -> str:
    return " > ".join(lab.city_name(s.city) for s in sorted(itn.stays, key=lambda s: s.check_in))


def _who(brief: Brief) -> str:
    return f"{brief.adults} adult{'s' if brief.adults != 1 else ''}" + (f", {brief.children} child{'ren' if brief.children != 1 else ''}" if brief.children else "")


def itinerary_pdf(itn: Itinerary, brief: Brief, plan: DayPlan, costs: CostBreakdown, lab: Labeler, today: date) -> bytes:
    d = Doc("Trip itinerary")
    d.h1(_route(itn, lab))
    d.text(f"{plan.days[0].date.day} {plan.days[0].date:%B} to {plan.days[-1].date.day} {plan.days[-1].date:%B %Y} · {_who(brief)}", 11)
    d.text(f"Bookable total {inr(itn.total_cost)} (exact, from the inventory). Estimated extras about {inr(costs.estimate_total)}: food, local transport, visa fees, SIM. Prepared {today:%d %b %Y}.", 9)
    d.text("Every trip option is checked against 12 hard rules by an independent checker before it is shown.", 9)
    for day in plan.days:
        d.h2(f"{day.title} · {day.date.day} {day.date:%b}")
        if day.weather:
            d.text(f"Usually {round(day.weather['low_c'])}-{round(day.weather['high_c'])} C, rain on about {day.weather['rainy_days_pct']}% of days (NASA POWER, a guide not a forecast).", 8, "Courier")
        for b in day.blocks:
            if b.kind in ("free", "travel"):
                continue
            d.row([(f"{b.start:%H:%M}-{b.end:%H:%M}", 62), (b.title + (f" - {b.detail}" if b.detail and b.kind in ("flight", "checkin") else ""), W - 2 * M - 62)])
    d.gap(10)
    d.text(SIM, 8, "Courier")
    return d.end()


def visa_support_pdf(itn: Itinerary, brief: Brief, plan: DayPlan, cat: Catalog, lab: Labeler, booking: dict[str, Any] | None, today: date) -> bytes:
    items = {i["id"]: i for i in (booking or {}).get("items", [])}

    def conf(item_id: str) -> str:
        i = items.get(item_id)
        return f"CONFIRMED, ref {i.get('voucher') or i.get('hold_ref')}" if i and i.get("status") == "confirmed" else "PROVISIONAL (not booked)"

    d = Doc("Visa support itinerary", footer="Supporting document: check your consulate's own checklist. SIMULATED data.")
    d.h1("Travel itinerary for a visa application")
    d.text("Supporting document. Visa requirements differ by consulate and change; confirm what yours asks for. Provisional items are not bookings.", 9)
    d.h2("Travellers")
    for n in range(1, brief.adults + brief.children + 1):
        d.row([(f"Traveller {n}", 90), ("Name as in passport: ____________________", 230), ("Passport no.: ______________", 170)])
    d.h2("Purpose and dates")
    d.text(f"Tourism. Route: {_route(itn, lab)}. From {plan.days[0].date:%d %b %Y} to {plan.days[-1].date:%d %b %Y}. Prepared {today:%d %b %Y}.", 10)
    d.h2("Flights")
    d.row([("Date", 58), ("Flight", 100), ("Route", 125), ("Local times", 78), ("Status", 138)], 8, "Helvetica-Bold")
    for g in sorted(itn.flights, key=lambda g: g.dep_local):
        d.row([(f"{g.dep_local:%d %b %Y}", 58), (g.flight_id, 100), (f"{lab.city_name(g.origin)} > {lab.city_name(g.dest)}", 125),
               (f"{g.dep_local:%H:%M} > {g.arr_local:%H:%M}", 78), (conf(g.flight_id), 138)], 8)
    d.h2("Accommodation")
    d.row([("City", 62), ("Hotel", 150), ("Check in / out", 105), ("Rooms", 36), ("Status", 146)], 8, "Helvetica-Bold")
    for s in sorted(itn.stays, key=lambda s: s.check_in):
        d.row([(lab.city_name(s.city), 62), (lab.hotel_name(s.hotel_id), 150), (f"{s.check_in:%d %b} > {s.check_out:%d %b %Y}", 105),
               (str(s.rooms), 36), (conf(s.hotel_id), 146)], 8)
    d.h2("Day by day")
    for day in plan.days:
        main = [b.title for b in day.blocks if b.kind in ("flight", "checkin", "activity")]
        d.row([(f"Day {day.day_no}", 45), (f"{day.date:%d %b}", 45), ("; ".join(main) or "Free day", W - 2 * M - 90)], 9)
    d.gap(8)
    d.text("Travel medical insurance, proof of funds and a passport valid 3 months beyond departure are usually also required: see the Before-you-go tab.", 8)
    return d.end()


def wallet_pdf(itn: Itinerary, brief: Brief, cat: Catalog, lab: Labeler, booking: dict[str, Any]) -> bytes:
    d = Doc("Wallet: tickets and vouchers")
    items = {i["id"]: i for i in booking.get("items", [])}
    pages = 0

    def page(kind: str, title: str, lines: list[str], item_id: str) -> None:
        nonlocal pages
        i = items.get(item_id, {})
        confirmed = i.get("status") == "confirmed"
        if pages:
            d._page()
        pages += 1
        d.text(kind, 9, "Courier")
        d.h1(title)
        for ln in lines:
            d.text(ln, 11)
        d.gap(6)
        d.text(f"Booking {booking.get('id', '')} · item status: {i.get('status', 'quoted').upper()}", 10, "Courier")
        d.text(f"Reference: {(i.get('voucher') or i.get('hold_ref') or 'issued on confirmation')}", 10, "Courier")
        d.box("QR PLACEHOLDER", 90, 90)
        d.text("This is a simulated document. The QR area is a placeholder: no real code or ticket exists.", 8, "Courier")
        if not confirmed:
            d.watermark("PROVISIONAL")

    for g in sorted(itn.flights, key=lambda g: g.dep_local):
        page("E-TICKET", f"Flight {lab.city_name(g.origin)} > {lab.city_name(g.dest)}",
             [f"Departs {g.dep_local:%d %b %Y, %H:%M} local; arrives {g.arr_local:%H:%M} local.", f"Flight {g.flight_id} · {itn.travellers} traveller(s)"], g.flight_id)
    for s in sorted(itn.stays, key=lambda s: s.check_in):
        h = cat.hotel[s.hotel_id]
        page("HOTEL VOUCHER", lab.hotel_name(s.hotel_id),
             [f"{lab.city_name(s.city)} · {s.check_in:%d %b} to {s.check_out:%d %b %Y} · {s.rooms} room(s)", f"Check-in from {h.checkin_time:%H:%M}, check-out by {h.checkout_time:%H:%M}."], s.hotel_id)
    for a in sorted(itn.activities, key=lambda a: a.start_local):
        page("ACTIVITY TICKET", lab.activity_name(a.activity_id),
             [f"{lab.city_name(a.city)} · {a.start_local:%a %d %b %Y, %H:%M} to {a.end_local:%H:%M}", f"{itn.travellers} traveller(s)"], a.activity_id)
    for tr in itn.transfers:
        page("TRANSFER VOUCHER", f"{lab.city_name(tr.city)} airport {tr.kind}", [f"About {tr.duration_min} minutes by private car."], f"TR-{tr.city}-{tr.kind}")
    return d.end()


def quote_pdf(result: QuoteResult, itn: Itinerary, brief: Brief, plan: DayPlan, lab: Labeler) -> bytes:
    """Built ONLY from the client view, so it cannot contain the net cost, markup or commission."""
    c = result.client_view
    d = Doc("Quote", footer="Quote for illustration: SIMULATED inventory and prices.", brand=c.agency_name)
    d.h1(f"Quote {c.quote_no}")
    d.text(f"Prepared for {c.client_name} · valid until {c.valid_until:%d %b %Y}", 11)
    d.text(f"Trip: {_route(itn, lab)} · {plan.days[0].date:%d %b} to {plan.days[-1].date:%d %b %Y} · {_who(brief)}", 10)
    d.h2("Price")
    for ln in c.lines:
        d.row([(ln.label, W - 2 * M - 120), (inr(ln.amount), 120)], 10)
    d.row([("Total", W - 2 * M - 120), (inr(c.total), 120)], 11, "Helvetica-Bold")
    d.text(f"About {inr(c.per_person)} per person. Food, local transport and visa fees are not included.", 9)
    d.h2("What is included")
    for day in plan.days:
        main = [b.title for b in day.blocks if b.kind in ("flight", "activity")]
        if main:
            d.row([(f"Day {day.day_no}", 45), ("; ".join(main), W - 2 * M - 45)], 9)
    if c.notes:
        d.h2("Notes")
        d.text(c.notes, 10)
    d.h2("Approve this quote")
    d.text(f"Approval link (simulated): {c.approval_link}", 10, "Courier")
    d.text("Prices are held for the validity period above. SIMULATED: nothing is booked until you approve.", 9)
    return d.end()
