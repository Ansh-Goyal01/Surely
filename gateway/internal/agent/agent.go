// Package agent turns a traveller's message into an Intent using a real language model, and falls back to the
// solver's rule-based parser whenever the model is absent, slow, rate-limited or answers badly.
//
// The model only TRANSLATES (language -> Intent JSON). Everything it says is then computed by code in the solver service:
// prices, times, rules and facts never come from the model. A reply is validated against the Intent schema, retried once
// with the error, and otherwise discarded. A provider that hits its quota is paused so a dead key never slows a turn.
package agent

import (
	"context"
	"encoding/json"
	"fmt"
	"log/slog"
	"strings"
	"sync"
	"time"

	"surely/gateway/internal/llm"
	"surely/gateway/internal/solver"
)

const (
	defaultTimeout = 14 * time.Second
	pauseQuota     = 15 * time.Minute // a 429 usually means a daily quota: do not retry on every turn
	pauseError     = 2 * time.Minute
)

// Provider is one language model the agent may use.
type Provider struct {
	Name   string // gemini | groq | openai | anthropic | local
	Model  string
	Client llm.Client
}

// Meta says where an Intent came from (shown in the UI so the demo never pretends).
type Meta struct {
	Source   string `json:"source"` // llm | rules
	Provider string `json:"provider,omitempty"`
	Model    string `json:"model,omitempty"`
	Fallback string `json:"fallback,omitempty"` // why the rules were used
}

// Status is a provider's health for /api/meta.
type Status struct {
	Name   string `json:"name"`
	Model  string `json:"model"`
	State  string `json:"state"` // ready | paused
	Reason string `json:"reason,omitempty"`
}

// State is what the agent needs to know about the current trip.
type State struct {
	Brief      json.RawMessage
	HasTrip    bool
	TripCities []string
}

type Agent struct {
	Solver    *solver.Client
	Providers []*Provider
	Timeout   time.Duration

	mu     sync.Mutex
	paused map[string]pause
}

type pause struct {
	until  time.Time
	reason string
}

func New(sol *solver.Client, providers []*Provider) *Agent {
	return &Agent{Solver: sol, Providers: providers, Timeout: defaultTimeout, paused: map[string]pause{}}
}

// FromEnv builds the provider chain. LLM_PROVIDER=mock (the offline default used by tests and scripts) means no model at
// all. Otherwise AGENT_LLM_ORDER (default "primary,groq") lists the models to try: "primary" is the LLM_* provider (for
// the demo, Gemini Flash) and "groq" is the GROQ_* provider when a key is set.
func FromEnv(getenv func(string) string, sol *solver.Client) *Agent {
	if p := getenv("LLM_PROVIDER"); p == "" || p == "mock" {
		return New(sol, nil)
	}
	order := strings.Split(strings.ReplaceAll(orDefault(getenv("AGENT_LLM_ORDER"), "primary,groq"), " ", ""), ",")
	var chain []*Provider
	for _, name := range order {
		switch name {
		case "primary":
			c, err := llm.FromEnv(getenv)
			if err != nil || c.Name() == "mock" {
				slog.Warn("agent: primary language model not available", "error", err)
				continue
			}
			label := getenv("LLM_PROVIDER")
			if strings.Contains(getenv("LLM_BASE_URL"), "generativelanguage") {
				label = "gemini"
			}
			chain = append(chain, &Provider{Name: label, Model: getenv("LLM_MODEL"), Client: c})
		case "groq":
			if key := getenv("GROQ_API_KEY"); key != "" {
				model := orDefault(getenv("GROQ_MODEL"), "openai/gpt-oss-120b")
				chain = append(chain, &Provider{Name: "groq", Model: model,
					Client: llm.NewOpenAI("openai", model, key, orDefault(getenv("GROQ_BASE_URL"), "https://api.groq.com/openai/v1"))})
			}
		}
	}
	return New(sol, chain)
}

func orDefault(s, d string) string {
	if s == "" {
		return d
	}
	return s
}

// Live reports whether any language model is configured.
func (a *Agent) Live() bool { return len(a.Providers) > 0 }

