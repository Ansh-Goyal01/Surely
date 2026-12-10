// Command gateway is the Surely gateway: REST + SSE (docs/API.md) and an MCP server (docs/MCP.md).
//
//	gateway               serve REST on 127.0.0.1:$GATEWAY_PORT, MCP (streamable HTTP) on /mcp
//	gateway -mcp-stdio    serve MCP over stdin/stdout (Claude Desktop, Claude Code)
package main

import (
	"context"
	"crypto/rand"
	"errors"
	"flag"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"surely/gateway/internal/agent"
	"surely/gateway/internal/api"
	"surely/gateway/internal/approval"
	"surely/gateway/internal/audit"
	"surely/gateway/internal/booking"
	"surely/gateway/internal/core"
	"surely/gateway/internal/intake"
	"surely/gateway/internal/llm"
	"surely/gateway/internal/mcpserver"
	"surely/gateway/internal/server"
	"surely/gateway/internal/solver"
	"surely/gateway/internal/trips"
)

const (
	defaultPort       = "8080"
	defaultSolverURL  = "http://127.0.0.1:8001"
	defaultToday      = "2027-05-20" // the demo clock: policies and penalties are evaluated against it
	defaultReports    = "../eval/reports"
	approvalTTL       = 15 * time.Minute
	readHeaderTimeout = 5 * time.Second
	shutdownTimeout   = 5 * time.Second
)

func main() {
	stdio := flag.Bool("mcp-stdio", false, "serve MCP over stdio instead of HTTP")
	flag.Parse()

	port := envOr("GATEWAY_PORT", defaultPort)
	solverURL := envOr("SOLVER_URL", defaultSolverURL)

	client, err := llm.FromEnv(os.Getenv)
	if err != nil {
		slog.Error("llm configuration", "error", err)
		os.Exit(1)
	}
	secret := []byte(os.Getenv("APPROVAL_SECRET"))
	if len(secret) == 0 {
		secret = make([]byte, 32)
		_, _ = rand.Read(secret) // tokens then die with the process, which is fine for a demo
	}
	sol, log, sup := solver.New(solverURL), audit.New(), booking.NewMock()
	app := core.New(&core.App{
		Solver: sol, Trips: trips.New(sup, log), Intake: &intake.Service{LLM: client, Solver: sol},
		Approvals: approval.NewIssuer(secret, approvalTTL), Audit: log, Supplier: sup,
		Today: envOr("SURELY_TODAY", defaultToday), ReportsDir: envOr("REPORTS_DIR", defaultReports), LLMName: client.Name(),
		Agent: agent.FromEnv(os.Getenv, sol),
	})
	mcpSrv := mcpserver.New(app)

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	if *stdio {
		slog.Info("mcp over stdio", "solver", solverURL, "llm", client.Name())
		if err := mcpSrv.Run(ctx, &mcp.StdioTransport{}); err != nil && ctx.Err() == nil {
			slog.Error("mcp stopped", "error", err)
			os.Exit(1)
		}
		return
	}

	srv := &http.Server{
		// Loopback only: this is a dev/demo gateway, not an internet-facing service.
		Addr: "127.0.0.1:" + port,
		Handler: server.New(server.Config{SolverURL: solverURL, Mount: func(mux *http.ServeMux) {
			api.Register(mux, app)
			mux.Handle("/mcp", mcp.NewStreamableHTTPHandler(func(*http.Request) *mcp.Server { return mcpSrv }, nil))
		}}),
		ReadHeaderTimeout: readHeaderTimeout,
	}
	go func() {
		<-ctx.Done()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), shutdownTimeout)
		defer cancel()
		if err := srv.Shutdown(shutdownCtx); err != nil {
			slog.Error("graceful shutdown failed", "error", err)
		}
	}()

	slog.Info("gateway listening", "addr", srv.Addr, "solver", solverURL, "llm", client.Name(), "today", app.Today)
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
