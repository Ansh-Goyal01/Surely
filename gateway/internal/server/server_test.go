package server_test

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"surely/gateway/internal/server"
)

func solverStub(t *testing.T, status int, body string) *httptest.Server {
	t.Helper()
	stub := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/health" {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(status)
		_, _ = w.Write([]byte(body))
	}))
	t.Cleanup(stub.Close)
	return stub
}

func do(t *testing.T, h http.Handler, method, path string) (*httptest.ResponseRecorder, map[string]any) {
	t.Helper()
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest(method, path, nil))
	body := map[string]any{}
	_ = json.Unmarshal(rec.Body.Bytes(), &body)
	return rec, body
}

func TestHealthzReportsGatewayOk(t *testing.T) {
	h := server.New(server.Config{SolverURL: "http://unused.invalid"})

	rec, body := do(t, h, http.MethodGet, "/healthz")

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200", rec.Code)
	}
	if body["status"] != "ok" || body["service"] != "gateway" {
		t.Fatalf("body = %v, want status ok from gateway", body)
	}
}

func TestHelloRelaysTheSolverHealth(t *testing.T) {
	stub := solverStub(t, http.StatusOK, `{"status":"ok","service":"solver","ortools":"9.15.0"}`)
	h := server.New(server.Config{SolverURL: stub.URL})

	rec, body := do(t, h, http.MethodGet, "/api/hello")

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200", rec.Code)
	}
	solver, ok := body["solver"].(map[string]any)
	if !ok || solver["service"] != "solver" || solver["ortools"] != "9.15.0" {
		t.Fatalf("solver = %v, want the relayed solver health", body["solver"])
	}
}

func TestHelloReturns502WhenTheSolverIsUnreachable(t *testing.T) {
	stub := solverStub(t, http.StatusOK, `{}`)
	unreachable := stub.URL
	stub.Close()
	h := server.New(server.Config{SolverURL: unreachable})

	rec, body := do(t, h, http.MethodGet, "/api/hello")

	if rec.Code != http.StatusBadGateway {
		t.Fatalf("status = %d, want 502", rec.Code)
	}
	if body["status"] != "error" || body["error"] == nil {
		t.Fatalf("body = %v, want an error body", body)
	}
}

func TestHelloReturns502WhenTheSolverReportsAFailure(t *testing.T) {
	stub := solverStub(t, http.StatusInternalServerError, `{"detail":"boom"}`)
	h := server.New(server.Config{SolverURL: stub.URL})

	rec, body := do(t, h, http.MethodGet, "/api/hello")

	if rec.Code != http.StatusBadGateway {
		t.Fatalf("status = %d, want 502", rec.Code)
	}
	if body["status"] != "error" {
		t.Fatalf("body = %v, want status error", body)
	}
}

func TestOnlyGetIsAllowed(t *testing.T) {
	h := server.New(server.Config{SolverURL: "http://unused.invalid"})

	rec, _ := do(t, h, http.MethodPost, "/api/hello")

	if rec.Code != http.StatusMethodNotAllowed {
		t.Fatalf("status = %d, want 405", rec.Code)
	}
}
