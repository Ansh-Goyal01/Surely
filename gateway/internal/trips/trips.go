// Package trips holds bookings and runs every consequential change (hold, confirm, cancel,
// apply a repair) as an idempotent saga with compensation and an audit trail.
//
// The solver's itinerary JSON is treated as data: only the fields needed to create bookable
// items are read; the full document is stored untouched.
package trips

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"sync"

	"surely/gateway/internal/audit"
	"surely/gateway/internal/booking"
	"surely/gateway/internal/saga"
)

const (
	StatusQuoted    = "quoted"
	StatusHeld      = "held"
	StatusConfirmed = "confirmed"
	StatusCancelled = "cancelled"
	StatusPartial   = "partial"
)

var (
	ErrNotFound = errors.New("booking not found")
	ErrState    = errors.New("booking is in the wrong state for this action")
)

// Item is one bookable thing: a flight, a hotel stay, a transfer or an activity.
type Item struct {
	ID      string          `json:"id"`
	Kind    string          `json:"kind"`
	Label   string          `json:"label"`
	City    string          `json:"city,omitempty"`
	Amount  int             `json:"amount"`
	Status  string          `json:"status"`
	HoldRef string          `json:"hold_ref,omitempty"`
	Voucher string          `json:"voucher,omitempty"`
	Policy  json.RawMessage `json:"policy,omitempty"` // cancellation policy from the solver's /policies
}

type Booking struct {
	ID        string          `json:"id"`
	Status    string          `json:"status"`
	Spec      json.RawMessage `json:"spec"`
	Itinerary json.RawMessage `json:"itinerary"`
	Items     []Item          `json:"items"`
	Total     int             `json:"total"`
	Synthetic bool            `json:"synthetic"`
	// PoliciesAsOf is the date the items' cancellation policies were evaluated against.
	PoliciesAsOf string `json:"policies_as_of,omitempty"`
}

type itineraryDoc struct {
	Travellers int `json:"travellers"`
	TotalCost  int `json:"total_cost"`
	Flights    []struct {
		FlightID    string `json:"flight_id"`
		Origin      string `json:"origin"`
		Dest        string `json:"dest"`
		DepLocal    string `json:"dep_local"`
		PricePerPax int    `json:"price_per_pax"`
	} `json:"flights"`
	Stays []struct {
		HotelID  string `json:"hotel_id"`
		City     string `json:"city"`
		CheckIn  string `json:"check_in"`
		CheckOut string `json:"check_out"`
		Total    int    `json:"total"`
	} `json:"stays"`
	Transfers []struct {
		City  string `json:"city"`
		Kind  string `json:"kind"`
		Price int    `json:"price"`
	} `json:"transfers"`
	Activities []struct {
		ActivityID  string `json:"activity_id"`
		City        string `json:"city"`
		Day         string `json:"day"`
		PricePerPax int    `json:"price_per_pax"`
	} `json:"activities"`
}

// ParseItems lists the bookable items of a solver itinerary.
func ParseItems(raw json.RawMessage) ([]Item, int, error) {
	var d itineraryDoc
	if err := json.Unmarshal(raw, &d); err != nil {
		return nil, 0, fmt.Errorf("itinerary is not valid JSON: %w", err)
	}
	var items []Item
	for _, f := range d.Flights {
		items = append(items, Item{ID: f.FlightID, Kind: "flight", City: f.Origin, Status: StatusQuoted,
			Label: fmt.Sprintf("%s>%s %s", f.Origin, f.Dest, f.DepLocal), Amount: f.PricePerPax * d.Travellers})
	}
	for _, s := range d.Stays {
		items = append(items, Item{ID: s.HotelID, Kind: "stay", City: s.City, Status: StatusQuoted,
			Label: fmt.Sprintf("%s %s to %s", s.HotelID, s.CheckIn, s.CheckOut), Amount: s.Total})
	}
	for _, t := range d.Transfers {
		items = append(items, Item{ID: "TR-" + t.City + "-" + t.Kind, Kind: "transfer", City: t.City, Status: StatusQuoted,
			Label: t.Kind + " transfer " + t.City, Amount: t.Price})
	}
	for _, a := range d.Activities {
		items = append(items, Item{ID: a.ActivityID, Kind: "activity", City: a.City, Status: StatusQuoted,
			Label: a.ActivityID + " on " + a.Day, Amount: a.PricePerPax * d.Travellers})
	}
	if len(items) == 0 {
		return nil, 0, errors.New("itinerary has no bookable items")
	}
	return items, d.TotalCost, nil
}

