// Package mcpserver exposes Surely to any MCP client (Claude Desktop, Claude Code, ChatGPT).
//
// Read tools are free to call. Action tools (hold_trip, book_trip, apply_repair, cancel_item)
// require an approval token that only a human can mint (POST /api/approvals); there is no MCP
// tool that mints one, so an assistant that calls an action tool without a token is refused.
package mcpserver

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"

	"github.com/modelcontextprotocol/go-sdk/mcp"

	"surely/gateway/internal/core"
)

type (
	planIn struct {
		Request string         `json:"request,omitempty" jsonschema:"the traveller's request in plain language (use this OR spec)"`
		Spec    map[string]any `json:"spec,omitempty" jsonschema:"a TripSpec object (use this OR request)"`
	}
	idIn struct {
		BookingID string `json:"booking_id" jsonschema:"booking id such as BK-0001"`
	}
	explainIn struct {
		BookingIDs []string `json:"booking_ids" jsonschema:"booking ids of the options to compare"`
	}
	checkIn struct {
		BookingID string `json:"booking_id" jsonschema:"booking id whose itinerary should be re-checked by the independent checker"`
	}
	disruptIn struct {
		BookingID  string         `json:"booking_id"`
		Disruption map[string]any `json:"disruption" jsonschema:"kind: flight_cancelled|city_closed|hotel_overbooked|supplier_failure, plus city/start/end (city_closed), flight_ids, hotel_ids"`
	}
	actionIn struct {
		BookingID      string `json:"booking_id,omitempty"`
		ProposalID     string `json:"proposal_id,omitempty" jsonschema:"repair proposal id such as RP-0001 (apply_repair)"`
		ItemID         string `json:"item_id,omitempty" jsonschema:"item to cancel (cancel_item)"`
		ApprovalToken  string `json:"approval_token" jsonschema:"token a human advisor issued for exactly this action; without it the call is refused"`
		IdempotencyKey string `json:"idempotency_key,omitempty" jsonschema:"retry-safe key; reuse it when retrying"`
	}
)

func text(v any) (*mcp.CallToolResult, any, error) {
	var body []byte
	switch x := v.(type) {
	case string:
		body = []byte(x)
	case json.RawMessage:
		body = x
	default:
		body, _ = json.MarshalIndent(v, "", " ")
	}
	return &mcp.CallToolResult{Content: []mcp.Content{&mcp.TextContent{Text: string(body)}}}, nil, nil
}

