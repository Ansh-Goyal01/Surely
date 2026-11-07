// Package approval issues and checks approval tokens for consequential actions.
//
// A token is minted only by a human step (the advisor clicking Approve in the UI, or a REST
// call a human authorises). MCP exposes NO tool that mints one, so an AI assistant can plan
// and propose but cannot act without a token a human gave it. Tokens are HMAC-signed, bound to
// one action on one resource, expire, and are single-use.
package approval

import (
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"strings"
	"sync"
	"time"
)

var (
	ErrMissing    = errors.New("approval token required")
	ErrInvalid    = errors.New("approval token is not valid")
	ErrExpired    = errors.New("approval token has expired")
	ErrWrongScope = errors.New("approval token is for a different action or resource")
	ErrSpent      = errors.New("approval token was already used")
)

type claims struct {
	Action   string `json:"a"`
	Resource string `json:"r"`
	By       string `json:"by"`
	Exp      int64  `json:"exp"`
	Nonce    string `json:"n"`
}

type Issuer struct {
	secret []byte
	ttl    time.Duration
	now    func() time.Time
	mu     sync.Mutex
	spent  map[string]bool
}

func NewIssuer(secret []byte, ttl time.Duration) *Issuer {
	return &Issuer{secret: secret, ttl: ttl, now: time.Now, spent: map[string]bool{}}
}

// WithClock replaces the clock (tests).
func (i *Issuer) WithClock(now func() time.Time) *Issuer { i.now = now; return i }

// Reset forgets spent tokens (demo reset).
func (i *Issuer) Reset() {
	i.mu.Lock()
	defer i.mu.Unlock()
	i.spent = map[string]bool{}
}

func (i *Issuer) sign(payload string) string {
	mac := hmac.New(sha256.New, i.secret)
	mac.Write([]byte(payload))
	return hex.EncodeToString(mac.Sum(nil))
}

// Issue mints a token for `action` on `resource` approved by `approver`.
func (i *Issuer) Issue(action, resource, approver string) (string, time.Time) {
	nonce := make([]byte, 8)
	_, _ = rand.Read(nonce)
	exp := i.now().Add(i.ttl)
	raw, _ := json.Marshal(claims{Action: action, Resource: resource, By: approver, Exp: exp.Unix(), Nonce: hex.EncodeToString(nonce)})
	payload := base64.RawURLEncoding.EncodeToString(raw)
	return payload + "." + i.sign(payload), exp
}

// Verify checks signature, scope and expiry, then spends the token. It returns the approver.
func (i *Issuer) Verify(token, action, resource string) (string, error) {
	if strings.TrimSpace(token) == "" {
		return "", ErrMissing
	}
	payload, sig, ok := strings.Cut(token, ".")
	if !ok || !hmac.Equal([]byte(sig), []byte(i.sign(payload))) {
		return "", ErrInvalid
	}
	raw, err := base64.RawURLEncoding.DecodeString(payload)
	if err != nil {
		return "", ErrInvalid
	}
	var c claims
	if json.Unmarshal(raw, &c) != nil {
		return "", ErrInvalid
	}
	if c.Action != action || c.Resource != resource {
		return "", ErrWrongScope
	}
	if i.now().Unix() > c.Exp {
		return "", ErrExpired
	}
	i.mu.Lock()
	defer i.mu.Unlock()
	if i.spent[c.Nonce] {
		return "", ErrSpent
	}
	i.spent[c.Nonce] = true
	return c.By, nil
}