// Statuses lists each provider and whether it is currently paused.
func (a *Agent) Statuses() []Status {
	a.mu.Lock()
	defer a.mu.Unlock()
	out := make([]Status, 0, len(a.Providers))
	for _, p := range a.Providers {
		s := Status{Name: p.Name, Model: p.Model, State: "ready"}
		if z, ok := a.paused[p.Name]; ok && time.Now().Before(z.until) {
			s.State, s.Reason = "paused", z.reason
		}
		out = append(out, s)
	}
	return out
}

func (a *Agent) isPaused(name string) bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	z, ok := a.paused[name]
	return ok && time.Now().Before(z.until)
}

func (a *Agent) pauseFor(name string, err error) string {
	why := err.Error()
	d := pauseError
	if strings.Contains(why, "429") || strings.Contains(strings.ToLower(why), "quota") {
		d, why = pauseQuota, "rate limit or daily quota reached"
	} else if strings.Contains(why, "deadline") || strings.Contains(why, "timeout") {
		why = "too slow"
	} else if len(why) > 90 {
		why = why[:90]
	}
	a.mu.Lock()
	a.paused[name] = pause{until: time.Now().Add(d), reason: why}
	a.mu.Unlock()
	return why
}

// Intent returns the model's Intent (as the validated JSON object) or nil with the reason the rules should be used.
func (a *Agent) Intent(ctx context.Context, message string, st State) (map[string]any, Meta) {
	if !a.Live() {
		return nil, Meta{Source: "rules", Fallback: "offline mode: no language model is configured"}
	}
	var prompt struct {
		System string `json:"system"`
		User   string `json:"user"`
	}
	raw, err := a.Solver.Call(ctx, "POST", "/ws/intent/prompt", map[string]any{
		"message": message, "brief": nullable(st.Brief), "has_trip": st.HasTrip, "trip_cities": nonNil(st.TripCities)})
	if err != nil || json.Unmarshal(raw, &prompt) != nil {
		return nil, Meta{Source: "rules", Fallback: "could not prepare the request for the language model"}
	}
	last := "no language model is available right now"
	for _, p := range a.Providers {
		if a.isPaused(p.Name) {
			last = fmt.Sprintf("%s is paused (%s)", p.Name, a.statusReason(p.Name))
			continue
		}
		intent, why := a.ask(ctx, p, prompt.System, prompt.User, message)
		if intent != nil {
			return intent, Meta{Source: "llm", Provider: p.Name, Model: p.Model}
		}
		last = fmt.Sprintf("%s: %s", p.Name, why)
	}
	return nil, Meta{Source: "rules", Fallback: last}
}

func (a *Agent) statusReason(name string) string {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.paused[name].reason
}

// ask calls one provider, validates the reply as an Intent, and retries once with the validation error.
func (a *Agent) ask(ctx context.Context, p *Provider, system, user, message string) (map[string]any, string) {
	prompt := user
	for attempt := 0; attempt < 2; attempt++ {
		cctx, cancel := context.WithTimeout(ctx, a.Timeout)
		out, err := p.Client.Complete(cctx, system, prompt)
		cancel()
		if err != nil {
			return nil, a.pauseFor(p.Name, err)
		}
		obj, perr := extractObject(out)
		if perr == nil {
			obj["text"] = message
			vraw, verr := a.Solver.Call(ctx, "POST", "/ws/intent/validate", obj)
			var verdict struct {
				Valid  bool           `json:"valid"`
				Intent map[string]any `json:"intent"`
			}
			if verr == nil && json.Unmarshal(vraw, &verdict) == nil && verdict.Valid {
				return verdict.Intent, ""
			}
			perr = fmt.Errorf("it does not match the Intent schema")
		}
		prompt = user + "\n\nYour previous reply was invalid (" + perr.Error() + "). Reply with ONE JSON object only."
	}
	return nil, "the reply was not a valid Intent"
}

func extractObject(s string) (map[string]any, error) {
	start, end := strings.Index(s, "{"), strings.LastIndex(s, "}")
	if start < 0 || end <= start {
		return nil, fmt.Errorf("the reply is not a JSON object")
	}
	var m map[string]any
	if err := json.Unmarshal([]byte(s[start:end+1]), &m); err != nil {
		return nil, err
	}
	return m, nil
}

func nullable(r json.RawMessage) any {
	if len(r) == 0 || string(r) == "null" {
		return nil
	}
	return r
}

func nonNil(xs []string) []string {
	if xs == nil {
		return []string{}
	}
	return xs
}