type Service struct {
	mu       sync.Mutex
	bookings map[string]*Booking
	seq      int
	attempts map[string]int
	sup      booking.Supplier
	runner   *saga.Runner
	log      *audit.Log
}

func New(sup booking.Supplier, log *audit.Log) *Service {
	s := &Service{bookings: map[string]*Booking{}, attempts: map[string]int{}, sup: sup, log: log}
	s.runner = saga.NewRunner(func(e saga.Entry) { log.Record("saga", e.Event, e.Saga, e.Step+" "+e.Err) })
	return s
}

// Create stores a quoted (not yet held) booking for a solver itinerary.
func (s *Service) Create(spec, itinerary json.RawMessage) (Booking, error) {
	items, total, err := ParseItems(itinerary)
	if err != nil {
		return Booking{}, err
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	s.seq++
	b := &Booking{ID: fmt.Sprintf("BK-%04d", s.seq), Status: StatusQuoted, Spec: spec, Itinerary: itinerary,
		Items: items, Total: total, Synthetic: true}
	s.bookings[b.ID] = b
	s.log.Record("gateway", "booking_created", b.ID, fmt.Sprintf("%d items, total %d", len(items), total))
	return view(b), nil
}

func (s *Service) Get(id string) (Booking, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	b, ok := s.bookings[id]
	if !ok {
		return Booking{}, false
	}
	return view(b), true
}

func (s *Service) List() []Booking {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]Booking, 0, len(s.bookings))
	for i := 1; i <= s.seq; i++ {
		if b, ok := s.bookings[fmt.Sprintf("BK-%04d", i)]; ok {
			out = append(out, view(b))
		}
	}
	return out
}

// SetPolicies attaches each item's cancellation policy (as returned by the solver).
func (s *Service) SetPolicies(id string, policies map[string]json.RawMessage, asOf string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	b, ok := s.bookings[id]
	if !ok {
		return ErrNotFound
	}
	for i := range b.Items {
		if p, ok := policies[b.Items[i].ID]; ok {
			b.Items[i].Policy = p
		}
	}
	b.PoliciesAsOf = asOf
	return nil
}

// Reset drops every booking (demo reset).
func (s *Service) Reset() {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.bookings, s.attempts, s.seq = map[string]*Booking{}, map[string]int{}, 0
	s.runner = saga.NewRunner(func(e saga.Entry) { s.log.Record("saga", e.Event, e.Saga, e.Step+" "+e.Err) })
}

func view(b *Booking) Booking {
	c := *b
	c.Items = append([]Item(nil), b.Items...)
	return c
}

func (s *Service) live(id string) (*Booking, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	b, ok := s.bookings[id]
	if !ok {
		return nil, ErrNotFound
	}
	return b, nil
}

func (s *Service) mutate(fn func()) {
	s.mu.Lock()
	defer s.mu.Unlock()
	fn()
}

// attempt returns a key builder unique to this run of the saga: a retry after a rollback gets
// fresh supplier keys (a replayed key would return the cancelled hold), while network-level
// retries of one step inside a run reuse theirs.
func (s *Service) attempt(sagaKey string) func(op, item string) string {
	s.mu.Lock()
	s.attempts[sagaKey]++
	n := s.attempts[sagaKey]
	s.mu.Unlock()
	return func(op, item string) string { return fmt.Sprintf("%s#%d:%s:%s", sagaKey, n, op, item) }
}

// refresh derives the booking status from its items.
func refresh(b *Booking) {
	seen := map[string]bool{}
	for _, it := range b.Items {
		seen[it.Status] = true
	}
	if len(seen) == 1 {
		for st := range seen {
			b.Status = st
		}
		return
	}
	delete(seen, StatusCancelled)
	if len(seen) == 1 {
		for st := range seen {
			b.Status = st
		}
		return
	}
	b.Status = StatusPartial
}

func (s *Service) finish(b *Booking, res saga.Result, action, key string) (saga.Result, Booking) {
	s.mutate(func() { refresh(b) })
	s.log.Record("gateway", action+"_"+res.Status, key, res.Error)
	s.mu.Lock()
	defer s.mu.Unlock()
	return res, view(b)
}

