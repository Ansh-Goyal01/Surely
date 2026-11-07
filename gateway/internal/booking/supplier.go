// Package booking is the SIMULATED supplier API behind the gateway: hold, confirm, cancel,
// reinstate and voucher issue, with idempotency keys and fault injection.
//
// It models no real supplier (decision: TBOProvider is a stub until real docs exist). The
// semantics here, notably Reinstate, are assumptions for the demo; see docs/ASSUMPTIONS.md.
package booking

import (
	"context"
	"errors"
	"fmt"
	"sync"
)

var (
	// ErrAlreadyHeld is returned when an item is held or confirmed under a different key:
	// exactly the double-booking an idempotent retry must never cause.
	ErrAlreadyHeld = errors.New("item already held or confirmed")
	ErrNotHeld     = errors.New("no such hold")
	// ErrFault is the default injected failure.
	ErrFault = errors.New("supplier fault (injected)")
)

type Receipt struct {
	Ref    string `json:"ref"`
	ItemID string `json:"item_id"`
}

type Voucher struct {
	Code   string `json:"code"`
	ItemID string `json:"item_id"`
}

// Supplier is what the saga talks to. Every call takes an idempotency key: repeating a call with
// the same key returns the first result and has no further effect.
type Supplier interface {
	Hold(ctx context.Context, key, itemID string, amount int) (Receipt, error)
	Confirm(ctx context.Context, key, holdRef string) (Voucher, error)
	Cancel(ctx context.Context, key, itemID string) error
	Reinstate(ctx context.Context, key, itemID string) error
}

type state string

const (
	stateHeld      state = "held"
	stateConfirmed state = "confirmed"
	stateCancelled state = "cancelled"
)

type record struct {
	state state
	prev  state
	ref   string
}

// Mock is an in-memory Supplier. Safe for concurrent use.
type Mock struct {
	mu      sync.Mutex
	seq     int
	memo    map[string]any
	items   map[string]*record
	faults  map[string]error
	effects map[string]int
}

func NewMock() *Mock {
	return &Mock{memo: map[string]any{}, items: map[string]*record{}, faults: map[string]error{}, effects: map[string]int{}}
}

// Reset forgets every hold, booking and fault (demo reset).
func (m *Mock) Reset() {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.seq, m.memo, m.items, m.faults, m.effects = 0, map[string]any{}, map[string]*record{}, map[string]error{}, map[string]int{}
}

// FailOn makes op ("hold", "confirm", "cancel", "reinstate") fail for itemID until ClearFaults.
func (m *Mock) FailOn(op, itemID string, err error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if err == nil {
		err = ErrFault
	}
	m.faults[op+":"+itemID] = err
}

func (m *Mock) ClearFaults() {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.faults = map[string]error{}
}

// Effects counts operations that changed supplier state (idempotent replays are not counted).
func (m *Mock) Effects(op string) int {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.effects[op]
}

// State is "", "held", "confirmed" or "cancelled".
func (m *Mock) State(itemID string) string {
	m.mu.Lock()
	defer m.mu.Unlock()
	if r, ok := m.items[itemID]; ok {
		return string(r.state)
	}
	return ""
}

func (m *Mock) fault(op, itemID string) error { return m.faults[op+":"+itemID] }

func (m *Mock) Hold(ctx context.Context, key, itemID string, _ int) (Receipt, error) {
	if err := ctx.Err(); err != nil {
		return Receipt{}, err
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if v, ok := m.memo["hold:"+key]; ok {
		return v.(Receipt), nil
	}
	if err := m.fault("hold", itemID); err != nil {
		return Receipt{}, err
	}
	if r := m.items[itemID]; r != nil && (r.state == stateHeld || r.state == stateConfirmed) {
		return Receipt{}, fmt.Errorf("%w: %s", ErrAlreadyHeld, itemID)
	}
	m.seq++
	rcpt := Receipt{Ref: fmt.Sprintf("HOLD-%04d", m.seq), ItemID: itemID}
	m.items[itemID] = &record{state: stateHeld, ref: rcpt.Ref}
	m.memo["hold:"+key] = rcpt
	m.effects["hold"]++
	return rcpt, nil
}

func (m *Mock) Confirm(ctx context.Context, key, holdRef string) (Voucher, error) {
	if err := ctx.Err(); err != nil {
		return Voucher{}, err
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if v, ok := m.memo["confirm:"+key]; ok {
		return v.(Voucher), nil
	}
	for id, r := range m.items {
		if r.ref != holdRef {
			continue
		}
		if err := m.fault("confirm", id); err != nil {
			return Voucher{}, err
		}
		if r.state != stateHeld {
			return Voucher{}, fmt.Errorf("%w: %s is %s", ErrNotHeld, id, r.state)
		}
		m.seq++
		v := Voucher{Code: fmt.Sprintf("VCH-%04d", m.seq), ItemID: id}
		r.state = stateConfirmed
		m.memo["confirm:"+key] = v
		m.effects["confirm"]++
		return v, nil
	}
	return Voucher{}, fmt.Errorf("%w: %s", ErrNotHeld, holdRef)
}

func (m *Mock) Cancel(ctx context.Context, key, itemID string) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if _, ok := m.memo["cancel:"+key]; ok {
		return nil
	}
	if err := m.fault("cancel", itemID); err != nil {
		return err
	}
	if r := m.items[itemID]; r != nil && (r.state == stateHeld || r.state == stateConfirmed) {
		r.prev, r.state = r.state, stateCancelled
		m.effects["cancel"]++
	}
	m.memo["cancel:"+key] = true
	return nil
}

func (m *Mock) Reinstate(ctx context.Context, key, itemID string) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if _, ok := m.memo["reinstate:"+key]; ok {
		return nil
	}
	if err := m.fault("reinstate", itemID); err != nil {
		return err
	}
	if r := m.items[itemID]; r != nil && r.state == stateCancelled && r.prev != "" {
		r.state, r.prev = r.prev, ""
		m.effects["reinstate"]++
	}
	m.memo["reinstate:"+key] = true
	return nil
}
