// Package core is the gateway's application service. REST and MCP are thin adapters over it,
// so the rules that matter (approval tokens, idempotency, audit) live in exactly one place.
package core

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"sync"

	"surely/gateway/internal/agent"
	"surely/gateway/internal/approval"
	"surely/gateway/internal/audit"
	"surely/gateway/internal/booking"
	"surely/gateway/internal/intake"
	"surely/gateway/internal/money"
	"surely/gateway/internal/qa"
	"surely/gateway/internal/saga"
	"surely/gateway/internal/solver"
	"surely/gateway/internal/trips"
)

var ErrNoProposal = errors.New("repair proposal not found")

// ApprovalError means an action tool was called without a valid approval token.
type ApprovalError struct{ Err error }

func (e *ApprovalError) Error() string { return "approval_required: " + e.Err.Error() }
func (e *ApprovalError) Unwrap() error { return e.Err }

type App struct {
	Solver     *solver.Client
	Trips      *trips.Service
	Intake     *intake.Service
	Approvals  *approval.Issuer
	Audit      *audit.Log
	Supplier   *booking.Mock
	Today      string // the demo clock, YYYY-MM-DD: policies and penalties are evaluated against it
	ReportsDir string
	LLMName    string
	Agent      *agent.Agent // turns messages into Intents with a real model, falling back to the solver's rules

	mu        sync.Mutex
	proposals map[string]*Proposal
	pseq      int
}

type Proposal struct {
	ID        string          `json:"id"`
	BookingID string          `json:"booking_id"`
	Raw       json.RawMessage `json:"-"`
}

func New(a *App) *App {
	a.proposals = map[string]*Proposal{}
	return a
}

// ---- planning ------------------------------------------------------------------------

type Option struct {
	BookingID             string          `json:"booking_id"`
	Label                 string          `json:"label"`
	TotalCost             int             `json:"total_cost"`
	Utility               int             `json:"utility"`
	FreeCancellationItems int             `json:"free_cancellation_items"`
	ChecksPassed          int             `json:"checks_passed"`
	ChecksTotal           int             `json:"checks_total"`
	Itinerary             json.RawMessage `json:"itinerary"`
}

type PlanOut struct {
	Status      string          `json:"status"`
	Options     []Option        `json:"options"`
	Relaxations json.RawMessage `json:"relaxations,omitempty"`
	Timings     json.RawMessage `json:"timings,omitempty"`
	Escalated   bool            `json:"escalated"`
	Invalid     int             `json:"invalid"`
	Note        string          `json:"note,omitempty"`
	Synthetic   bool            `json:"synthetic"`
}

// Plan asks the solver for options and stores each as a quoted booking the advisor can hold.
func (a *App) Plan(ctx context.Context, spec json.RawMessage) (PlanOut, error) {
	raw, err := a.Solver.Call(ctx, "POST", "/plan", map[string]json.RawMessage{"spec": spec})
	if err != nil {
		return PlanOut{}, err
	}
	var resp struct {
		Status      string            `json:"status"`
		Itineraries []json.RawMessage `json:"itineraries"`
		Relaxations json.RawMessage   `json:"relaxations"`
		Timings     json.RawMessage   `json:"timings"`
		Escalated   bool              `json:"escalated"`
		Invalid     int               `json:"invalid"`
		Note        string            `json:"note"`
	}
	if err := json.Unmarshal(raw, &resp); err != nil {
		return PlanOut{}, fmt.Errorf("solver plan response: %w", err)
	}
	out := PlanOut{Status: resp.Status, Relaxations: resp.Relaxations, Timings: resp.Timings, Escalated: resp.Escalated,
		Invalid: resp.Invalid, Note: resp.Note, Synthetic: true, Options: []Option{}}
	for _, itn := range resp.Itineraries {
		var head struct {
			Label                 string `json:"label"`
			TotalCost             int    `json:"total_cost"`
			Utility               int    `json:"utility"`
			FreeCancellationItems int    `json:"free_cancellation_items"`
			Proof                 struct {
				Checks []struct {
					Passed bool `json:"passed"`
				} `json:"checks"`
			} `json:"proof"`
		}
		_ = json.Unmarshal(itn, &head)
		b, err := a.Trips.Create(spec, itn)
		if err != nil {
			return PlanOut{}, err
		}
		a.attachPolicies(ctx, b)
		opt := Option{BookingID: b.ID, Label: head.Label, TotalCost: head.TotalCost, Utility: head.Utility,
			FreeCancellationItems: head.FreeCancellationItems, ChecksTotal: len(head.Proof.Checks), Itinerary: itn}
		for _, c := range head.Proof.Checks {
			if c.Passed {
				opt.ChecksPassed++
			}
		}
		out.Options = append(out.Options, opt)
	}
	a.Audit.Record("gateway", "plan_"+resp.Status, "", fmt.Sprintf("%d options", len(out.Options)))
	return out, nil
}

