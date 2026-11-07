// Package audit is an append-only log of every consequential step the gateway takes.
package audit

import (
	"sync"
	"time"
)

// Entry is one audited event.
type Entry struct {
	Time   time.Time `json:"time"`
	Actor  string    `json:"actor"`
	Action string    `json:"action"`
	Key    string    `json:"key,omitempty"`
	Detail string    `json:"detail,omitempty"`
}

// Log is safe for concurrent use.
type Log struct {
	mu      sync.Mutex
	entries []Entry
}

func New() *Log { return &Log{} }

func (l *Log) Record(actor, action, key, detail string) {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.entries = append(l.entries, Entry{Time: time.Now().UTC(), Actor: actor, Action: action, Key: key, Detail: detail})
}

// Reset empties the log (demo reset).
func (l *Log) Reset() {
	l.mu.Lock()
	defer l.mu.Unlock()
	l.entries = nil
}

// Entries returns a copy of the log.
func (l *Log) Entries() []Entry {
	l.mu.Lock()
	defer l.mu.Unlock()
	return append([]Entry(nil), l.entries...)
}
