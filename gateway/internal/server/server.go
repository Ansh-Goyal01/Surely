// Package server wires the gateway's HTTP routes.
//
// Phase 0 exposes only /healthz and /api/hello. REST, SSE and MCP arrive in Phase 4.
package server

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"strings"
	"time"
)

const (
	solverTimeout = 3 * time.Second
	maxSolverBody = 1 << 20 // 1 MiB is far more than a health payload
)

// Config holds the gateway's dependencies.
type Config struct {
	SolverURL string
	// Client is optional; a client with a short timeout is used when nil.
	Client *http.Client
	// Mount is optional: it registers further routes (REST API, MCP) on the same mux.
	Mount func(*http.ServeMux)
}

type gateway struct {
	solverURL string
	client    *http.Client
}

// New returns the gateway's HTTP handler. Method-qualified patterns make Go's mux
// answer 405 for any method other than GET.
func New(cfg Config) http.Handler {
	client := cfg.Client
	if client == nil {
		client = &http.Client{Timeout: solverTimeout}
	}
	g := &gateway{solverURL: strings.TrimRight(cfg.SolverURL, "/"), client: client}

	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", g.healthz)
	mux.HandleFunc("GET /api/hello", g.hello)
	if cfg.Mount != nil {
		cfg.Mount(mux)
	}
	return mux
}

func (g *gateway) healthz(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]any{"status": "ok", "service": "gateway"})
}

func (g *gateway) hello(w http.ResponseWriter, r *http.Request) {
	solver, err := g.solverHealth(r.Context())
	if err != nil {
		// Detail stays in the server log; the client gets a generic message.
		slog.Error("solver health check failed", "error", err)
		writeJSON(w, http.StatusBadGateway, map[string]any{
			"status":  "error",
			"service": "gateway",
			"error":   "solver unavailable",
		})
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"status":  "ok",
		"service": "gateway",
		"solver":  solver,
	})
}

func (g *gateway) solverHealth(ctx context.Context) (json.RawMessage, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, g.solverURL+"/health", nil)
	if err != nil {
		return nil, fmt.Errorf("build solver request: %w", err)
	}
	resp, err := g.client.Do(req)
	if err != nil {
		return nil, fmt.Errorf("call solver: %w", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("solver returned status %d", resp.StatusCode)
	}
	body, err := io.ReadAll(io.LimitReader(resp.Body, maxSolverBody))
	if err != nil {
		return nil, fmt.Errorf("read solver response: %w", err)
	}
	if !json.Valid(body) {
		return nil, fmt.Errorf("solver returned invalid JSON")
	}
	return body, nil
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	if err := json.NewEncoder(w).Encode(payload); err != nil {
		slog.Error("write response failed", "error", err)
	}
}
