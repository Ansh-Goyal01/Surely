package qa_test

import (
	"encoding/json"
	"strings"
	"testing"

	"surely/gateway/internal/money"
	"surely/gateway/internal/qa"
	"surely/gateway/internal/trips"
)

func booking() trips.Booking {
	rome := json.RawMessage(`{"label":"Hotel Meridian Rome, 3 nights","free_until":"2027-05-27","non_refundable":false,"penalty_now":0,"amount":45000}`)
	paris := json.RawMessage(`{"label":"Hotel Aurora Paris, 3 nights","free_until":null,"non_refundable":true,"penalty_now":60000,"amount":60000}`)
	return trips.Booking{
		ID: "BK-0001", Status: "confirmed", Total: 240000, PoliciesAsOf: "2027-05-20",
		Items: []trips.Item{
			{ID: "H-ROM-1", Kind: "stay", City: "ROM", Label: "H-ROM-1 2027-06-10 to 2027-06-13", Amount: 45000, Status: "confirmed", Voucher: "VCH-1", Policy: rome},
			{ID: "H-PAR-0", Kind: "stay", City: "PAR", Label: "H-PAR-0 2027-06-13 to 2027-06-16", Amount: 60000, Status: "confirmed", Voucher: "VCH-2", Policy: paris},
			{ID: "F-DELROM", Kind: "flight", City: "DEL", Label: "DEL>ROM", Amount: 40000, Status: "confirmed", Voucher: "VCH-3"},
		},
	}
}

func TestJourneyFiveCancellationDeadlineIsGroundedInTheBooking(t *testing.T) {
	a := qa.Ask(booking(), "What's my hotel's cancellation deadline in Rome?")

	if !a.Grounded || !strings.Contains(a.Text, "27 May 2027") || !strings.Contains(a.Text, "Hotel Meridian Rome") {
		t.Fatalf("answer = %+v", a)
	}
	if strings.Contains(a.Text, "Paris") {
		t.Fatalf("a Rome question must not talk about Paris: %s", a.Text)
	}
	if len(a.Sources) == 0 || !strings.HasPrefix(a.Sources[0], "BK-0001.") {
		t.Fatalf("sources = %v", a.Sources)
	}
}

func TestNonRefundableStaysSayTheFullAmount(t *testing.T) {
	a := qa.Ask(booking(), "can I cancel my Paris hotel?")
	if !strings.Contains(a.Text, "non-refundable") || !strings.Contains(a.Text, money.INR(60000)) {
		t.Fatalf("answer = %s", a.Text)
	}
}

func TestInformationAbsentFromTheBookingIsSaidSo(t *testing.T) {
	// The wifi and parking questions name a hotel, which must not route them to the hotel list.
	for _, q := range []string{"Is breakfast included?", "what is the weather like in Rome", "cancellation deadline for my Kyoto hotel",
		"what is the wifi password at the hotel?", "does my hotel in Rome have parking?"} {
		a := qa.Ask(booking(), q)
		if a.Grounded || !strings.Contains(a.Text, "not in the booking") {
			t.Fatalf("%q -> grounded=%v %q", q, a.Grounded, a.Text)
		}
	}
}

func TestTotalsAndVouchersComeFromTheRecord(t *testing.T) {
	if a := qa.Ask(booking(), "what is the total cost?"); !strings.Contains(a.Text, "₹2,40,000") {
		t.Fatalf("total answer = %s", a.Text)
	}
	if a := qa.Ask(booking(), "give me my vouchers"); !strings.Contains(a.Text, "VCH-1") {
		t.Fatalf("voucher answer = %s", a.Text)
	}
}

func TestIndianNumberGrouping(t *testing.T) {
	for n, want := range map[int]string{0: "₹0", 999: "₹999", 1000: "₹1,000", 100000: "₹1,00,000", 12345678: "₹1,23,45,678", -2500: "-₹2,500"} {
		if got := money.INR(n); got != want {
			t.Fatalf("INR(%d) = %s, want %s", n, got, want)
		}
	}
}
