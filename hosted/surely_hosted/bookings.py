"""Bookings for the hosted demo: the gateway's trips, approvals, mock supplier and repair proposals, in Python.

This mirrors `gateway/internal/{trips,approval,booking,saga,qa}` closely enough for the planner's Bookings and
Live trip tabs: a booking goes quoted -> held -> confirmed through a mock supplier, every hold, booking, cancellation
and repair needs a one-use approval token bound to exactly one action on one resource, and a failed step rolls the
earlier ones back.

State lives in memory, but a serverless host runs many short-lived instances, so memory alone loses bookings and mixes
them up between instances. Every booking is therefore also returned as a *seal*: the whole record, compressed and
signed with a secret every instance shares. The browser keeps the seal for the bookings it made; when a request lands
on an instance that has never seen the booking, the browser hands the seal back and the instance restores the record
exactly as it was (a forged or edited seal is refused). Booking ids and supplier references are random, so two
instances never hand out the same id.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Callable

QUOTED, HELD, CONFIRMED, CANCELLED, PARTIAL = "quoted", "held", "confirmed", "cancelled", "partial"


class NotFound(Exception):
    pass


class WrongState(Exception):
    pass


class ApprovalRequired(Exception):
    pass


def inr(n: int) -> str:
    s = str(abs(int(n)))
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    return ("-" if n < 0 else "") + "₹" + ((head + "," + tail) if head else tail)


def shared_secret() -> tuple[bytes, bool]:
    """The signing secret for approvals and seals, and whether every instance of this deployment shares it.

    APPROVAL_SECRET wins. On Vercel without it, the secret is derived from the project id, which every instance of the
    project sees, so tokens and seals made on one instance verify on another. Locally (one process) a random secret is
    fine."""
    explicit = os.environ.get("APPROVAL_SECRET", "")
    if explicit:
        return explicit.encode(), True
    stable = next((os.environ[k] for k in ("VERCEL_PROJECT_ID", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_GIT_REPO_ID")
                   if os.environ.get(k)), "")
    if stable:
        return hashlib.sha256(b"surely-demo-secret:" + stable.encode()).digest(), True
    return secrets.token_bytes(32), False


SECRET, SECRET_SHARED = shared_secret()


class BadSeal(Exception):
    pass


def seal(record: dict) -> str:
    """A signed, compressed copy of a record that any instance with the shared secret can restore."""
    raw = zlib.compress(json.dumps(record, separators=(",", ":"), sort_keys=True).encode(), 9)
    body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{body}.{hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()}"


def unseal(token: str) -> dict:
    body, _, sig = (token or "").partition(".")
    if not body or not sig or not hmac.compare_digest(sig, hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()):
        raise BadSeal("this saved booking could not be verified")
    try:
        out = json.loads(zlib.decompress(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))))
    except (ValueError, zlib.error) as exc:
        raise BadSeal("this saved booking could not be read") from exc
    if not isinstance(out, dict):
        raise BadSeal("this saved booking could not be read")
    return out


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")




def _newer(a: dict, b: dict) -> bool:
    """Whether copy ``a`` should replace copy ``b``: the higher revision; at the same revision (two instances changed
    the same copy) the later change, then a fixed order, so every instance settles on the same copy."""
    ka = (int(a.get("rev", 0)), str(a.get("updated_at", "")), seal(a))
    kb = (int(b.get("rev", 0)), str(b.get("updated_at", "")), seal(b))
    return ka > kb


# ---- approvals: one-use, scoped, signed tokens --------------------------------------------------------------------
class Approvals:
    def __init__(self, secret: bytes | None = None, ttl_s: int = 600) -> None:
        self.secret = secret or SECRET
        self.ttl = ttl_s
        self.spent: set[str] = set()
        self.lock = threading.Lock()

    def _sign(self, payload: str) -> str:
        return hmac.new(self.secret, payload.encode(), hashlib.sha256).hexdigest()

    def issue(self, action: str, resource: str, by: str) -> tuple[str, int]:
        exp = int(time.time()) + self.ttl
        raw = json.dumps({"a": action, "r": resource, "by": by, "exp": exp, "n": secrets.token_hex(8)}, separators=(",", ":"))
        payload = base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
        return f"{payload}.{self._sign(payload)}", exp

    def verify(self, token: str, action: str, resource: str) -> str:
        return self.check(token, action, resource)["by"]

    def check(self, token: str, action: str, resource: str) -> dict:
        """Verify a token and spend it; returns its claims (``n`` is the one-use nonce)."""
        if not token or not token.strip():
            raise ApprovalRequired("approval token required")
        payload, _, sig = token.partition(".")
        if not sig or not hmac.compare_digest(sig, self._sign(payload)):
            raise ApprovalRequired("approval token is not valid")
        try:
            c = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        except ValueError as exc:
            raise ApprovalRequired("approval token is not valid") from exc
        if c["a"] != action or c["r"] != resource:
            raise ApprovalRequired("approval token is for a different action or resource")
        if time.time() > c["exp"]:
            raise ApprovalRequired("approval token has expired")
        with self.lock:
            if c["n"] in self.spent:
                raise ApprovalRequired("approval token was already used")
            self.spent.add(c["n"])
        return c

    def seed(self, nonces: list[str]) -> None:
        """Mark tokens as spent that another instance already accepted (carried inside a sealed booking)."""
        with self.lock:
            for n in nonces:  # {"n", "exp"} entries; bare strings from seals saved before expiries were kept
                nonce = n.get("n") if isinstance(n, dict) else n
                if isinstance(nonce, str):
                    self.spent.add(nonce)

    def reset(self) -> None:
        with self.lock:
            self.spent = set()


# ---- the mock supplier: holds, vouchers, cancellations -------------------------------------------------------------
class Supplier:
    def __init__(self) -> None:
        self.seq = 0
        self.lock = threading.Lock()
        self.done: dict[str, Any] = {}  # idempotency: the same key returns the same receipt

    def _next(self, key: str, fmt: str) -> str:
        with self.lock:
            if key in self.done:
                return self.done[key]
            self.seq += 1
            # random, not a counter: a counter restarts on every serverless instance and would repeat references
            self.done[key] = fmt % secrets.token_hex(3).upper()
            return self.done[key]

    def hold(self, key: str, item_id: str) -> str:
        return self._next(key, "HOLD-%s")

    def confirm(self, key: str, hold_ref: str) -> str:
        return self._next(key, "VCH-%s")

    def cancel(self, key: str, item_id: str) -> None:
        return None

    def reset(self) -> None:
        with self.lock:
            self.seq, self.done = 0, {}


# ---- a saga: do each step, undo the done ones in reverse if one fails ----------------------------------------------
@dataclass
class Step:
    name: str
    do: Callable[[], None]
    undo: Callable[[], None]


def run_saga(key: str, steps: list[Step]) -> dict:
    done: list[Step] = []
    trail: list[dict] = []
    for st in steps:
        try:
            st.do()
            done.append(st)
            trail.append({"event": "done", "step": st.name})
        except Exception as exc:  # noqa: BLE001 - any supplier failure rolls back
            trail.append({"event": "failed", "step": st.name, "err": str(exc)})
            for d in reversed(done):
                try:
                    d.undo()
                    trail.append({"event": "undone", "step": d.name})
                except Exception as uexc:  # noqa: BLE001
                    return {"key": key, "status": "rollback_failed", "completed": [s.name for s in done], "error": str(uexc), "trail": trail}
            return {"key": key, "status": "rolled_back", "completed": [], "error": str(exc), "trail": trail}
    return {"key": key, "status": "completed", "completed": [s.name for s in done], "trail": trail}


# ---- bookings ------------------------------------------------------------------------------------------------------
def parse_items(itn: dict) -> tuple[list[dict], int]:
    pax = itn.get("travellers", 1)
    items: list[dict] = []
    for f in itn.get("flights", []):
        items.append({"id": f["flight_id"], "kind": "flight", "city": f["origin"], "status": QUOTED,
                      "label": f"{f['origin']}>{f['dest']} {f['dep_local']}", "amount": f["price_per_pax"] * pax})
    for s in itn.get("stays", []):
        items.append({"id": s["hotel_id"], "kind": "stay", "city": s["city"], "status": QUOTED,
                      "label": f"{s['hotel_id']} {s['check_in']} to {s['check_out']}", "amount": s["total"]})
    for t in itn.get("transfers", []):
        items.append({"id": f"TR-{t['city']}-{t['kind']}", "kind": "transfer", "city": t["city"], "status": QUOTED,
                      "label": f"{t['kind']} transfer {t['city']}", "amount": t["price"]})
    for a in itn.get("activities", []):
        items.append({"id": a["activity_id"], "kind": "activity", "city": a["city"], "status": QUOTED,
                      "label": f"{a['activity_id']} on {a['day']}", "amount": a["price_per_pax"] * pax})
    if not items:
        raise ValueError("itinerary has no bookable items")
    return items, itn.get("total_cost", 0)


def refresh(b: dict) -> None:
    seen = {it["status"] for it in b["items"]}
    if len(seen) == 1:
        b["status"] = next(iter(seen))
        return
    seen.discard(CANCELLED)
    b["status"] = next(iter(seen)) if len(seen) == 1 else PARTIAL


@dataclass
class Bookings:
    supplier: Supplier = field(default_factory=Supplier)
    bookings: dict[str, dict] = field(default_factory=dict)
    seq: int = 0
    attempts: dict[str, int] = field(default_factory=dict)
    lock: threading.RLock = field(default_factory=threading.RLock)

    def create(self, spec: dict, itn: dict) -> dict:
        items, total = parse_items(itn)
        with self.lock:
            self.seq += 1
            bid = f"BK-{secrets.token_hex(4).upper()}"  # random: instances never collide, a stale id never matches
            while bid in self.bookings:
                bid = f"BK-{secrets.token_hex(4).upper()}"
            b = {"id": bid, "status": QUOTED, "spec": spec, "itinerary": itn, "items": items,
                 "total": total, "synthetic": True, "created_at": _now(), "rev": 1}
            self.bookings[b["id"]] = b
            return self.get(bid)

    def get(self, bid: str) -> dict:
        """A copy of the booking with its seal attached, so the caller can keep it."""
        with self.lock:
            if bid not in self.bookings:
                raise NotFound("booking not found")
            out = json.loads(json.dumps(self.bookings[bid]))
            out["seal"] = seal(self.bookings[bid])
            return out

    def restore(self, token: str) -> dict:
        """Load a sealed booking into this instance (keeping whichever copy is newer) and return it."""
        rec = unseal(token)
        if not isinstance(rec.get("id"), str) or not rec["id"].startswith("BK-") or not isinstance(rec.get("items"), list):
            raise BadSeal("this saved booking is not a booking")
        with self.lock:
            have = self.bookings.get(rec["id"])
            if have is None or _newer(rec, have):
                self.bookings[rec["id"]] = rec
            return self.get(rec["id"])

    def mark_spent(self, bid: str, claims: dict) -> None:
        """Keep the approvals used on this booking inside it until they expire, so a cold instance that restores any
        later copy refuses the same token again. An expired token is refused anyway, so it is dropped, which keeps the
        list short without ever forgetting one that still works. (A replay against an older copy still needs shared
        storage to stop; see DECISIONS.)"""
        now = time.time()
        with self.lock:
            b = self.live(bid)
            kept = [e for e in b.get("spent", []) if not isinstance(e, dict) or e.get("exp", 0) >= now]
            b["spent"] = kept + [{"n": claims["n"], "exp": int(claims["exp"])}]

    def _bump(self, b: dict) -> None:
        b["rev"] = int(b.get("rev", 0)) + 1
        b["updated_at"] = _now()

    def live(self, bid: str) -> dict:
        if bid not in self.bookings:
            raise NotFound("booking not found")
        return self.bookings[bid]

    def set_policies(self, bid: str, policies: dict[str, dict], as_of: str) -> None:
        with self.lock:
            b = self.live(bid)
            for it in b["items"]:
                if it["id"] in policies:
                    it["policy"] = policies[it["id"]]
            b["policies_as_of"] = as_of
            self._bump(b)

    def _key(self, saga: str) -> Callable[[str, str], str]:
        self.attempts[saga] = self.attempts.get(saga, 0) + 1
        n = self.attempts[saga]
        return lambda op, item: f"{saga}#{n}:{op}:{item}"

    def _need(self, b: dict, want: str) -> None:
        if b["status"] != want:
            raise WrongState(f"booking is in the wrong state for this action: booking is {b['status']}, need {want}")

    def hold(self, bid: str, key: str) -> tuple[dict, dict]:
        with self.lock:
            b = self.live(bid)
            self._need(b, QUOTED)
            k = self._key(f"hold:{bid}:{key}")
            steps = []
            for it in b["items"]:
                def do(it=it):
                    it["hold_ref"], it["status"] = self.supplier.hold(k("hold", it["id"]), it["id"]), HELD

                def undo(it=it):
                    self.supplier.cancel(k("unhold", it["id"]), it["id"])
                    it["status"], it["hold_ref"] = QUOTED, ""
                steps.append(Step(f"hold {it['id']}", do, undo))
            res = run_saga(f"hold:{bid}:{key}", steps)
            refresh(b)
            if b["status"] == HELD:
                b["held_at"] = _now()
            self._bump(b)
            return res, self.get(bid)

    def confirm(self, bid: str, key: str) -> tuple[dict, dict]:
        with self.lock:
            b = self.live(bid)
            self._need(b, HELD)
            k = self._key(f"confirm:{bid}:{key}")
            steps = []
            for it in b["items"]:
                def do(it=it):
                    it["voucher"], it["status"] = self.supplier.confirm(k("confirm", it["id"]), it.get("hold_ref", "")), CONFIRMED

                def undo(it=it):
                    self.supplier.cancel(k("unconfirm", it["id"]), it["id"])
                    it["status"], it["hold_ref"], it["voucher"] = QUOTED, "", ""
                steps.append(Step(f"confirm {it['id']}", do, undo))
            res = run_saga(f"confirm:{bid}:{key}", steps)
            refresh(b)
            if b["status"] == CONFIRMED:
                b["booked_at"] = _now()
            self._bump(b)
            return res, self.get(bid)

    def cancel_item(self, bid: str, item_id: str, key: str) -> tuple[dict, dict]:
        with self.lock:
            b = self.live(bid)
            it = next((i for i in b["items"] if i["id"] == item_id and i["status"] in (CONFIRMED, HELD)), None)
            if it is None:
                raise WrongState(f"booking is in the wrong state for this action: no active item {item_id}")
            before = it["status"]
            k = self._key(f"cancel:{bid}:{item_id}:{key}")

            def do():
                self.supplier.cancel(k("cancel", item_id), item_id)
                it["status"] = CANCELLED

            def undo():
                it["status"] = before
            res = run_saga(f"cancel:{bid}:{item_id}:{key}", [Step(f"cancel {item_id}", do, undo)])
            refresh(b)
            self._bump(b)
            return res, self.get(bid)

    def apply_repair(self, bid: str, key: str, proposal: dict) -> tuple[dict, dict]:
        with self.lock:
            b = self.live(bid)
            itn = proposal.get("itinerary")
            if not itn:
                raise ValueError("proposal has no itinerary")
            new_items, new_total = parse_items(itn)
            self._need(b, CONFIRMED)
            in_new = {i["id"] for i in new_items}
            in_old = {i["id"] for i in b["items"]}
            keep = [i for i in b["items"] if i["id"] in in_new]
            removes = [i for i in b["items"] if i["id"] not in in_new and i["status"] in (CONFIRMED, HELD)]
            adds = [i for i in new_items if i["id"] not in in_old]
            k = self._key(f"repair:{bid}:{key}")
            steps: list[Step] = []
            for a in adds:
                steps.append(Step(f"hold {a['id']}", lambda a=a: a.update(status=HELD, hold_ref=self.supplier.hold(k("hold", a["id"]), a["id"])),
                                  lambda a=a: self.supplier.cancel(k("unhold", a["id"]), a["id"])))
            for a in adds:
                steps.append(Step(f"confirm {a['id']}", lambda a=a: a.update(status=CONFIRMED, voucher=self.supplier.confirm(k("confirm", a["id"]), a["hold_ref"])),
                                  lambda a=a: self.supplier.cancel(k("unconfirm", a["id"]), a["id"])))
            for r in removes:
                steps.append(Step(f"cancel {r['id']}", lambda r=r: self.supplier.cancel(k("cancel", r["id"]), r["id"]), lambda: None))
            prev = json.loads(json.dumps({"items": b["items"], "itinerary": b["itinerary"], "total": b["total"]}))

            def commit():
                b["items"] = keep + adds
                b["itinerary"], b["total"] = itn, new_total

            def uncommit():
                b.update(prev)
            steps.append(Step("commit", commit, uncommit))
            res = run_saga(f"repair:{bid}:{key}", steps)
            refresh(b)
            self._bump(b)
            return res, self.get(bid)

    def reset(self) -> None:
        with self.lock:
            self.bookings, self.attempts, self.seq = {}, {}, 0
            self.supplier.reset()


# ---- answers about one booking, from the booking record only -------------------------------------------------------
NOT_IN_BOOKING = "That is not in the booking record."
UNRECORDED = ("wifi", "wi-fi", "password", "breakfast", "parking", "swimming pool", "gym", "dress code", "room number", "phone number")
CITY_NAMES = {"paris": "PAR", "rome": "ROM", "florence": "FLR", "barcelona": "BCN", "amsterdam": "AMS", "prague": "PRG",
              "vienna": "VIE", "istanbul": "IST", "dubai": "DXB", "bali": "DPS", "kyoto": "KYO", "singapore": "SIN", "delhi": "DEL"}


def _pretty(d: str | None) -> str:
    try:
        x = date.fromisoformat(str(d)[:10])
        return f"{x.day} {x:%B %Y}"
    except (TypeError, ValueError):
        return str(d)


def ask(b: dict, question: str) -> dict:
    q = question.lower()
    city = next((code for name, code in CITY_NAMES.items() if name in q), "")
    has = lambda *ws: any(w in q for w in ws)  # noqa: E731
    if has(*UNRECORDED):
        return {"text": NOT_IN_BOOKING + " The booking records no such detail.", "grounded": False, "sources": []}
    if has("cancel", "refund", "deadline", "lcd", "free until"):
        flights, hotels = "flight" in q, ("hotel" in q or "stay" in q or "flight" not in q)
        lines, src = [], []
        for it in b["items"]:
            if not ((hotels and it["kind"] == "stay") or (flights and it["kind"] == "flight" and not hotels)) or (city and it.get("city") != city):
                continue
            p = it.get("policy")
            if not p:
                lines.append(f"{it['label']}: the booking does not record a cancellation policy.")
                continue
            name = p.get("label") or it["label"]
            src.append(f"{b['id']}.{it['id']}.policy")
            if p.get("non_refundable"):
                lines.append(f"{name} is non-refundable: cancelling costs the full {inr(p.get('amount', 0))}.")
            elif p.get("free_until"):
                lines.append(f"{name} can be cancelled free of charge until {_pretty(p['free_until'])}. If cancelled as of "
                             f"{_pretty(b.get('policies_as_of'))} it would cost {inr(p.get('penalty_now', 0))}.")
            else:
                lines.append(f"{name}: cancelling as of {_pretty(b.get('policies_as_of'))} would cost {inr(p.get('penalty_now', 0))}.")
        if not lines:
            return {"text": f"There is no such item{' in ' + city if city else ''} in this booking. {NOT_IN_BOOKING}", "grounded": False, "sources": []}
        return {"text": " ".join(sorted(lines)), "grounded": True, "sources": src}
    if has("voucher", "confirmation", "confirm"):
        v = {i["id"]: i["voucher"] for i in b["items"] if i.get("voucher") and i["status"] == CONFIRMED}
        if not v:
            return {"text": f"No vouchers have been issued yet: the booking is {b['status']}.", "grounded": True, "sources": [f"{b['id']}.status"]}
        return {"text": "Vouchers: " + "; ".join(f"{k}: {v[k]}" for k in sorted(v)) + ".", "grounded": True, "sources": [f"{b['id']}.vouchers"]}
    if has("total", "cost", "price", "paid", "how much"):
        return {"text": f"The booking total is {inr(b['total'])} ({len(b['items'])} items).", "grounded": True, "sources": [f"{b['id']}.total"]}

    def kind(k: str, title: str, match_city: bool = False) -> dict:
        rows = [i for i in b["items"] if i["kind"] == k and (not match_city or not city or i.get("city") == city)]
        if not rows:
            return {"text": f"The booking has no {title.lower()}. {NOT_IN_BOOKING}", "grounded": False, "sources": []}
        text = "; ".join(i["label"] + (f" in {i['city']}" if k == "stay" else "") for i in rows)
        return {"text": f"{title}: {text}.", "grounded": True, "sources": [f"{b['id']}.{i['id']}" for i in rows]}
    if has("hotel", "stay", "sleep", "where"):
        return kind("stay", "Hotels", match_city=True)
    if has("flight", "fly", "depart", "airline"):
        return kind("flight", "Flights")
    if has("activit", "tour", "class"):
        return kind("activity", "Activities")
    return {"text": NOT_IN_BOOKING + " I can answer about cancellation deadlines, hotels, flights, activities, vouchers and the total.",
            "grounded": False, "sources": []}
