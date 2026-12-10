package api

import (
	"bytes"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"io"
	"net/http"
	"sync"
	"time"

	"surely/gateway/internal/agent"
)

// registerWorkspace mounts the Phase 7 routes. The language model is used only to translate a message into an Intent
// (see package agent); everything the traveller reads is computed by the solver service and passed through here.
func (h *handler) registerWorkspace(mux *http.ServeMux) {
	mux.HandleFunc("POST /api/ws/turn", h.wsTurn)
	mux.HandleFunc("POST /api/ws/register", h.wsRegister)
	mux.HandleFunc("POST /api/ws/share", h.wsShare)
	mux.HandleFunc("GET /api/ws/shared/{token}", h.wsShared)
	mux.HandleFunc("POST /api/ws/shared/{token}/approve", h.wsApprove)
	mux.HandleFunc("POST /api/ws/{rest...}", h.wsProxy)
	mux.HandleFunc("GET /api/ws/{rest...}", h.wsProxy)
}

// wsTurn runs one conversational turn: a real model (if configured and healthy) proposes the Intent, otherwise the
// solver's rule-based parser does; the solver then executes it. The reply says which one was used.
func (h *handler) wsTurn(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Message string          `json:"message"`
		State   json.RawMessage `json:"state"`
	}
	if !decode(w, r, &in) {
		return
	}
	state := map[string]json.RawMessage{}
	_ = json.Unmarshal(in.State, &state)
	if _, ok := state["today"]; !ok {
		today, _ := json.Marshal(h.app.Today)
		state["today"] = today
	}
	var head struct {
		Brief struct {
			Cities []struct {
				Code string `json:"code"`
			} `json:"cities"`
		} `json:"brief"`
		Itinerary struct {
			Stays []struct {
				City string `json:"city"`
			} `json:"stays"`
		} `json:"itinerary"`
	}
	raw, _ := json.Marshal(state)
	_ = json.Unmarshal(raw, &head)
	var cities []string
	for _, s := range head.Itinerary.Stays {
		cities = append(cities, s.City)
	}
	if len(cities) == 0 {
		for _, c := range head.Brief.Cities {
			cities = append(cities, c.Code)
		}
	}
	meta := agent.Meta{Source: "rules", Fallback: "offline mode"}
	var intent map[string]any
	if h.app.Agent != nil {
		intent, meta = h.app.Agent.Intent(r.Context(), in.Message, agent.State{
			Brief: state["brief"], HasTrip: len(head.Itinerary.Stays) > 0, TripCities: cities})
	}
	body := map[string]any{"message": in.Message, "state": json.RawMessage(raw)}
	if intent != nil {
		body["intent"] = intent
	}
	out, err := h.app.Solver.Call(r.Context(), "POST", "/ws/turn", body)
	if err != nil {
		fail(w, err)
		return
	}
	var result map[string]json.RawMessage
	if json.Unmarshal(out, &result) != nil {
		fail(w, io.ErrUnexpectedEOF)
		return
	}
	result["agent"], _ = json.Marshal(meta)
	writeJSON(w, 200, result)
}

// wsRegister stores proved trips as quotes so they can be held and booked (each is re-checked first).
func (h *handler) wsRegister(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Spec        json.RawMessage   `json:"spec"`
		Itineraries []json.RawMessage `json:"itineraries"`
	}
	if !decode(w, r, &in) {
		return
	}
	opts, err := h.app.Register(r.Context(), in.Spec, in.Itineraries)
	if err != nil {
		fail(w, err)
		return
	}
	writeJSON(w, 200, map[string]any{"options": opts})
}

// shared holds read-only snapshots (traveller pages) and client quotes by token. In memory and local: a link only works
// on this machine while the gateway runs, which is all a simulated demo needs.
type sharedItem struct {
	Payload    json.RawMessage `json:"payload"`
	Approved   bool            `json:"approved"`
	ApprovedAt string          `json:"approved_at,omitempty"`
}

var shared = struct {
	sync.Mutex
	items map[string]*sharedItem
}{items: map[string]*sharedItem{}}

// wsShare stores a snapshot and returns its token. A caller may name the token (a quote uses its quote number).
func (h *handler) wsShare(w http.ResponseWriter, r *http.Request) {
	var in struct {
		Token   string          `json:"token"`
		Payload json.RawMessage `json:"payload"`
	}
	if !decode(w, r, &in) {
		return
	}
	token := in.Token
	if token == "" {
		b := make([]byte, 8)
		_, _ = rand.Read(b)
		token = hex.EncodeToString(b)
	}
	shared.Lock()
	shared.items[token] = &sharedItem{Payload: in.Payload}
	shared.Unlock()
	h.app.Audit.Record("gateway", "share", token, "snapshot stored")
	writeJSON(w, 200, map[string]string{"token": token})
}

func (h *handler) wsShared(w http.ResponseWriter, r *http.Request) {
	shared.Lock()
	item, ok := shared.items[r.PathValue("token")]
	shared.Unlock()
	if !ok {
		writeJSON(w, http.StatusNotFound, map[string]string{"error": "not_found", "detail": "this link is not known to this gateway (links only work on this machine while it runs)"})
		return
	}
	writeJSON(w, 200, item)
}

// wsApprove records the client's approval of a quote. SIMULATED: no money moves and nothing is booked.
func (h *handler) wsApprove(w http.ResponseWriter, r *http.Request) {
	token := r.PathValue("token")
	shared.Lock()
	item, ok := shared.items[token]
	if ok {
		item.Approved, item.ApprovedAt = true, time.Now().UTC().Format(time.RFC3339)
	}
	shared.Unlock()
	if !ok {
		writeJSON(w, http.StatusNotFound, map[string]string{"error": "not_found", "detail": "unknown quote"})
		return
	}
	h.app.Audit.Record("client", "quote_approved", token, "simulated approval")
	writeJSON(w, 200, item)
}

// wsProxy forwards /api/ws/* to the solver's /ws/* and streams the answer, so server-sent plan progress reaches the
// browser as it happens instead of after the plan is finished.
func (h *handler) wsProxy(w http.ResponseWriter, r *http.Request) {
	body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxBody))
	if err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]string{"error": "bad_request", "detail": err.Error()})
		return
	}
	resp, err := h.app.Solver.Open(r.Context(), r.Method, "/ws/"+r.PathValue("rest"), bytes.NewReader(body), r.Header.Get("Content-Type"))
	if err != nil {
		fail(w, err)
		return
	}
	defer resp.Body.Close()
	if ct := resp.Header.Get("Content-Type"); ct != "" {
		w.Header().Set("Content-Type", ct)
	}
	w.Header().Set("Cache-Control", "no-cache")
	w.WriteHeader(resp.StatusCode)
	flusher, _ := w.(http.Flusher)
	buf := make([]byte, 4096)
	for {
		n, readErr := resp.Body.Read(buf)
		if n > 0 {
			if _, werr := w.Write(buf[:n]); werr != nil {
				return
			}
			if flusher != nil {
				flusher.Flush()
			}
		}
		if readErr != nil {
			return
		}
	}
}