// attachPolicies stores each item's cancellation policy, evaluated at the demo clock.
func (a *App) attachPolicies(ctx context.Context, b trips.Booking) {
	raw, err := a.Solver.Call(ctx, "POST", "/policies", map[string]any{"itinerary": json.RawMessage(b.Itinerary), "now": a.Today})
	if err != nil {
		a.Audit.Record("gateway", "policies_unavailable", b.ID, err.Error())
		return
	}
	var list []json.RawMessage
	if json.Unmarshal(raw, &list) != nil {
		return
	}
	byItem := map[string]json.RawMessage{}
	for _, p := range list {
		var id struct {
			ItemID string `json:"item_id"`
		}
		if json.Unmarshal(p, &id) == nil && id.ItemID != "" {
			byItem[id.ItemID] = p
		}
	}
	_ = a.Trips.SetPolicies(b.ID, byItem, a.Today)
}

// ---- approval-gated actions -------------------------------------------------------------

func (a *App) require(token, action, resource string) (string, error) {
	by, err := a.Approvals.Verify(token, action, resource)
	if err != nil {
		a.Audit.Record("gateway", "approval_refused", resource, action+": "+err.Error())
		return "", &ApprovalError{Err: err}
	}
	a.Audit.Record(by, "approved_"+action, resource, "")
	return by, nil
}

func keyOr(key string) string {
	if key == "" {
		return "default"
	}
	return key
}

func (a *App) Hold(ctx context.Context, id, key, token string) (saga.Result, trips.Booking, error) {
	if _, err := a.require(token, "hold_trip", id); err != nil {
		return saga.Result{}, trips.Booking{}, err
	}
	return a.Trips.Hold(ctx, id, keyOr(key))
}

func (a *App) Book(ctx context.Context, id, key, token string) (saga.Result, trips.Booking, error) {
	if _, err := a.require(token, "book_trip", id); err != nil {
		return saga.Result{}, trips.Booking{}, err
	}
	res, b, err := a.Trips.Confirm(ctx, id, keyOr(key))
	if err == nil && res.Status == saga.StatusCompleted {
		a.attachPolicies(ctx, b)
		b, _ = a.Trips.Get(id)
	}
	return res, b, err
}

func (a *App) CancelItem(ctx context.Context, id, itemID, key, token string) (saga.Result, trips.Booking, error) {
	if _, err := a.require(token, "cancel_item", id+":"+itemID); err != nil {
		return saga.Result{}, trips.Booking{}, err
	}
	return a.Trips.CancelItem(ctx, id, itemID, keyOr(key))
}

// ---- disruption and repair --------------------------------------------------------------

type SimOut struct {
	ProposalID string          `json:"proposal_id,omitempty"`
	Status     string          `json:"status"`
	Alert      json.RawMessage `json:"alert"`
	Proposal   json.RawMessage `json:"proposal,omitempty"`
	Comparison json.RawMessage `json:"comparison,omitempty"`
	Seconds    float64         `json:"seconds"`
	Note       string          `json:"note,omitempty"`
}

