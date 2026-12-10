// Package qa answers questions about a reservation using ONLY the booking record. When the
// record does not contain the answer it says so; it never guesses.
package qa

import (
	"encoding/json"
	"fmt"
	"sort"
	"strings"
	"time"

	"surely/gateway/internal/llm"
	"surely/gateway/internal/money"
	"surely/gateway/internal/trips"
)

const notInBooking = "That is not in the booking record."

// unrecorded are details a booking never stores. Asking about one is answered "not in the booking" even when the
// question also names a hotel or a flight.
var unrecorded = []string{"wifi", "wi-fi", "password", "breakfast", "parking", "swimming pool", "gym", "dress code", "room number", "phone number"}

type Answer struct {
	Text     string   `json:"text"`
	Grounded bool     `json:"grounded"`
	Sources  []string `json:"sources"`
}

type policy struct {
	Label         string `json:"label"`
	FreeUntil     string `json:"free_until"`
	NonRefundable bool   `json:"non_refundable"`
	PenaltyNow    int    `json:"penalty_now"`
	Amount        int    `json:"amount"`
}

func has(q string, words ...string) bool {
	for _, w := range words {
		if strings.Contains(q, w) {
			return true
		}
	}
	return false
}

func cityOf(q string) string {
	for name, code := range llm.DefaultCityNames {
		if strings.Contains(q, name) {
			return code
		}
	}
	return ""
}

func prettyDate(s string) string {
	if t, err := time.Parse("2006-01-02", s); err == nil {
		return t.Format("2 January 2006")
	}
	return s
}

// Ask answers `question` from booking `b`.
func Ask(b trips.Booking, question string) Answer {
	q, city := strings.ToLower(question), cityOf(strings.ToLower(question))
	switch {
	case has(q, unrecorded...):
		// A question that merely mentions a hotel but asks for something the booking never stores must not
		// be answered with an unrelated, true-but-irrelevant list.
		return Answer{Text: notInBooking + " The booking records no such detail.", Sources: []string{}}
	case has(q, "cancel", "refund", "deadline", "lcd", "free until"):
		return cancellation(b, city, strings.Contains(q, "flight"), strings.Contains(q, "hotel") || strings.Contains(q, "stay") || !strings.Contains(q, "flight"))
	case has(q, "voucher", "confirmation", "confirm"):
		return vouchers(b)
	case has(q, "total", "cost", "price", "paid", "how much"):
		return Answer{Text: fmt.Sprintf("The booking total is %s (%d items).", money.INR(b.Total), len(b.Items)),
			Grounded: true, Sources: []string{b.ID + ".total"}}
	case has(q, "hotel", "stay", "sleep", "where"):
		return stays(b, city)
	case has(q, "flight", "fly", "depart", "airline"):
		return kind(b, "flight", "Flights")
	case has(q, "activit", "tour", "class"):
		return kind(b, "activity", "Activities")
	}
	return Answer{Text: notInBooking + " I can answer about cancellation deadlines, hotels, flights, activities, vouchers and the total.", Sources: []string{}}
}

func cancellation(b trips.Booking, city string, flights, hotels bool) Answer {
	var lines, src []string
	for _, it := range b.Items {
		isStay, isFlight := it.Kind == "stay", it.Kind == "flight"
		if !((hotels && isStay) || (flights && isFlight && !hotels)) || (city != "" && it.City != city) {
			continue
		}
		var p policy
		if json.Unmarshal(it.Policy, &p) != nil || it.Policy == nil {
			lines = append(lines, fmt.Sprintf("%s: the booking does not record a cancellation policy.", it.Label))
			continue
		}
		name := p.Label
		if name == "" {
			name = it.Label
		}
		src = append(src, b.ID+"."+it.ID+".policy")
		switch {
		case p.NonRefundable:
			lines = append(lines, fmt.Sprintf("%s is non-refundable: cancelling costs the full %s.", name, money.INR(p.Amount)))
		case p.FreeUntil != "":
			lines = append(lines, fmt.Sprintf("%s can be cancelled free of charge until %s. If cancelled as of %s it would cost %s.",
				name, prettyDate(p.FreeUntil), prettyDate(b.PoliciesAsOf), money.INR(p.PenaltyNow)))
		default:
			lines = append(lines, fmt.Sprintf("%s: cancelling as of %s would cost %s.", name, prettyDate(b.PoliciesAsOf), money.INR(p.PenaltyNow)))
		}
	}
	if len(lines) == 0 {
		where := ""
		if city != "" {
			where = " in " + strings.ToUpper(city)
		}
		return Answer{Text: "There is no such item" + where + " in this booking. " + notInBooking, Sources: []string{}}
	}
	sort.Strings(lines)
	return Answer{Text: strings.Join(lines, " "), Grounded: true, Sources: src}
}

func stays(b trips.Booking, city string) Answer {
	var lines, src []string
	for _, it := range b.Items {
		if it.Kind == "stay" && (city == "" || it.City == city) {
			lines = append(lines, it.Label+" in "+it.City)
			src = append(src, b.ID+"."+it.ID)
		}
	}
	if len(lines) == 0 {
		return Answer{Text: "No hotel stay matching that is in the booking. " + notInBooking, Sources: []string{}}
	}
	return Answer{Text: "Hotels: " + strings.Join(lines, "; ") + ".", Grounded: true, Sources: src}
}

func kind(b trips.Booking, k, title string) Answer {
	var lines, src []string
	for _, it := range b.Items {
		if it.Kind == k {
			lines = append(lines, it.Label)
			src = append(src, b.ID+"."+it.ID)
		}
	}
	if len(lines) == 0 {
		return Answer{Text: "The booking has no " + strings.ToLower(title) + ". " + notInBooking, Sources: []string{}}
	}
	return Answer{Text: title + ": " + strings.Join(lines, "; ") + ".", Grounded: true, Sources: src}
}

func vouchers(b trips.Booking) Answer {
	v := b.Vouchers()
	if len(v) == 0 {
		return Answer{Text: "No vouchers have been issued yet: the booking is " + b.Status + ".", Grounded: true, Sources: []string{b.ID + ".status"}}
	}
	ids := make([]string, 0, len(v))
	for id := range v {
		ids = append(ids, id)
	}
	sort.Strings(ids)
	var parts []string
	for _, id := range ids {
		parts = append(parts, id+": "+v[id])
	}
	return Answer{Text: "Vouchers: " + strings.Join(parts, "; ") + ".", Grounded: true, Sources: []string{b.ID + ".vouchers"}}
}