func (s *Service) require(b *Booking, want string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if b.Status != want {
		return fmt.Errorf("%w: booking is %s, need %s", ErrState, b.Status, want)
	}
	return nil
}

// Hold places a supplier hold on every item.
func (s *Service) Hold(ctx context.Context, id, key string) (saga.Result, Booking, error) {
	b, err := s.live(id)
	if err != nil {
		return saga.Result{}, Booking{}, err
	}
	if err := s.require(b, StatusQuoted); err != nil {
		return saga.Result{}, Booking{}, err
	}
	sagaKey := "hold:" + id + ":" + key
	k := s.attempt(sagaKey)
	var steps []saga.Step
	for i, it := range view(b).Items {
		i, it := i, it
		steps = append(steps, saga.Step{
			Name: "hold " + it.ID,
			Do: func(ctx context.Context) error {
				r, err := s.sup.Hold(ctx, k("hold", it.ID), it.ID, it.Amount)
				if err == nil {
					s.mutate(func() { b.Items[i].Status, b.Items[i].HoldRef = StatusHeld, r.Ref })
				}
				return err
			},
			Undo: func(ctx context.Context) error {
				err := s.sup.Cancel(ctx, k("unhold", it.ID), it.ID)
				s.mutate(func() { b.Items[i].Status, b.Items[i].HoldRef = StatusQuoted, "" })
				return err
			},
		})
	}
	res, out := s.finish(b, s.runner.Run(ctx, sagaKey, steps), "hold", id)
	return res, out, nil
}

// Confirm turns every hold into a confirmed booking and issues vouchers.
func (s *Service) Confirm(ctx context.Context, id, key string) (saga.Result, Booking, error) {
	b, err := s.live(id)
	if err != nil {
		return saga.Result{}, Booking{}, err
	}
	if err := s.require(b, StatusHeld); err != nil {
		return saga.Result{}, Booking{}, err
	}
	sagaKey := "confirm:" + id + ":" + key
	k := s.attempt(sagaKey)
	var steps []saga.Step
	for i, it := range view(b).Items {
		i, it := i, it
		steps = append(steps, saga.Step{
			Name: "confirm " + it.ID,
			Do: func(ctx context.Context) error {
				v, err := s.sup.Confirm(ctx, k("confirm", it.ID), it.HoldRef)
				if err == nil {
					s.mutate(func() { b.Items[i].Status, b.Items[i].Voucher = StatusConfirmed, v.Code })
				}
				return err
			},
			Undo: func(ctx context.Context) error {
				err := s.sup.Cancel(ctx, k("unconfirm", it.ID), it.ID)
				s.mutate(func() { b.Items[i].Status, b.Items[i].HoldRef, b.Items[i].Voucher = StatusQuoted, "", "" })
				return err
			},
		})
	}
	res, out := s.finish(b, s.runner.Run(ctx, sagaKey, steps), "confirm", id)
	return res, out, nil
}

// CancelItem cancels one confirmed or held item.
func (s *Service) CancelItem(ctx context.Context, id, itemID, key string) (saga.Result, Booking, error) {
	b, err := s.live(id)
	if err != nil {
		return saga.Result{}, Booking{}, err
	}
	idx := -1
	s.mutate(func() {
		for i := range b.Items {
			if b.Items[i].ID == itemID && (b.Items[i].Status == StatusConfirmed || b.Items[i].Status == StatusHeld) {
				idx = i
			}
		}
	})
	if idx < 0 {
		return saga.Result{}, Booking{}, fmt.Errorf("%w: no active item %s", ErrState, itemID)
	}
	sagaKey := "cancel:" + id + ":" + itemID + ":" + key
	k := s.attempt(sagaKey)
	var before string
	steps := []saga.Step{{
		Name: "cancel " + itemID,
		Do: func(ctx context.Context) error {
			if err := s.sup.Cancel(ctx, k("cancel", itemID), itemID); err != nil {
				return err
			}
			s.mutate(func() { before, b.Items[idx].Status = b.Items[idx].Status, StatusCancelled })
			return nil
		},
		Undo: func(ctx context.Context) error {
			err := s.sup.Reinstate(ctx, k("reinstate", itemID), itemID)
			s.mutate(func() { b.Items[idx].Status = before })
			return err
		},
	}}
	res, out := s.finish(b, s.runner.Run(ctx, sagaKey, steps), "cancel_item", id)
	return res, out, nil
}

