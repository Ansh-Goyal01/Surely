package core

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
)

// ErrNotValid means a trip did not pass the independent checker, so it cannot be stored or booked.
var ErrNotValid = errors.New("this trip does not pass the independent checker")

// Register stores itineraries the workspace produced (diverse options, or the result of an edit) as quoted bookings.
// Each one is re-checked by the independent checker first, so nothing unproved can be held or booked.
func (a *App) Register(ctx context.Context, spec json.RawMessage, itineraries []json.RawMessage) ([]Option, error) {
	out := make([]Option, 0, len(itineraries))
	for _, itn := range itineraries {
		raw, err := a.Solver.Call(ctx, "POST", "/check", map[string]json.RawMessage{"spec": spec, "itinerary": itn})
		if err != nil {
			return nil, err
		}
		var proof struct {
			Checks []struct {
				Passed bool `json:"passed"`
			} `json:"checks"`
		}
		if err := json.Unmarshal(raw, &proof); err != nil || len(proof.Checks) == 0 {
			return nil, fmt.Errorf("checker response: %w", err)
		}
		passed := 0
		for _, c := range proof.Checks {
			if c.Passed {
				passed++
			}
		}
		if passed != len(proof.Checks) {
			return nil, ErrNotValid
		}
		var fields map[string]json.RawMessage
		if err := json.Unmarshal(itn, &fields); err != nil {
			return nil, err
		}
		fields["proof"] = raw
		proved, _ := json.Marshal(fields)
		b, err := a.Trips.Create(spec, proved)
		if err != nil {
			return nil, err
		}
		a.attachPolicies(ctx, b)
		var head struct {
			Label                 string `json:"label"`
			TotalCost             int    `json:"total_cost"`
			Utility               int    `json:"utility"`
			FreeCancellationItems int    `json:"free_cancellation_items"`
		}
		_ = json.Unmarshal(itn, &head)
		out = append(out, Option{BookingID: b.ID, Label: head.Label, TotalCost: head.TotalCost, Utility: head.Utility,
			FreeCancellationItems: head.FreeCancellationItems, ChecksPassed: passed, ChecksTotal: len(proof.Checks), Itinerary: proved})
	}
	a.Audit.Record("gateway", "register", "", fmt.Sprintf("%d proved trip(s) stored as quotes", len(out)))
	return out, nil
}
