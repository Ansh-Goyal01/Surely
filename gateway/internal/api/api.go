// Package api exposes the application service over REST and Server-Sent Events (docs/API.md).
package api

import (
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"time"

	"surely/gateway/internal/core"
	"surely/gateway/internal/intake"
	"surely/gateway/internal/solver"
	"surely/gateway/internal/trips"
)

const (
	maxBody       = 8 << 20
	ssePoll       = 250 * time.Millisecond
	approvalActor = "advisor"
)

type handler struct{ app *core.App }

// Register mounts every /api route on mux.
func Register(mux *http.ServeMux, app *core.App) {
	h := &handler{app}
	mux.HandleFunc("GET /api/meta", func(w http.ResponseWriter, _ *http.Request) { writeJSON(w, 200, app.Meta()) })
	mux.HandleFunc("POST /api/intake", h.intake)
	mux.HandleFunc("POST /api/intake/refine", h.refine)
	mux.HandleFunc("POST /api/intake/questions", h.questions)
	mux.HandleFunc("POST /api/plan", h.plan)
	mux.HandleFunc("POST /api/check", h.passthrough("/check"))
	mux.HandleFunc("POST /api/recommend", h.passthrough("/recommend"))
	mux.HandleFunc("GET /api/cities", h.cities)
	mux.HandleFunc("GET /api/trips", func(w http.ResponseWriter, _ *http.Request) { writeJSON(w, 200, app.Trips.List()) })
	mux.HandleFunc("GET /api/trips/{id}", h.trip)
	mux.HandleFunc("POST /api/trips/{id}/hold", h.action("hold"))
	mux.HandleFunc("POST /api/trips/{id}/book", h.action("book"))
	mux.HandleFunc("POST /api/trips/{id}/cancel", h.action("cancel"))
	mux.HandleFunc("POST /api/trips/{id}/ask", h.ask)
	mux.HandleFunc("POST /api/trips/{id}/explain", h.explain)
	mux.HandleFunc("POST /api/disruptions", h.disrupt)
	mux.HandleFunc("POST /api/repairs/{id}/apply", h.apply)
	mux.HandleFunc("POST /api/approvals", h.approve)
	mux.HandleFunc("GET /api/audit", func(w http.ResponseWriter, _ *http.Request) { writeJSON(w, 200, app.Audit.Entries()) })
	mux.HandleFunc("GET /api/events", h.events)
	mux.HandleFunc("GET /api/reports/{name}", h.report)
	mux.HandleFunc("POST /api/demo/reset", func(w http.ResponseWriter, _ *http.Request) { app.Reset(); writeJSON(w, 200, map[string]string{"status": "reset"}) })
	h.registerWorkspace(mux) // Phase 7: the one-stop trip workspace (agent turns, plan stream, register, /ws proxy)
}

// ---- plumbing --------------------------------------------------------------------------

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	if err := json.NewEncoder(w).Encode(v); err != nil {
		slog.Error("write response failed", "error", err)
	}
}

func fail(w http.ResponseWriter, err error) {
	var approvalErr *core.ApprovalError
	var statusErr *solver.StatusError
	switch {
	case errors.As(err, &approvalErr):
		writeJSON(w, http.StatusForbidden, map[string]any{"error": "approval_required", "detail": approvalErr.Err.Error()})
	case errors.Is(err, trips.ErrNotFound), errors.Is(err, core.ErrNoProposal):
		writeJSON(w, http.StatusNotFound, map[string]string{"error": "not_found", "detail": err.Error()})
	case errors.Is(err, core.ErrNotValid):
		writeJSON(w, http.StatusConflict, map[string]string{"error": "not_valid", "detail": err.Error()})
	case errors.Is(err, trips.ErrState):
		writeJSON(w, http.StatusConflict, map[string]string{"error": "wrong_state", "detail": err.Error()})
	case errors.As(err, &statusErr) && statusErr.Code == http.StatusUnprocessableEntity:
		writeJSON(w, http.StatusUnprocessableEntity, map[string]string{"error": "invalid_request", "detail": statusErr.Body})
	default:
		slog.Error("request failed", "error", err) // detail stays in the log
		writeJSON(w, http.StatusBadGateway, map[string]string{"error": "upstream_error", "detail": "the planning service could not complete the request"})
	}
}

func decode(w http.ResponseWriter, r *http.Request, v any) bool {
	r.Body = http.MaxBytesReader(w, r.Body, maxBody)
	if err := json.NewDecoder(r.Body).Decode(v); err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]string{"error": "bad_request", "detail": err.Error()})
		return false
	}
	return true
}

// ---- intake, planning -----------------------------------------------------------------

func (h *handler) intake(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Text string `json:"text"`
	}
	if !decode(w, r, &in) {
		return
	}
	d, err := h.app.Intake.Compile(r.Context(), in.Text)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, d)
}

func (h *handler) refine(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Draft intake.Draft `json:"draft"`
		Text  string       `json:"text"`
	}
	if !decode(w, r, &in) {
		return
	}
	d, err := h.app.Intake.Refine(r.Context(), in.Draft, in.Text)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, d)
}

func (h *handler) questions(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Draft intake.Draft `json:"draft"`
	}
	if !decode(w, r, &in) {
		return
	}
	qs, err := h.app.Intake.Questions(r.Context(), in.Draft)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, map[string]any{"questions": append([]intake.Question{}, qs...)})
}

func (h *handler) plan(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Spec json.RawMessage `json:"spec"`
	}
	if !decode(w, r, &in) {
		return
	}
	out, err := h.app.Plan(r.Context(), in.Spec)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, out)
}

