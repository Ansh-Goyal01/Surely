package llm

import (
	"context"
	"encoding/json"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// DefaultCityNames maps lowercase city names to inventory codes (the 13 synthetic cities).
var DefaultCityNames = map[string]string{
	"new delhi": "DEL", "delhi": "DEL", "paris": "PAR", "rome": "ROM", "florence": "FLR",
	"barcelona": "BCN", "amsterdam": "AMS", "prague": "PRG", "vienna": "VIE", "istanbul": "IST",
	"dubai": "DXB", "bali": "DPS", "kyoto": "KYO", "singapore": "SIN",
}

var (
	reNights  = regexp.MustCompile(`(\d+)\s*nights?`)
	reDays    = regexp.MustCompile(`(\d+)\s*days?\b`)
	reAdults  = regexp.MustCompile(`(\d+)\s*(?:adults?|people|persons|travell?ers|pax)`)
	reKids    = regexp.MustCompile(`(\d+)\s*(?:children|child|kids?)\b`)
	reMoney   = regexp.MustCompile(`(?:₹|rs\.?|inr|budget(?:\s+of)?|under|within)\s*(\d[\d,\.]*)\s*(lakhs?|lacs?|k|crore)?`)
	reLakh    = regexp.MustCompile(`(\d[\d\.]*)\s*(lakhs?|lacs?)`)
	reFlex    = regexp.MustCompile(`(?:flexible\s+by|±\s*|plus or minus)\s*(\d+)\s*days?`)
	reStars   = regexp.MustCompile(`(\d)[\s-]*star`)
	reNCities = regexp.MustCompile(`(\d+|two|three|four|five|six)\s+cities`)
	reDateDM  = regexp.MustCompile(`(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|october|november|december)`)
	reDateMD  = regexp.MustCompile(`(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})`)
	reFrom    = regexp.MustCompile(`(?:from|flying from|ex)\s+([a-z ]+?)(?:[,.]|\s+(?:to|for|and|we|visit)\b|$)`)
	reSwap    = regexp.MustCompile(`(?:swap|replace)\s+([a-z ]+?)\s+(?:for|with)\s+([a-z ]+?)(?:\s+and\s+|,|\.|$)`)
	reDrop    = regexp.MustCompile(`(?:drop|remove|skip)\s+([a-z ]+?)(?:\s+and\s+|,|\.|$)`)
	reAddTag  = regexp.MustCompile(`add\s+(?:a\s+|an\s+)?([a-z]+)\s+(?:class|lesson|activity|experience|workshop|tour)`)
	reAddCity = regexp.MustCompile(`add\s+([a-z ]+?)(?:\s+and\s+|,|\.|$)`)
)

var months = map[string]int{"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
	"august": 8, "september": 9, "october": 10, "november": 11, "december": 12}
var words = map[string]int{"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
var interestWords = map[string]string{
	"museum": "museums", "food": "food", "foodie": "food", "history": "history", "historic": "history",
	"architecture": "architecture", "nightlife": "nightlife", "beach": "beaches", "temple": "temples",
	"nature": "nature", "shopping": "shopping", "cooking": "cooking",
}
var tagWords = map[string]bool{"cooking": true, "museums": true, "food": true, "history": true, "architecture": true,
	"nightlife": true, "beaches": true, "temples": true, "nature": true, "shopping": true}

// Mock is a deterministic, rule-based stand-in for an LLM, covering the demo scripts offline.
type Mock struct{ names map[string]string }

func NewMock() *Mock             { return &Mock{names: DefaultCityNames} }
func (m *Mock) Name() string     { return "mock" }

// Complete: system starting with "REFINE" refines the Fields JSON before "\n---\n" using the
// instruction after it; anything else parses the request text.
func (m *Mock) Complete(_ context.Context, system, user string) (string, error) {
	var f Fields
	if strings.HasPrefix(system, "REFINE") {
		current, instruction, _ := strings.Cut(user, "\n---\n")
		_ = json.Unmarshal([]byte(current), &f)
		f = m.Refine(f, instruction)
	} else {
		f = m.Parse(user)
	}
	out, err := json.Marshal(f)
	return string(out), err
}

func atoi(s string) int { n, _ := strconv.Atoi(s); return n }

func money(num, unit string) int {
	v, err := strconv.ParseFloat(strings.ReplaceAll(num, ",", ""), 64)
	if err != nil {
		return 0
	}
	switch unit {
	case "lakh", "lakhs", "lac", "lacs":
		v *= 100_000
	case "k":
		v *= 1_000
	case "crore":
		v *= 10_000_000
	}
	return int(v)
}

func (m *Mock) cityCodes(text string) []string {
	type hit struct {
		pos  int
		code string
	}
	var hits []hit
	for name, code := range m.names {
		for from := 0; ; {
			i := strings.Index(text[from:], name)
			if i < 0 {
				break
			}
			at := from + i
			before, after := at == 0 || !isLetter(text[at-1]), at+len(name) >= len(text) || !isLetter(text[at+len(name)])
			if before && after {
				hits = append(hits, hit{at, code})
			}
			from = at + len(name)
		}
	}
	sort.Slice(hits, func(i, j int) bool { return hits[i].pos < hits[j].pos })
	var out []string
	seen := map[string]bool{}
	for _, h := range hits {
		if !seen[h.code] {
			seen[h.code] = true
			out = append(out, h.code)
		}
	}
	return out
}

func isLetter(b byte) bool { return b >= 'a' && b <= 'z' }

func (m *Mock) parseMoney(t string) int {
	if g := reMoney.FindStringSubmatch(t); g != nil {
		return money(g[1], g[2])
	}
	if g := reLakh.FindStringSubmatch(t); g != nil {
		return money(g[1], g[2])
	}
	return 0
}

// Parse reads a request. Unstated things stay zero so that intake can ask or assume openly.
func (m *Mock) Parse(text string) Fields {
	t := strings.ToLower(text)
	var f Fields
	flexless := reFlex.ReplaceAllString(t, " ")
	if g := reNights.FindStringSubmatch(flexless); g != nil {
		f.Nights = atoi(g[1])
	} else if g := reDays.FindStringSubmatch(flexless); g != nil {
		f.Nights = atoi(g[1]) - 1
	}
	if g := reAdults.FindStringSubmatch(t); g != nil {
		f.Adults = atoi(g[1])
	} else if strings.Contains(t, "couple") {
		f.Adults = 2
	} else if strings.Contains(t, "solo") {
		f.Adults = 1
	}
	if g := reKids.FindStringSubmatch(t); g != nil {
		f.Children = atoi(g[1])
	}
	f.Budget = m.parseMoney(t)
	if g := reFlex.FindStringSubmatch(t); g != nil {
		f.FlexDays = atoi(g[1])
	}
	if g := reStars.FindStringSubmatch(t); g != nil {
		f.MinStars = atoi(g[1])
	}
	if g := reNCities.FindStringSubmatch(t); g != nil {
		if n, ok := words[g[1]]; ok {
			f.NCities = n
		} else {
			f.NCities = atoi(g[1])
		}
	}
	if strings.Contains(t, "europe") {
		f.Region = "europe"
	}
	switch {
	case strings.Contains(t, "relaxed") || strings.Contains(t, "slow"):
		f.Pace = "relaxed"
	case strings.Contains(t, "packed") || strings.Contains(t, "busy"):
		f.Pace = "packed"
	}
	if g := reDateDM.FindStringSubmatch(t); g != nil {
		f.DepartDate = isoDate(months[g[2]], atoi(g[1]))
	} else if g := reDateMD.FindStringSubmatch(t); g != nil {
		f.DepartDate = isoDate(months[g[1]], atoi(g[2]))
	}
	for word, tag := range interestWords {
		if strings.Contains(t, word) && !contains(f.Interests, tag) {
			f.Interests = append(f.Interests, tag)
		}
	}
	sort.Strings(f.Interests)
	if g := reAddTag.FindStringSubmatch(t); g != nil && tagWords[g[1]] {
		f.RequiredActivityTags = []string{g[1]}
	}
	if g := reFrom.FindStringSubmatch(t); g != nil {
		if code, ok := m.names[strings.TrimSpace(g[1])]; ok {
			f.Origin = code
		}
	}
	for _, code := range m.cityCodes(t) {
		if code != "DEL" && code != f.Origin {
			f.Cities = append(f.Cities, code)
		}
	}
	return f
}

func isoDate(month, day int) string {
	if month == 0 || day < 1 || day > 31 {
		return ""
	}
	return strconv.Itoa(2027) + "-" + pad(month) + "-" + pad(day)
}

func pad(n int) string {
	if n < 10 {
		return "0" + strconv.Itoa(n)
	}
	return strconv.Itoa(n)
}

func contains(xs []string, x string) bool {
	for _, v := range xs {
		if v == x {
			return true
		}
	}
	return false
}

func remove(xs []string, x string) []string {
	var out []string
	for _, v := range xs {
		if v != x {
			out = append(out, v)
		}
	}
	return out
}

// Refine applies a follow-up instruction ("swap Barcelona for Amsterdam and add a cooking class").
func (m *Mock) Refine(f Fields, text string) Fields {
	t := strings.ToLower(text)
	if g := reSwap.FindStringSubmatch(t); g != nil {
		from, to := m.names[strings.TrimSpace(g[1])], m.names[strings.TrimSpace(g[2])]
		if from != "" && to != "" {
			var out []string
			for _, c := range f.Cities {
				if c == from {
					c = to
				}
				if !contains(out, c) {
					out = append(out, c)
				}
			}
			f.Cities = out
		}
	} else if g := reDrop.FindStringSubmatch(t); g != nil {
		if code := m.names[strings.TrimSpace(g[1])]; code != "" {
			f.Cities = remove(f.Cities, code)
		}
	}
	if g := reAddTag.FindStringSubmatch(t); g != nil && tagWords[g[1]] {
		if !contains(f.RequiredActivityTags, g[1]) {
			f.RequiredActivityTags = append(f.RequiredActivityTags, g[1])
		}
	} else if g := reAddCity.FindStringSubmatch(t); g != nil {
		if code := m.names[strings.TrimSpace(g[1])]; code != "" && !contains(f.Cities, code) {
			f.Cities = append(f.Cities, code)
		}
	}
	if g := reNights.FindStringSubmatch(reFlex.ReplaceAllString(t, " ")); g != nil {
		f.Nights = atoi(g[1])
	}
	if b := m.parseMoney(t); b > 0 {
		f.Budget = b
	}
	return f
}
