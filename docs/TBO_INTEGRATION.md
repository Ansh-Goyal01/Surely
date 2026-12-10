# Plugging Surely into TBO's live APIs

Surely already talks to TBO the way TBO's own documentation describes: the same method names, in the same order,
with the same post-booking limits (no push notifications, cancellations processed by Ops). Today it talks to a
mock of those APIs (`tbosim/`, see [TBO_MOCK.md](TBO_MOCK.md)). This page lists **everything** that has to be mapped
to run on the real ones.

## One seam

Every supplier call after the solver goes through one class, `TBOClient` in
[`solver/surely_solver/watch/client.py`](../solver/surely_solver/watch/client.py). The engine never builds a TBO request
itself. Going live means:

1. Point `TBO_URL` at TBO's endpoints (one per product: Air, Hotel, Sightseeing).
2. Use TBO's authentication: the Air API's `Authenticate` TokenId (already used), and the Hotel API's credentials.
3. Map the fields in the table below where TBO's live responses nest or name them differently from the mock.
4. Map the status values at the end of this page to TBO's status codes.

The cadence, the risk score, the repair solver, the checker, the platform rules and every screen stay as they are.

## The complete contract

The table is generated from [`solver/surely_solver/watch/contract.py`](../solver/surely_solver/watch/contract.py), and
[`solver/tests/test_tbo_contract.py`](../solver/tests/test_tbo_contract.py) keeps it complete: it runs the whole
post-booking journey (book, watch, a price-drop rebook, an upgrade, a traveller's activity, a cancelled flight and its
fix) against the mock, records every supplier call, and fails if Surely calls a method, sends a field or reads a field
that is not listed here.

Paths: `a.b` is a key, `[0]` the first element, `[]` every element of a list. Field names are the mock's; where TBO's
live schema differs (for example, segment times sit under `Origin.DepTime` and `Destination.ArrTime` in the Air API), the
mapping goes in `TBOClient`.

| Product | TBO method | Mock endpoint | When Surely calls it | Fields sent | Fields read |
|---|---|---|---|---|---|
| Air | Authenticate | `/air/Authenticate` | once per session | `ClientId`, `UserName`, `Password` | `TokenId` |
| Air | Search | `/air/Search` | booking: find the exact flight the solver chose | `TokenId`, `AdultCount`, `ChildCount`, `JourneyType`, `Segments[].Origin`, `Segments[].Destination`, `Segments[].PreferredDepartureTime` | `Response.Results[0][].ResultIndex`, `Response.Results[0][].Segments[0][0].FlightId` |
| Air | FareQuote | `/air/FareQuote` | booking: re-price and learn LCC or not, refundable or not | `TokenId`, `ResultIndex`, `PaxCount` | `Response.Results.IsLCC`, `Response.Results.IsRefundable` |
| Air | Book | `/air/Book` | booking, non-LCC fares: hold the seat | `TokenId`, `ResultIndex`, `PaxCount` | `Response.Response.BookingId` |
| Air | Ticket | `/air/Ticket` | booking: issue the ticket (LCC directly, non-LCC after Book) | `TokenId`, `PaxCount`, `ResultIndex`, `BookingId` | `Response.Response.BookingId`, `Response.Response.PNR`, `Response.Response.TotalFare` |
| Air | GetBookingDetails | `/air/GetBookingDetails` | watching: the only way to see a retime or an airline cancellation | `TokenId`, `BookingId` | `Response.FlightItinerary.Status`, `Response.FlightItinerary.Segments[0].FlightStatus`, `Response.FlightItinerary.Segments[0].DepTime`, `Response.FlightItinerary.Segments[0].ArrTime` |
| Air | SendChangeRequest | `/air/SendChangeRequest` | applying a fix: cancel a flight (processed by TBO Ops) | `TokenId`, `BookingId`, `RequestType`, `CancellationType`, `Remarks` | `Response.TicketCRInfo[0].ChangeRequestId` |
| Air | GetChangeRequestStatus | `/air/GetChangeRequest` | applying a fix: wait until Ops has processed the cancellation | `TokenId`, `ChangeRequestId` | `Response.ChangeRequestStatus`, `Response.CancellationCharge` |
| Hotel | Search | `/hotel/Search` | booking (one hotel) and watching (one city-wide search: price drops and upgrades) | `CheckIn`, `CheckOut`, `HotelCodes`, `CityCode`, `GuestNationality`, `PaxRooms[].Adults`, `PaxRooms[].Children`, `IsDetailedResponse` | `HotelResult[].HotelCode`, `HotelResult[].Rooms[0].BookingCode`, `HotelResult[].Rooms[0].TotalFare`, `HotelResult[].Rooms[0].PublishedFare` |
| Hotel | PreBook | `/hotel/PreBook` | booking and rebooking: the live price and cancellation terms | `BookingCode`, `PaymentMode` | `HotelResult[0].Rooms[0].BookingCode`, `HotelResult[0].Rooms[0].TotalFare`, `HotelResult[0].Rooms[0].IsRefundable`, `HotelResult[0].Rooms[0].LastCancellationDeadline` |
| Hotel | Book | `/hotel/Book` | booking and rebooking (always book the new room before releasing the old one) | `BookingCode`, `TotalFare`, `ClientReferenceId`, `BookingType`, `PaymentMode` | `BookingId`, `ConfirmationNumber`, `TotalFare` |
| Hotel | BookingDetail | `/hotel/BookingDetail` | watching: supplier cancellations and reconfirmation | `BookingId` | `BookingDetail.BookingStatus`, `BookingDetail.SupplierReconfirmation` |
| Hotel | Cancel | `/hotel/Cancel` | applying a fix or a price-drop rebook: release the old room | `BookingId` | `CancellationCharge` |
| Sightseeing | Book | `/sightseeing/Book` | booking an activity, and the traveller app's one-tap bookings | `ActivityCode`, `Date`, `PaxCount` | `BookingId`, `TotalFare` |
| Sightseeing | Cancel | `/sightseeing/Cancel` | applying a fix that drops an activity | `BookingId` | `CancellationCharge` |

## Status values Surely reacts to

| Where | Values the mock returns | What Surely does |
|---|---|---|
| Air booking `Status` | `CancelledByAirline` | Raises a cancelled-flight issue and solves a fix (airline-initiated, so rebooking is free) |
| Air segment `FlightStatus` | `Cancelled` | Same as above |
| Air segment `DepTime` / `ArrTime` | any change from the booked time | Re-checks every connection (H1 to H4); safe retimes are accepted by platform rule, breaking ones get a fix |
| Hotel `BookingStatus` | `CancelledBySupplier` | Raises a supplier-cancelled issue and solves a replacement |
| Hotel `SupplierReconfirmation` | `Confirmed`, `Failed` | A failure a week before arrival raises an issue with a replacement |
| Air change request `ChangeRequestStatus` | `Pending`, `Processed` | Waits for Ops before recording the cancellation charge |

## What the live APIs add that the mock does not

- **Real cancellation charges and refund timelines** (the mock follows TBO's published rules, see TBO_MOCK.md A-TBO-4 and A-TBO-5).
- **Rate limits and per-call pricing.** Surely's cadence already spends calls where risk is (76% fewer than checking daily in
  the simulation); the per-call prices it uses are illustrative.
- **Transfers.** Not mocked; noted on each trip.

## Try it against the mock

```
uv run --package surely-tbosim uvicorn surely_tbosim.app:app --port 8010
uv run --package surely-solver pytest solver/tests/test_tbo_contract.py
```
