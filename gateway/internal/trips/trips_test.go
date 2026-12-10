package trips_test

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"sync"
	"testing"

	"surely/gateway/internal/audit"
	"surely/gateway/internal/booking"
	"surely/gateway/internal/saga"
	"surely/gateway/internal/trips"
)

// itinerary builds the subset of the solver's itinerary JSON the gateway reads.
func itinerary(flights, stays, acts []string) json.RawMessage {
	var parts []string
	var fl, st, ac []string
	total := 0
	for _, f := range flights {
		fl = append(fl, fmt.Sprintf(`{"flight_id":%q,"origin":"DEL","dest":"PAR","dep_local":"2027-06-10T08:00:00","price_per_pax":10000}`, f))
		total += 20000
	}
	for _, h := range stays {
		st = append(st, fmt.Sprintf(`{"hotel_id":%q,"city":"PAR","check_in":"2027-06-10","check_out":"2027-06-13","total":30000}`, h))
		total += 30000
	}
	for _, a := range acts {
		ac = append(ac, fmt.Sprintf(`{"activity_id":%q,"city":"PAR","day":"2027-06-11","price_per_pax":2000}`, a))
		total += 4000
	}
	parts = append(parts, `"travellers":2`, fmt.Sprintf(`"total_cost":%d`, total),
		`"flights":[`+strings.Join(fl, ",")+`]`, `"stays":[`+strings.Join(st, ",")+`]`,
		`"transfers":[]`, `"activities":[`+strings.Join(ac, ",")+`]`)
	return json.RawMessage("{" + strings.Join(parts, ",") + "}")
}

func proposal(flights, stays, acts []string) json.RawMessage {
	return json.RawMessage(`{"itinerary":` + string(itinerary(flights, stays, acts)) + `}`)
}

func booked(t *testing.T) (*trips.Service, *booking.Mock, trips.Booking) {
	t.Helper()
	sup := booking.NewMock()
	svc := trips.New(sup, audit.New())
	b, err := svc.Create(json.RawMessage(`{}`), itinerary([]string{"F1", "F2"}, []string{"H1"}, []string{"A1"}))
	if err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	if res, _, err := svc.Hold(ctx, b.ID, "h"); err != nil || res.Status != saga.StatusCompleted {
		t.Fatalf("hold: %v %+v", err, res)
	}
	if res, _, err := svc.Confirm(ctx, b.ID, "c"); err != nil || res.Status != saga.StatusCompleted {
		t.Fatalf("confirm: %v %+v", err, res)
	}
	got, _ := svc.Get(b.ID)
	return svc, sup, got
}

func TestHoldAndConfirmIssueAVoucherPerItem(t *testing.T) {
	_, sup, b := booked(t)

	if b.Status != trips.StatusConfirmed || len(b.Vouchers()) != 4 {
		t.Fatalf("status = %s, vouchers = %v", b.Status, b.Vouchers())
	}
	if sup.Effects("hold") != 4 || sup.Effects("confirm") != 4 {
		t.Fatalf("holds = %d, confirms = %d", sup.Effects("hold"), sup.Effects("confirm"))
	}
}

func TestApplyRepairSwapsOnlyWhatChanged(t *testing.T) {
	svc, sup, b := booked(t)

	res, got, err := svc.ApplyRepair(context.Background(), b.ID, "r1", proposal([]string{"F1", "F2"}, []string{"H2"}, nil))

	if err != nil || res.Status != saga.StatusCompleted {
		t.Fatalf("err = %v, result = %+v", err, res)
	}
	if sup.State("H1") != "cancelled" || sup.State("H2") != "confirmed" || sup.State("A1") != "cancelled" {
		t.Fatalf("H1=%s H2=%s A1=%s", sup.State("H1"), sup.State("H2"), sup.State("A1"))
	}
	if sup.State("F1") != "confirmed" || sup.Effects("hold") != 5 {
		t.Fatalf("kept flights must not be touched: F1=%s holds=%d", sup.State("F1"), sup.Effects("hold"))
	}
	if got.Status != trips.StatusConfirmed || len(got.Items) != 3 {
		t.Fatalf("booking = %s with %d items", got.Status, len(got.Items))
	}
}

func TestSupplierFailureMidSagaRollsBackToTheOriginalBooking(t *testing.T) {
	svc, sup, b := booked(t)
	sup.FailOn("confirm", "H2", nil) // the new hotel cannot be confirmed

	res, got, err := svc.ApplyRepair(context.Background(), b.ID, "r1", proposal([]string{"F1", "F2"}, []string{"H2"}, nil))

	if err != nil || res.Status != saga.StatusRolledBack {
		t.Fatalf("err = %v, status = %s", err, res.Status)
	}
	if sup.State("H1") != "confirmed" || sup.State("A1") != "confirmed" || sup.State("F1") != "confirmed" {
		t.Fatalf("original items must survive: H1=%s A1=%s F1=%s", sup.State("H1"), sup.State("A1"), sup.State("F1"))
	}
	if st := sup.State("H2"); st != "cancelled" {
		t.Fatalf("the half-made hold on H2 must be released, state = %q", st)
	}
	if got.Status != trips.StatusConfirmed || len(got.Items) != 4 {
		t.Fatalf("booking changed: %s with %d items", got.Status, len(got.Items))
	}
}