func (a *App) withDefaults(disruption json.RawMessage) (json.RawMessage, error) {
	var d map[string]any
	if err := json.Unmarshal(disruption, &d); err != nil {
		return nil, fmt.Errorf("disruption is not valid JSON: %w", err)
	}
	if _, ok := d["at"]; !ok {
		d["at"] = a.Today
	}
	return json.Marshal(d)
}

// Guard reports which booked items a disruption breaks and how urgent it is.
func (a *App) Guard(ctx context.Context, id string, disruption json.RawMessage) (json.RawMessage, error) {
	b, ok := a.Trips.Get(id)
	if !ok {
		return nil, trips.ErrNotFound
	}
	d, err := a.withDefaults(disruption)
	if err != nil {
		return nil, err
	}
	return a.Solver.Call(ctx, "POST", "/guard", map[string]json.RawMessage{"itinerary": b.Itinerary, "disruption": d})
}

// Simulate injects a disruption and returns the guard alert plus a repair proposal. Read-only:
// nothing is booked or cancelled until apply_repair is called with an approval token.
func (a *App) Simulate(ctx context.Context, id string, disruption json.RawMessage) (SimOut, error) {
	b, ok := a.Trips.Get(id)
	if !ok {
		return SimOut{}, trips.ErrNotFound
	}
	d, err := a.withDefaults(disruption)
	if err != nil {
		return SimOut{}, err
	}
	raw, err := a.Solver.Call(ctx, "POST", "/repair", map[string]any{
		"spec": json.RawMessage(b.Spec), "itinerary": json.RawMessage(b.Itinerary), "disruption": json.RawMessage(d), "keep": []string{}})
	if err != nil {
		return SimOut{}, err
	}
	var resp struct {
		Status     string          `json:"status"`
		Alert      json.RawMessage `json:"alert"`
		Proposal   json.RawMessage `json:"proposal"`
		Comparison json.RawMessage `json:"comparison"`
		Seconds    float64         `json:"seconds"`
		Note       string          `json:"note"`
	}
	if err := json.Unmarshal(raw, &resp); err != nil {
		return SimOut{}, fmt.Errorf("solver repair response: %w", err)
	}
	out := SimOut{Status: resp.Status, Alert: resp.Alert, Proposal: resp.Proposal, Comparison: resp.Comparison,
		Seconds: resp.Seconds, Note: resp.Note}
	if resp.Status == "ok" && len(resp.Proposal) > 0 && string(resp.Proposal) != "null" {
		a.mu.Lock()
		a.pseq++
		p := &Proposal{ID: fmt.Sprintf("RP-%04d", a.pseq), BookingID: id, Raw: resp.Proposal}
		a.proposals[p.ID] = p
		a.mu.Unlock()
		out.ProposalID = p.ID
	}
	a.Audit.Record("gateway", "repair_proposed_"+resp.Status, id, out.ProposalID)
	return out, nil
}

// ApplyRepair swaps the booking onto the proposal as a saga. Requires an approval token.
func (a *App) ApplyRepair(ctx context.Context, proposalID, key, token string) (saga.Result, trips.Booking, error) {
	if _, err := a.require(token, "apply_repair", proposalID); err != nil {
		return saga.Result{}, trips.Booking{}, err
	}
	a.mu.Lock()
	p, ok := a.proposals[proposalID]
	a.mu.Unlock()
	if !ok {
		return saga.Result{}, trips.Booking{}, ErrNoProposal
	}
	res, b, err := a.Trips.ApplyRepair(ctx, p.BookingID, proposalID+":"+keyOr(key), p.Raw)
	if err == nil && res.Status == saga.StatusCompleted {
		a.attachPolicies(ctx, b)
		b, _ = a.Trips.Get(p.BookingID)
	}
	return res, b, err
}

