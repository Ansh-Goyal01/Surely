// Package saga runs a list of steps and, if one fails, compensates the completed ones in
// reverse order, leaving the system in the last consistent state. Runs are idempotent by key.
package saga

import (
	"context"
	"sync"
	"time"
)

const (
	StatusCompleted      = "completed"
	StatusRolledBack     = "rolled_back"
	StatusRollbackFailed = "rollback_failed"
)

// Step is one unit of work. Undo must be safe to call after a successful Do.
type Step struct {
	Name string
	Do   func(context.Context) error
	Undo func(context.Context) error
}

// Entry is one line of the saga's audit trail.
type Entry struct {
	Time  time.Time `json:"time"`
	Saga  string    `json:"saga"`
	Step  string    `json:"step"`
	Event string    `json:"event"` // do | done | failed | undo | undone | undo_failed
	Err   string    `json:"err,omitempty"`
}

type Result struct {
	Key       string   `json:"key"`
	Status    string   `json:"status"`
	Completed []string `json:"completed"`
	Error     string   `json:"error,omitempty"`
	Trail     []Entry  `json:"trail"`
}

// Runner remembers completed sagas by key. A completed key is never executed twice; a rolled
// back one may be retried (steps are idempotent, so a retry cannot double-book).
type Runner struct {
	mu      sync.Mutex
	done    map[string]Result
	running map[string]chan struct{}
	sink    func(Entry)
}

// NewRunner: sink (optional) receives every trail entry, e.g. to feed the audit log.
func NewRunner(sink func(Entry)) *Runner {
	return &Runner{done: map[string]Result{}, running: map[string]chan struct{}{}, sink: sink}
}

func (r *Runner) Run(ctx context.Context, key string, steps []Step) Result {
	for {
		r.mu.Lock()
		if res, ok := r.done[key]; ok {
			r.mu.Unlock()
			return res
		}
		if ch, ok := r.running[key]; ok {
			r.mu.Unlock()
			<-ch // another caller is running this key: wait for it, then re-check
			continue
		}
		ch := make(chan struct{})
		r.running[key] = ch
		r.mu.Unlock()

		res := r.execute(ctx, key, steps)

		r.mu.Lock()
		delete(r.running, key)
		if res.Status == StatusCompleted {
			r.done[key] = res
		}
		close(ch)
		r.mu.Unlock()
		return res
	}
}

func (r *Runner) execute(ctx context.Context, key string, steps []Step) Result {
	res := Result{Key: key, Completed: []string{}}
	note := func(step, event string, err error) {
		e := Entry{Time: time.Now().UTC(), Saga: key, Step: step, Event: event}
		if err != nil {
			e.Err = err.Error()
		}
		res.Trail = append(res.Trail, e)
		if r.sink != nil {
			r.sink(e)
		}
	}
	for i, st := range steps {
		note(st.Name, "do", nil)
		if err := st.Do(ctx); err != nil {
			note(st.Name, "failed", err)
			res.Error = st.Name + ": " + err.Error()
			res.Status = StatusRolledBack
			// Compensate with a fresh context: the caller's may be what was cancelled.
			undoCtx, cancel := context.WithTimeout(context.WithoutCancel(ctx), 10*time.Second)
			defer cancel()
			for j := i - 1; j >= 0; j-- {
				note(steps[j].Name, "undo", nil)
				if steps[j].Undo == nil {
					continue
				}
				if uerr := steps[j].Undo(undoCtx); uerr != nil {
					note(steps[j].Name, "undo_failed", uerr)
					res.Status = StatusRollbackFailed
					continue
				}
				note(steps[j].Name, "undone", nil)
			}
			res.Completed = res.Completed[:0]
			return res
		}
		note(st.Name, "done", nil)
		res.Completed = append(res.Completed, st.Name)
	}
	res.Status = StatusCompleted
	return res
}