// ApplyRepair swaps a booking onto a repaired itinerary: hold + confirm the new items, cancel
// the old ones, then commit. Any failure compensates back to the original booking; the same
// key can be retried safely and a completed key is never executed twice.
func (s *Service) ApplyRepair(ctx context.Context, id, key string, proposal json.RawMessage) (saga.Result, Booking, error) {
	b, err := s.live(id)
	if err != nil {
		return saga.Result{}, Booking{}, err
	}
	var doc struct {
		Itinerary json.RawMessage `json:"itinerary"`
	}
	if err := json.Unmarshal(proposal, &doc); err != nil || len(doc.Itinerary) == 0 {
		return saga.Result{}, Booking{}, errors.New("proposal has no itinerary")
	}
	newItems, newTotal, err := ParseItems(doc.Itinerary)
	if err != nil {
		return saga.Result{}, Booking{}, err
	}
	if err := s.require(b, StatusConfirmed); err != nil {
		return saga.Result{}, Booking{}, err
	}
	old := view(b).Items
	inNew, inOld := map[string]bool{}, map[string]bool{}
	for _, it := range newItems {
		inNew[it.ID] = true
	}
	var keep []Item
	var removes []Item
	for _, it := range old {
		inOld[it.ID] = true
		if inNew[it.ID] {
			keep = append(keep, it)
		} else if it.Status == StatusConfirmed || it.Status == StatusHeld {
			removes = append(removes, it)
		}
	}
	var adds []*Item
	for _, it := range newItems {
		if !inOld[it.ID] {
			it := it
			adds = append(adds, &it)
		}
	}

	sagaKey := "repair:" + id + ":" + key
	k := s.attempt(sagaKey)
	var steps []saga.Step
	for _, a := range adds {
		a := a
		steps = append(steps, saga.Step{
			Name: "hold " + a.ID,
			Do: func(ctx context.Context) error {
				r, err := s.sup.Hold(ctx, k("hold", a.ID), a.ID, a.Amount)
				if err == nil {
					a.Status, a.HoldRef = StatusHeld, r.Ref
				}
				return err
			},
			Undo: func(ctx context.Context) error { return s.sup.Cancel(ctx, k("unhold", a.ID), a.ID) },
		})
	}
	for _, a := range adds {
		a := a
		steps = append(steps, saga.Step{
			Name: "confirm " + a.ID,
			Do: func(ctx context.Context) error {
				v, err := s.sup.Confirm(ctx, k("confirm", a.ID), a.HoldRef)
				if err == nil {
					a.Status, a.Voucher = StatusConfirmed, v.Code
				}
				return err
			},
			Undo: func(ctx context.Context) error { return s.sup.Cancel(ctx, k("unconfirm", a.ID), a.ID) },
		})
	}
	for _, r := range removes {
		r := r
		steps = append(steps, saga.Step{
			Name: "cancel " + r.ID,
			Do:   func(ctx context.Context) error { return s.sup.Cancel(ctx, k("cancel", r.ID), r.ID) },
			Undo: func(ctx context.Context) error { return s.sup.Reinstate(ctx, k("reinstate", r.ID), r.ID) },
		})
	}
	var prev Booking
	steps = append(steps, saga.Step{
		Name: "commit",
		Do: func(context.Context) error {
			s.mutate(func() {
				prev = view(b)
				b.Items = append([]Item(nil), keep...)
				for _, a := range adds {
					b.Items = append(b.Items, *a)
				}
				b.Itinerary, b.Total = doc.Itinerary, newTotal
			})
			return nil
		},
		Undo: func(context.Context) error {
			s.mutate(func() { b.Items, b.Itinerary, b.Total = prev.Items, prev.Itinerary, prev.Total })
			return nil
		},
	})
	res, out := s.finish(b, s.runner.Run(ctx, sagaKey, steps), "apply_repair", id)
	return res, out, nil
}

// Vouchers lists the voucher code of every confirmed item.
func (b Booking) Vouchers() map[string]string {
	out := map[string]string{}
	for _, it := range b.Items {
		if it.Voucher != "" && it.Status == StatusConfirmed {
			out[it.ID] = it.Voucher
		}
	}
	return out
}