// ---- answers ---------------------------------------------------------------------------

func (a *App) Ask(id, question string) (qa.Answer, error) {
	b, ok := a.Trips.Get(id)
	if !ok {
		return qa.Answer{}, trips.ErrNotFound
	}
	return qa.Ask(b, question), nil
}

// Explain compares options in words, using only the stored itineraries.
func (a *App) Explain(ids []string) (string, error) {
	type view struct {
		id, label, route string
		total, flex, utility int
	}
	var vs []view
	for _, id := range ids {
		b, ok := a.Trips.Get(id)
		if !ok {
			return "", trips.ErrNotFound
		}
		var d struct {
			Label                 string `json:"label"`
			TotalCost             int    `json:"total_cost"`
			Utility               int    `json:"utility"`
			FreeCancellationItems int    `json:"free_cancellation_items"`
			Stays                 []struct {
				City     string `json:"city"`
				CheckIn  string `json:"check_in"`
				CheckOut string `json:"check_out"`
			} `json:"stays"`
		}
		if err := json.Unmarshal(b.Itinerary, &d); err != nil {
			return "", err
		}
		var legs []string
		for _, s := range d.Stays {
			legs = append(legs, s.City+" ("+s.CheckIn[5:]+" to "+s.CheckOut[5:]+")")
		}
		vs = append(vs, view{id: id, label: d.Label, route: strings.Join(legs, " > "), total: d.TotalCost, flex: d.FreeCancellationItems, utility: d.Utility})
	}
	if len(vs) == 0 {
		return "", errors.New("no options to explain")
	}
	sort.SliceStable(vs, func(i, j int) bool { return vs[i].total < vs[j].total })
	cheapest := vs[0]
	var lines []string
	for _, v := range vs {
		line := fmt.Sprintf("%s (%s): %s, route %s, %d free-cancellation items, experience score %d.", v.label, v.id, money.INR(v.total), v.route, v.flex, v.utility)
		if v.id != cheapest.id {
			line += fmt.Sprintf(" That is %s more than the cheapest, for %+d experience points and %+d free-cancellation items.",
				money.INR(v.total-cheapest.total), v.utility-cheapest.utility, v.flex-cheapest.flex)
		}
		lines = append(lines, line)
	}
	return strings.Join(lines, "\n"), nil
}

// ---- reports and housekeeping -----------------------------------------------------------

var reportName = regexp.MustCompile(`^[A-Za-z0-9_.-]+\.(json|md|svg)$`)

// Report reads an evaluation report. The UI shows only numbers that come from these files.
func (a *App) Report(name string) ([]byte, string, error) {
	if !reportName.MatchString(name) {
		return nil, "", os.ErrNotExist
	}
	data, err := os.ReadFile(filepath.Join(a.ReportsDir, name))
	if err != nil {
		return nil, "", err
	}
	types := map[string]string{".json": "application/json", ".md": "text/markdown; charset=utf-8", ".svg": "image/svg+xml"}
	return data, types[filepath.Ext(name)], nil
}

func (a *App) Meta() map[string]any {
	meta := map[string]any{"today": a.Today, "llm": a.LLMName, "synthetic": true,
		"note": "all inventory, prices and bookings are SIMULATED"}
	if a.Agent != nil {
		meta["agent"] = map[string]any{"live": a.Agent.Live(), "providers": a.Agent.Statuses()}
	}
	return meta
}

// Reset restores the seeded demo state (Shift+R in the UI).
func (a *App) Reset() {
	a.Trips.Reset()
	a.Supplier.Reset()
	a.Audit.Reset()
	a.Approvals.Reset()
	a.mu.Lock()
	a.proposals, a.pseq = map[string]*Proposal{}, 0
	a.mu.Unlock()
	a.Audit.Record("gateway", "demo_reset", "", "")
}
