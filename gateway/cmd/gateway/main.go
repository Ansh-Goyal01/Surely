// Command gateway is the SUTRA gateway: REST today, SSE and MCP from Phase 4.
package main

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"sutra/gateway/internal/server"
)

const (
	defaultPort       = "8080"
	defaultSolverURL  = "http://127.0.0.1:8001"
	readHeaderTimeout = 5 * time.Second
	shutdownTimeout   = 5 * time.Second
)

func main() {
	port := envOr("GATEWAY_PORT", defaultPort)
	solverURL := envOr("SOLVER_URL", defaultSolverURL)

	srv := &http.Server{
		// Loopback only: this is a dev/demo gateway, not an internet-facing service.
		Addr:              "127.0.0.1:" + port,
		Handler:           server.New(server.Config{SolverURL: solverURL}),
		ReadHeaderTimeout: readHeaderTimeout,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		<-ctx.Done()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), shutdownTimeout)
		defer cancel()
		if err := srv.Shutdown(shutdownCtx); err != nil {
			slog.Error("graceful shutdown failed", "error", err)
		}
	}()

	slog.Info("gateway listening", "addr", srv.Addr, "solver", solverURL)
	if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
		slog.Error("gateway stopped", "error", err)
		os.Exit(1)
	}
}

func envOr(key, fallback string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return fallback
}
