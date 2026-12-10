package agent_test

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"

	"surely/gateway/internal/agent"
	"surely/gateway/internal/solver"
)

// scripted is a language model that returns canned replies in order.
type scripted struct {
	replies []string
	errs    []error
	calls   atomic.Int32
}

func (s *scripted) Name() string { return "scripted" }
func (s *scripted) Complete(context.Context, string, string) (string, error) {
	i := int(s.calls.Add(1)) - 1
	if i < len(s.errs) && s.errs[i] != nil {
		return "", s.errs[i]
	}
	if i < len(s.replies) {
		return s.replies[i], nil
	}
	return "", errors.New("no more replies")
}

// fakeSolver answers the two endpoints the agent uses: it accepts intents whose kind is a known one.
func fakeSolver(t *testing.T) *solver.Client {
	t.Helper()
	mux := http.NewServeMux()
	mux.HandleFunc("POST /ws/intent/prompt", func(w http.ResponseWriter, _ *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]string{"system": "sys", "user": "usr"})
	})
	mux.HandleFunc("POST /ws/intent/validate", func(w http.ResponseWriter, r *http.Request) {
		var in map[string]any
		_ = json.NewDecoder(r.Body).Decode(&in)
		ok := in["kind"] == "plan" || in["kind"] == "ask"
		out := map[string]any{"valid": ok}
		if ok {
			out["intent"] = in
		}
		_ = json.NewEncoder(w).Encode(out)
	})
	srv := httptest.NewServer(mux)
	t.Cleanup(srv.Close)
	return solver.New(srv.URL)
}

func TestOfflineModeUsesTheRules(t *testing.T) {
	a := agent.New(fakeSolver(t), nil)
	intent, meta := a.Intent(context.Background(), "hello", agent.State{})
	if intent != nil || meta.Source != "rules" || meta.Fallback == "" {
		t.Fatalf("want rules with a reason, got %v %+v", intent, meta)
	}
}

func TestValidModelReplyIsUsed(t *testing.T) {
	m := &scripted{replies: []string{"Sure! ```json\n{\"kind\":\"ask\",\"topic\":\"visa\"}\n```"}}
	a := agent.New(fakeSolver(t), []*agent.Provider{{Name: "groq", Model: "m", Client: m}})
	intent, meta := a.Intent(context.Background(), "do I need a visa", agent.State{})
	if intent == nil || meta.Source != "llm" || meta.Provider != "groq" || intent["kind"] != "ask" {
		t.Fatalf("got %v %+v", intent, meta)
	}
}

func TestInvalidReplyIsRetriedOnceThenFallsBack(t *testing.T) {
	m := &scripted{replies: []string{`{"kind":"nonsense"}`, `not json at all`}}
	a := agent.New(fakeSolver(t), []*agent.Provider{{Name: "groq", Model: "m", Client: m}})
	intent, meta := a.Intent(context.Background(), "x", agent.State{})
	if intent != nil || meta.Source != "rules" || m.calls.Load() != 2 {
		t.Fatalf("want 2 calls then rules, got calls=%d %v %+v", m.calls.Load(), intent, meta)
	}
}

func TestSecondProviderIsUsedWhenTheFirstIsRateLimitedAndTheFirstIsPaused(t *testing.T) {
	first := &scripted{errs: []error{errors.New("llm returned 429 RESOURCE_EXHAUSTED")}}
	second := &scripted{replies: []string{`{"kind":"plan"}`, `{"kind":"plan"}`}}
	a := agent.New(fakeSolver(t), []*agent.Provider{{Name: "gemini", Client: first}, {Name: "groq", Client: second}})
	_, meta := a.Intent(context.Background(), "x", agent.State{})
	if meta.Provider != "groq" {
		t.Fatalf("want groq, got %+v", meta)
	}
	_, _ = a.Intent(context.Background(), "y", agent.State{})
	if first.calls.Load() != 1 {
		t.Fatalf("a rate-limited provider must be paused, but it was called %d times", first.calls.Load())
	}
	paused := false
	for _, s := range a.Statuses() {
		if s.Name == "gemini" && s.State == "paused" {
			paused = true
		}
	}
	if !paused {
		t.Fatal("status should show gemini as paused")
	}
}

func TestEveryProviderFailingFallsBackToTheRules(t *testing.T) {
	a := agent.New(fakeSolver(t), []*agent.Provider{{Name: "gemini", Client: &scripted{errs: []error{errors.New("timeout")}}}})
	intent, meta := a.Intent(context.Background(), "x", agent.State{})
	if intent != nil || meta.Source != "rules" || meta.Fallback == "" {
		t.Fatalf("got %v %+v", intent, meta)
	}
}

func TestMockProviderMeansNoModel(t *testing.T) {
	env := map[string]string{"LLM_PROVIDER": "mock", "GROQ_API_KEY": "present-but-must-be-ignored"}
	a := agent.FromEnv(func(k string) string { return env[k] }, fakeSolver(t))
	if a.Live() {
		t.Fatal("LLM_PROVIDER=mock must keep the whole system offline, even when a Groq key is present")
	}
}
