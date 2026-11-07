// Package llm is a provider-agnostic LLM client plus an offline, deterministic mock.
//
// The LLM only translates language into Fields (and explains solver output). It never produces
// prices, times, totals or feasibility judgements. Providers: mock (default, no key, covers the
// demo scripts), anthropic, openai (any OpenAI-compatible endpoint) and local.
package llm

import (
	"context"
	"fmt"
)

type Client interface {
	Name() string
	Complete(ctx context.Context, system, user string) (string, error)
}

// Fields is the LLM's structured reading of a traveller's request. City entries may be codes or
// names; intake normalises them. Zero values mean "not stated".
type Fields struct {
	Origin               string   `json:"origin,omitempty"`
	Cities               []string `json:"cities,omitempty"`
	NCities              int      `json:"n_cities,omitempty"`
	Region               string   `json:"region,omitempty"`
	Nights               int      `json:"nights,omitempty"`
	Adults               int      `json:"adults,omitempty"`
	Children             int      `json:"children,omitempty"`
	Budget               int      `json:"budget,omitempty"`
	DepartDate           string   `json:"depart_date,omitempty"`
	FlexDays             int      `json:"flex_days,omitempty"`
	Interests            []string `json:"interests,omitempty"`
	MinStars             int      `json:"min_stars,omitempty"`
	Pace                 string   `json:"pace,omitempty"`
	RequiredActivityTags []string `json:"required_activity_tags,omitempty"`
}

// FromEnv builds the client named by LLM_PROVIDER (default "mock").
func FromEnv(getenv func(string) string) (Client, error) {
	provider := getenv("LLM_PROVIDER")
	if provider == "" || provider == "mock" {
		return NewMock(), nil
	}
	model, key, base := getenv("LLM_MODEL"), getenv("LLM_API_KEY"), getenv("LLM_BASE_URL")
	switch provider {
	case "anthropic":
		if model == "" || key == "" {
			return nil, fmt.Errorf("LLM_PROVIDER=anthropic needs LLM_MODEL and LLM_API_KEY")
		}
		return NewAnthropic(model, key), nil
	case "openai", "local":
		if model == "" || (provider == "openai" && key == "") {
			return nil, fmt.Errorf("LLM_PROVIDER=%s needs LLM_MODEL%s", provider, map[bool]string{true: " and LLM_API_KEY", false: ""}[provider == "openai"])
		}
		if base == "" && provider == "openai" {
			base = "https://api.openai.com/v1"
		}
		return NewOpenAI(provider, model, key, base), nil
	}
	return nil, fmt.Errorf("unknown LLM_PROVIDER %q (mock | anthropic | openai | local)", provider)
}