func TestFailureWhileCancellingOldItemsReinstatesWhatWasAlreadyCancelled(t *testing.T) {
	svc, sup, b := booked(t)
	sup.FailOn("cancel", "A1", nil) // the old activity (cancelled last of the removed items) will not cancel

	res, _, _ := svc.ApplyRepair(context.Background(), b.ID, "r1", proposal([]string{"F1", "F2"}, []string{"H2"}, nil))

	if res.Status != saga.StatusRolledBack {
		t.Fatalf("status = %s", res.Status)
	}
	if sup.State("H1") != "confirmed" || sup.State("A1") != "confirmed" {
		t.Fatalf("H1 must be reinstated: H1=%s A1=%s", sup.State("H1"), sup.State("A1"))
	}
	if sup.State("H2") == "confirmed" || sup.State("H2") == "held" {
		t.Fatalf("the new hotel must be released, state = %s", sup.State("H2"))
	}
}

func TestRetryAfterTheFaultClearsCompletesWithoutDoubleBooking(t *testing.T) {
	svc, sup, b := booked(t)
	ctx := context.Background()
	sup.FailOn("confirm", "H2", nil)
	first, _, _ := svc.ApplyRepair(ctx, b.ID, "r1", proposal([]string{"F1", "F2"}, []string{"H2"}, nil))
	sup.ClearFaults()

	second, got, err := svc.ApplyRepair(ctx, b.ID, "r1", proposal([]string{"F1", "F2"}, []string{"H2"}, nil))

	if first.Status != saga.StatusRolledBack || err != nil || second.Status != saga.StatusCompleted {
		t.Fatalf("first = %s, second = %s, err = %v", first.Status, second.Status, err)
	}
	if sup.State("H2") != "confirmed" || len(got.Vouchers()) != 3 {
		t.Fatalf("H2 = %s, vouchers = %v", sup.State("H2"), got.Vouchers())
	}
}

func TestRetryingAnAppliedRepairNeverDoubleBooks(t *testing.T) {
	svc, sup, b := booked(t)
	ctx := context.Background()
	p := proposal([]string{"F1", "F2"}, []string{"H2"}, nil)

	svc.ApplyRepair(ctx, b.ID, "same-key", p)
	holds, confirms := sup.Effects("hold"), sup.Effects("confirm")
	again, got, err := svc.ApplyRepair(ctx, b.ID, "same-key", p)

	if err != nil && !strings.Contains(err.Error(), "wrong state") {
		t.Fatalf("unexpected error: %v", err)
	}
	_ = again
	_ = got
	if sup.Effects("hold") != holds || sup.Effects("confirm") != confirms {
		t.Fatalf("a retry changed the supplier: holds %d->%d, confirms %d->%d",
			holds, sup.Effects("hold"), confirms, sup.Effects("confirm"))
	}
}

func TestConcurrentApplyOfOneKeyBooksExactlyOnce(t *testing.T) {
	svc, sup, b := booked(t)
	p := proposal([]string{"F1", "F2"}, []string{"H2"}, nil)
	var wg sync.WaitGroup
	for i := 0; i < 10; i++ {
		wg.Add(1)
		go func() { defer wg.Done(); svc.ApplyRepair(context.Background(), b.ID, "race", p) }()
	}
	wg.Wait()

	if sup.State("H2") != "confirmed" || sup.Effects("confirm") != 5 {
		t.Fatalf("H2 = %s, confirms = %d (4 original + 1 new)", sup.State("H2"), sup.Effects("confirm"))
	}
}

func TestCancelItemCompensatesOnFailure(t *testing.T) {
	svc, sup, b := booked(t)
	res, got, err := svc.CancelItem(context.Background(), b.ID, "A1", "k1")
	if err != nil || res.Status != saga.StatusCompleted || sup.State("A1") != "cancelled" {
		t.Fatalf("cancel: %v %+v A1=%s", err, res, sup.State("A1"))
	}
	if got.Status != trips.StatusConfirmed {
		t.Fatalf("a cancelled item must not change the booking status of the others: %s", got.Status)
	}
	sup.FailOn("cancel", "H1", nil)
	res, _, _ = svc.CancelItem(context.Background(), b.ID, "H1", "k2")
	if res.Status != saga.StatusRolledBack || sup.State("H1") != "confirmed" {
		t.Fatalf("failed cancel must leave H1 confirmed: %s %s", res.Status, sup.State("H1"))
	}
}

func TestActionsOnTheWrongStateAreRefused(t *testing.T) {
	svc := trips.New(booking.NewMock(), audit.New())
	b, _ := svc.Create(json.RawMessage(`{}`), itinerary([]string{"F1"}, nil, nil))

	if _, _, err := svc.Confirm(context.Background(), b.ID, "k"); err == nil {
		t.Fatal("confirming a booking that was never held must fail")
	}
	if _, _, err := svc.ApplyRepair(context.Background(), b.ID, "k", proposal([]string{"F9"}, nil, nil)); err == nil {
		t.Fatal("repairing an unconfirmed booking must fail")
	}
	if _, _, err := svc.Hold(context.Background(), "BK-9999", "k"); err == nil {
		t.Fatal("unknown booking must fail")
	}
}
