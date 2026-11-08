package llm

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

// replies serves the given status codes in order (the last one repeats) and counts the calls.
func replies(t *testing.T, codes ...int) (*httptest.Server, *atomic.Int32) {
	t.Helper()
	var calls atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		if len(body) == 0 {
			t.Errorf("call %d arrived with an empty body", calls.Load()+1)
		}
		n := int(calls.Add(1))
		code := codes[min(n, len(codes))-1]
		w.WriteHeader(code)
		if code == http.StatusOK {
			_, _ = w.Write([]byte(`{"choices":[{"message":{"content":"{\"ok\":true}"}}]}`))
		}
	}))
	t.Cleanup(srv.Close)
	return srv, &calls
}

func fastBackoff(t *testing.T) {
	t.Helper()
	old := retryBackoff
	retryBackoff = func(int) time.Duration { return time.Millisecond }
	t.Cleanup(func() { retryBackoff = old })
}

func TestOverloadedProviderIsRetriedWithTheSameBody(t *testing.T) {
	fastBackoff(t)
	srv, calls := replies(t, 503, 429, 200)
	got, err := NewOpenAI("openai", "m", "k", srv.URL).Complete(context.Background(), "sys", "user")
	if err != nil || got != `{"ok":true}` {
		t.Fatalf("got %q, %v; want the reply after two transient failures", got, err)
	}
	if calls.Load() != 3 {
		t.Fatalf("calls = %d, want 3", calls.Load())
	}
}

func TestClientErrorsAreNotRetried(t *testing.T) {
	fastBackoff(t)
	srv, calls := replies(t, 400)
	if _, err := NewOpenAI("openai", "m", "k", srv.URL).Complete(context.Background(), "sys", "user"); err == nil {
		t.Fatal("want an error for 400")
	}
	if calls.Load() != 1 {
		t.Fatalf("calls = %d, want 1 (a bad request will not get better)", calls.Load())
	}
}

func TestRetriesStopAfterTheLimit(t *testing.T) {
	fastBackoff(t)
	srv, calls := replies(t, 503)
	if _, err := NewOpenAI("openai", "m", "k", srv.URL).Complete(context.Background(), "sys", "user"); err == nil {
		t.Fatal("want an error when the provider stays overloaded")
	}
	if calls.Load() != 1+maxRetries {
		t.Fatalf("calls = %d, want %d", calls.Load(), 1+maxRetries)
	}
}

func TestRetryWaitStopsWhenTheCallerGivesUp(t *testing.T) {
	old := retryBackoff
	retryBackoff = func(int) time.Duration { return time.Hour }
	t.Cleanup(func() { retryBackoff = old })
	srv, _ := replies(t, 503)
	ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer cancel()
	started := time.Now()
	if _, err := NewOpenAI("openai", "m", "k", srv.URL).Complete(ctx, "sys", "user"); err == nil {
		t.Fatal("want an error once the context ends")
	}
	if time.Since(started) > 5*time.Second {
		t.Fatal("the retry wait ignored the caller's deadline")
	}
}