// New builds the MCP server around the application service.
func New(app *core.App) *mcp.Server {
	s := mcp.NewServer(&mcp.Implementation{Name: "surely", Title: "Surely trip engine", Version: "0.1.0"}, nil)

	mcp.AddTool(s, &mcp.Tool{Name: "plan_trip", Description: "Plan a complex multi-city trip. Returns up to 3 options (cheapest, best experience, most flexible), each with an independent checker proof card (H1-H12), stored as quoted bookings. All inventory is SIMULATED."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in planIn) (*mcp.CallToolResult, any, error) {
			spec, err := resolveSpec(ctx, app, in)
			if err != nil {
				return nil, nil, err
			}
			if spec == nil {
				return text(map[string]any{"needs_clarification": true})
			}
			out, err := app.Plan(ctx, spec)
			if err != nil {
				return nil, nil, err
			}
			return text(out)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "get_trip", Description: "Get a quoted or booked trip (itinerary, items, statuses)."},
		func(_ context.Context, _ *mcp.CallToolRequest, in idIn) (*mcp.CallToolResult, any, error) {
			b, ok := app.Trips.Get(in.BookingID)
			if !ok {
				return nil, nil, fmt.Errorf("booking %s not found", in.BookingID)
			}
			return text(b)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "get_booking", Description: "Get a booking record, including each item's cancellation policy."},
		func(_ context.Context, _ *mcp.CallToolRequest, in idIn) (*mcp.CallToolResult, any, error) {
			b, ok := app.Trips.Get(in.BookingID)
			if !ok {
				return nil, nil, fmt.Errorf("booking %s not found", in.BookingID)
			}
			return text(b)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "get_vouchers", Description: "List the vouchers issued for a confirmed booking."},
		func(_ context.Context, _ *mcp.CallToolRequest, in idIn) (*mcp.CallToolResult, any, error) {
			b, ok := app.Trips.Get(in.BookingID)
			if !ok {
				return nil, nil, fmt.Errorf("booking %s not found", in.BookingID)
			}
			return text(map[string]any{"booking_id": b.ID, "status": b.Status, "vouchers": b.Vouchers()})
		})

	mcp.AddTool(s, &mcp.Tool{Name: "check_itinerary", Description: "Re-run the independent checker on a booking's itinerary and return the proof card."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in checkIn) (*mcp.CallToolResult, any, error) {
			b, ok := app.Trips.Get(in.BookingID)
			if !ok {
				return nil, nil, fmt.Errorf("booking %s not found", in.BookingID)
			}
			raw, err := app.Solver.Call(ctx, "POST", "/check", map[string]json.RawMessage{"spec": b.Spec, "itinerary": b.Itinerary})
			if err != nil {
				return nil, nil, errors.New("the checker could not be reached")
			}
			return text(json.RawMessage(raw))
		})

	mcp.AddTool(s, &mcp.Tool{Name: "explain_options", Description: "Explain how the given options differ in price, route, flexibility and experience."},
		func(_ context.Context, _ *mcp.CallToolRequest, in explainIn) (*mcp.CallToolResult, any, error) {
			t, err := app.Explain(in.BookingIDs)
			if err != nil {
				return nil, nil, err
			}
			return text(t)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "simulate_disruption", Description: "Inject a disruption into a booked trip and return which items it breaks and how urgent it is (guard). Changes nothing."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in disruptIn) (*mcp.CallToolResult, any, error) {
			d, _ := json.Marshal(in.Disruption)
			raw, err := app.Guard(ctx, in.BookingID, d)
			if err != nil {
				return nil, nil, err
			}
			return text(json.RawMessage(raw))
		})

	mcp.AddTool(s, &mcp.Tool{Name: "propose_repair", Description: "Propose a penalty-aware repair for a disruption: what is kept, what changes, penalties, price delta, a proof card, and a comparison with cancel-and-refund and naive re-planning. Changes nothing; apply it with apply_repair and a human approval token."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in disruptIn) (*mcp.CallToolResult, any, error) {
			d, _ := json.Marshal(in.Disruption)
			out, err := app.Simulate(ctx, in.BookingID, d)
			if err != nil {
				return nil, nil, err
			}
			return text(out)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "hold_trip", Description: "ACTION: place supplier holds on every item of a quoted booking. Requires an approval token from a human advisor."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in actionIn) (*mcp.CallToolResult, any, error) {
			res, b, err := app.Hold(ctx, in.BookingID, in.IdempotencyKey, in.ApprovalToken)
			return acted(res, b, err)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "book_trip", Description: "ACTION: confirm a held booking and issue vouchers. Requires an approval token from a human advisor."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in actionIn) (*mcp.CallToolResult, any, error) {
			res, b, err := app.Book(ctx, in.BookingID, in.IdempotencyKey, in.ApprovalToken)
			return acted(res, b, err)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "apply_repair", Description: "ACTION: apply a repair proposal to a booking (hold and confirm the new items, cancel the old, roll back on any failure). Requires an approval token from a human advisor; without one the call is refused."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in actionIn) (*mcp.CallToolResult, any, error) {
			res, b, err := app.ApplyRepair(ctx, in.ProposalID, in.IdempotencyKey, in.ApprovalToken)
			return acted(res, b, err)
		})

	mcp.AddTool(s, &mcp.Tool{Name: "cancel_item", Description: "ACTION: cancel one item of a booking. Requires an approval token from a human advisor."},
		func(ctx context.Context, _ *mcp.CallToolRequest, in actionIn) (*mcp.CallToolResult, any, error) {
			res, b, err := app.CancelItem(ctx, in.BookingID, in.ItemID, in.IdempotencyKey, in.ApprovalToken)
			return acted(res, b, err)
		})
	return s
}

func acted(res any, b any, err error) (*mcp.CallToolResult, any, error) {
	if err != nil {
		return nil, nil, err // approval refusals surface as tool errors starting "approval_required"
	}
	return text(map[string]any{"saga": res, "booking": b})
}

// resolveSpec turns either a TripSpec or a plain-language request into a spec. A request the
// intake cannot fully read comes back as questions (nil spec), never as a guess.
func resolveSpec(ctx context.Context, app *core.App, in planIn) (json.RawMessage, error) {
	if in.Spec != nil {
		return json.Marshal(in.Spec)
	}
	if in.Request == "" {
		return nil, errors.New("give either request (plain language) or spec (TripSpec)")
	}
	d, err := app.Intake.Compile(ctx, in.Request)
	if err != nil {
		return nil, err
	}
	if !d.Ready {
		return nil, fmt.Errorf("needs clarification: %v %v", d.Missing, d.Errors)
	}
	return d.Spec, nil
}