func (h *handler) passthrough(path string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		var in json.RawMessage
		if !decode(w, r, &in) {
			return
		}
		raw, err := h.app.Solver.Call(r.Context(), "POST", path, in)
		if err != nil {
			fail(w, err)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write(raw)
	}
}

func (h *handler) cities(w http.ResponseWriter, r *http.Request) {
	raw, err := h.app.Solver.Call(r.Context(), "GET", "/inventory/cities", nil)
	if err != nil {
		fail(w, err)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	_, _ = w.Write(raw)
}

// ---- trips ------------------------------------------------------------------------------

func (h *handler) trip(w http.ResponseWriter, r *http.Request) {
	b, ok := h.app.Trips.Get(r.PathValue("id"))
	if !ok {
		fail(w, trips.ErrNotFound)
		return
	}
	writeJSON(w, 200, b)
}

type actionIn struct {
	ApprovalToken  string `json:"approval_token"`
	IdempotencyKey string `json:"idempotency_key"`
	ItemID         string `json:"item_id"`
}

func (h *handler) action(kind string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		var in actionIn
		if !decode(w, r, &in) {
			return
		}
		id := r.PathValue("id")
		var res any
		var b trips.Booking
		var err error
		switch kind {
		case "hold":
			res, b, err = withResult(h.app.Hold(r.Context(), id, in.IdempotencyKey, in.ApprovalToken))
		case "book":
			res, b, err = withResult(h.app.Book(r.Context(), id, in.IdempotencyKey, in.ApprovalToken))
		default:
			res, b, err = withResult(h.app.CancelItem(r.Context(), id, in.ItemID, in.IdempotencyKey, in.ApprovalToken))
		}
		if err != nil {
			fail(w, err)
			return
		}
		writeJSON(w, 200, map[string]any{"saga": res, "booking": b})
	}
}

func withResult[R any](res R, b trips.Booking, err error) (any, trips.Booking, error) { return res, b, err }

func (h *handler) ask(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Question string `json:"question"`
	}
	if !decode(w, r, &in) {
		return
	}
	a, err := h.app.Ask(r.PathValue("id"), in.Question)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, a)
}

func (h *handler) explain(w http.ResponseWriter, r *http.Request) {
	var in struct {
		BookingIDs []string `json:"booking_ids"`
	}
	if !decode(w, r, &in) {
		return
	}
	if len(in.BookingIDs) == 0 {
		in.BookingIDs = []string{r.PathValue("id")}
	}
	text, err := h.app.Explain(in.BookingIDs)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, map[string]string{"text": text})
}

// ---- disruption, repair, approval -----------------------------------------------------------

func (h *handler) disrupt(w http.ResponseWriter, r *http.Request) {
	var in struct {
		TripID     string          `json:"trip_id"`
		Disruption json.RawMessage `json:"disruption"`
	}
	if !decode(w, r, &in) {
		return
	}
	out, err := h.app.Simulate(r.Context(), in.TripID, in.Disruption)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, out)
}

func (h *handler) apply(w http.ResponseWriter, r *http.Request) {
	var in actionIn
	if !decode(w, r, &in) {
		return
	}
	res, b, err := h.app.ApplyRepair(r.Context(), r.PathValue("id"), in.IdempotencyKey, in.ApprovalToken)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, map[string]any{"saga": res, "booking": b})
}

// approve is the HUMAN step: the advisor presses Approve. It is deliberately not an MCP tool, so
// an AI assistant can propose but never authorise. (A production build would authenticate the
// advisor here; the demo trusts the caller.)
func (h *handler) approve(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Action   string `json:"action"`
		Resource string `json:"resource"`
		Approver string `json:"approver"`
	}
	if !decode(w, r, &in) {
		return
	}
	if in.Action == "" || in.Resource == "" {
		writeJSON(w, http.StatusBadRequest, map[string]string{"error": "bad_request", "detail": "action and resource are required"})
		return
	}
	if in.Approver == "" {
		in.Approver = approvalActor
	}
	tok, exp := h.app.Approvals.Issue(in.Action, in.Resource, in.Approver)
	h.app.Audit.Record(in.Approver, "approval_issued", in.Resource, in.Action)
	writeJSON(w, 200, map[string]any{"approval_token": tok, "expires_at": exp, "action": in.Action, "resource": in.Resource})
}

// ---- events, reports ---------------------------------------------------------------------

// events streams the audit log (every saga step) as Server-Sent Events.
func (h *handler) events(w http.ResponseWriter, r *http.Request) {
	flusher, ok := w.(http.Flusher)
	if !ok {
		writeJSON(w, 500, map[string]string{"error": "streaming unsupported"})
		return
	}
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	fmt.Fprint(w, "event: ready\ndata: {}\n\n")
	flusher.Flush()
	sent := 0
	tick := time.NewTicker(ssePoll)
	defer tick.Stop()
	for {
		entries := h.app.Audit.Entries()
		if len(entries) < sent {
			sent = 0 // log was reset
		}
		for ; sent < len(entries); sent++ {
			line, _ := json.Marshal(entries[sent])
			fmt.Fprintf(w, "data: %s\n\n", line)
		}
		flusher.Flush()
		select {
		case <-r.Context().Done():
			return
		case <-tick.C:
		}
	}
}

func (h *handler) report(w http.ResponseWriter, r *http.Request) {
	data, ctype, err := h.app.Report(r.PathValue("name"))
	if err != nil {
		status := http.StatusNotFound
		detail := "this report has not been generated yet: run its eval script"
		if !errors.Is(err, os.ErrNotExist) {
			status, detail = http.StatusInternalServerError, "could not read the report"
		}
		writeJSON(w, status, map[string]string{"error": "not_found", "detail": detail})
		return
	}
	w.Header().Set("Content-Type", ctype)
	_, _ = w.Write(data)
}

