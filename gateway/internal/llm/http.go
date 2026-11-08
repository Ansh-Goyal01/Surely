package llm

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

const (
	anthropicURL = "https://api.anthropic.com/v1/messages"
	maxTokens    = 2000
)

var httpClient = &http.Client{Timeout: 60 * time.Second}

// Anthropic talks to the Anthropic Messages API.
type Anthropic struct{ model, key string }

func NewAnthropic(model, key string) *Anthropic { return &Anthropic{model: model, key: key} }
func (a *Anthropic) Name() string                { return "anthropic:" + a.model }

func (a *Anthropic) Complete(ctx context.Context, system, user string) (string, error) {
	body, _ := json.Marshal(map[string]any{
		"model": a.model, "max_tokens": maxTokens, "temperature": 0, "system": system,
		"messages": []map[string]string{{"role": "user", "content": user}},
	})
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, anthropicURL, bytes.NewReader(body))
	if err != nil {
		return "", err
	}
	req.Header.Set("x-api-key", a.key)
	req.Header.Set("anthropic-version", "2023-06-01")
	req.Header.Set("content-type", "application/json")
	var out struct {
		Content []struct {
			Type string `json:"type"`
			Text string `json:"text"`
		} `json:"content"`
	}
	if err := do(req, &out); err != nil {
		return "", err
	}
	var sb strings.Builder
	for _, c := range out.Content {
		if c.Type == "text" {
			sb.WriteString(c.Text)
		}
	}
	return sb.String(), nil
}

// OpenAI talks to any OpenAI-compatible chat-completions endpoint (also local servers).
type OpenAI struct{ kind, model, key, base string }

func NewOpenAI(kind, model, key, base string) *OpenAI { return &OpenAI{kind, model, key, base} }
func (o *OpenAI) Name() string                        { return o.kind + ":" + o.model }

func (o *OpenAI) Complete(ctx context.Context, system, user string) (string, error) {
	body, _ := json.Marshal(map[string]any{
		"model": o.model, "temperature": 0, "max_tokens": maxTokens,
		"messages": []map[string]string{{"role": "system", "content": system}, {"role": "user", "content": user}},
	})
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(o.base, "/")+"/chat/completions", bytes.NewReader(body))
	if err != nil {
		return "", err
	}
	if o.key != "" {
		req.Header.Set("Authorization", "Bearer "+o.key)
	}
	req.Header.Set("content-type", "application/json")
	var out struct {
		Choices []struct {
			Message struct {
				Content string `json:"content"`
			} `json:"message"`
		} `json:"choices"`
	}
	if err := do(req, &out); err != nil {
		return "", err
	}
	if len(out.Choices) == 0 {
		return "", fmt.Errorf("llm returned no choices")
	}
	return out.Choices[0].Message.Content, nil
}

// Providers answer 429 (rate limit) and 5xx (overload) for reasons that pass in seconds; free-tier Gemini
// returns 503 often enough that one try made real-LLM intake fail 3 of 3 (D-024). A retry resends the same
// request, so it cannot change what the model is asked. Other 4xx mean the request itself is wrong: no retry.
const maxRetries = 2

var retryBackoff = func(attempt int) time.Duration { return time.Duration(1<<attempt) * time.Second }

func transient(code int) bool {
	return code == http.StatusTooManyRequests || code >= 500
}

func do(req *http.Request, out any) error {
	for attempt := 0; ; attempt++ {
		code, data, err := send(req)
		if err == nil && code/100 == 2 {
			return json.Unmarshal(data, out)
		}
		if err == nil && (!transient(code) || attempt == maxRetries) {
			return fmt.Errorf("llm returned %d", code) // body withheld: it may echo the prompt
		}
		if err != nil && (req.Context().Err() != nil || attempt == maxRetries) {
			return fmt.Errorf("llm request failed: %w", err)
		}
		select {
		case <-req.Context().Done():
			return fmt.Errorf("llm request failed: %w", req.Context().Err())
		case <-time.After(retryBackoff(attempt)):
		}
	}
}

// send makes one attempt, rewinding the body first so a retry carries the same payload.
func send(req *http.Request) (int, []byte, error) {
	if req.GetBody != nil {
		body, err := req.GetBody()
		if err != nil {
			return 0, nil, err
		}
		req.Body = body
	}
	resp, err := httpClient.Do(req)
	if err != nil {
		return 0, nil, err
	}
	defer resp.Body.Close()
	data, err := io.ReadAll(io.LimitReader(resp.Body, 4<<20))
	return resp.StatusCode, data, err
}
