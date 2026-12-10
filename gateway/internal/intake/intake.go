// Package intake ("Compile"): conversation -> TripSpec.
//
// The LLM maps language to llm.Fields. Everything after that is code: defaults are applied and
// announced as assumptions, destinations are recommended by the solver, the TripSpec is built
// and validated against its schema, and follow-up questions come from relaxations the solver
// actually probed (so each question states its measured effect).
package intake

import (
	"context"
	"encoding/json"
	"fmt"
	"sort"
	"strings"
	"time"

	"surely/gateway/internal/llm"
	"surely/gateway/internal/money"
	"surely/gateway/internal/solver"
)

const (
	IntakeSystem = `INTAKE: Convert the traveller's travel request into ONE JSON object and nothing else.
Fields (omit anything not stated): origin, cities (city names or IATA-style codes), n_cities, region,
nights, adults, children, budget (INR integer), depart_date (YYYY-MM-DD), flex_days, interests
(museums|food|history|architecture|nightlife|beaches|temples|nature|shopping|cooking), min_stars,
pace (relaxed|moderate|packed), required_activity_tags. Never invent prices, times or availability.`
	RefineSystem = `REFINE: You get the current request as JSON, a line "---", and a change request. Return the
updated request as ONE JSON object with the same fields and nothing else.`

	defaultAdults = 2
	defaultStars  = 3
	defaultDepart = "2027-06-10"
	maxQuestions  = 2
)

var europe = map[string]bool{"PAR": true, "ROM": true, "FLR": true, "BCN": true, "AMS": true, "PRG": true, "VIE": true, "IST": true}
var codeNames = func() map[string]string {
	out := map[string]string{}
	for name, code := range llm.DefaultCityNames {
		if name != "new delhi" {
			out[code] = strings.ToUpper(name[:1]) + name[1:]
		}
	}
	return out
}()

type Question struct {
	ID         string `json:"id"`
	Text       string `json:"text"`
	Relaxation string `json:"relaxation,omitempty"`
	Saving     int    `json:"saving,omitempty"`
}

type Draft struct {
	Fields      llm.Fields      `json:"fields"`
	Spec        json.RawMessage `json:"spec,omitempty"`
	Understood  []string        `json:"understood"`
	Assumptions []string        `json:"assumptions"`
	Missing     []string        `json:"missing,omitempty"`
	Errors      []string        `json:"errors,omitempty"`
	Ready       bool            `json:"ready"`
	Source      string          `json:"source"`
}

type Service struct {
	LLM    llm.Client
	Solver *solver.Client
}

// Compile reads a first request.
func (s *Service) Compile(ctx context.Context, text string) (Draft, error) {
	f, err := s.extract(ctx, IntakeSystem, text)
	if err != nil {
		return Draft{Source: s.LLM.Name(), Errors: []string{err.Error()}, Missing: []string{"I could not read that request. Could you rephrase it?"}}, nil
	}
	return s.build(ctx, f), nil
}

// Refine applies a follow-up change to an existing draft ("swap Barcelona for Amsterdam...").
func (s *Service) Refine(ctx context.Context, d Draft, instruction string) (Draft, error) {
	cur, _ := json.Marshal(d.Fields)
	f, err := s.extract(ctx, RefineSystem, string(cur)+"\n---\n"+instruction)
	if err != nil {
		d.Errors = append(d.Errors, err.Error())
		return d, nil
	}
	return s.build(ctx, f), nil
}

// extract asks the LLM, validates the reply as llm.Fields, and retries once with the error.
func (s *Service) extract(ctx context.Context, system, user string) (llm.Fields, error) {
	var lastErr error
	prompt := user
	for attempt := 0; attempt < 2; attempt++ {
		out, err := s.LLM.Complete(ctx, system, prompt)
		if err != nil {
			return llm.Fields{}, err
		}
		var f llm.Fields
		start, end := strings.Index(out, "{"), strings.LastIndex(out, "}")
		if start < 0 || end <= start {
			lastErr = fmt.Errorf("reply is not a JSON object")
		} else {
			dec := json.NewDecoder(strings.NewReader(out[start : end+1]))
			dec.DisallowUnknownFields()
			if lastErr = dec.Decode(&f); lastErr == nil {
				return f, nil
			}
		}
		prompt = user + "\n\nYour previous reply was invalid (" + lastErr.Error() + "). Reply with the JSON object only."
	}
	return llm.Fields{}, fmt.Errorf("the language model did not return a valid reading: %w", lastErr)
}

func normalise(f llm.Fields) (llm.Fields, []string) {
	var problems []string
	code := func(s string) string {
		s = strings.TrimSpace(s)
		if c, ok := llm.DefaultCityNames[strings.ToLower(s)]; ok {
			return c
		}
		if _, ok := codeNames[strings.ToUpper(s)]; ok || strings.ToUpper(s) == "DEL" {
			return strings.ToUpper(s)
		}
		problems = append(problems, fmt.Sprintf("I do not know the city %q", s))
		return ""
	}
	if f.Origin != "" {
		f.Origin = code(f.Origin)
	}
	var cities []string
	for _, c := range f.Cities {
		if k := code(c); k != "" && k != f.Origin {
			cities = append(cities, k)
		}
	}
	f.Cities = cities
	return f, problems
}

func (s *Service) build(ctx context.Context, f llm.Fields) Draft {
	d := Draft{Source: s.LLM.Name(), Understood: []string{}, Assumptions: []string{}}
	f, problems := normalise(f)
	d.Errors = append(d.Errors, problems...)
	if f.Origin == "" {
		f.Origin = "DEL"
		d.Assumptions = append(d.Assumptions, "Flying from Delhi (the origin in the synthetic inventory).")
	}
	if f.Adults == 0 {
		f.Adults = defaultAdults
		d.Assumptions = append(d.Assumptions, fmt.Sprintf("Travelling as %d adults (not stated).", defaultAdults))
	}
	if f.MinStars == 0 {
		f.MinStars = defaultStars
		d.Assumptions = append(d.Assumptions, fmt.Sprintf("Hotels of at least %d stars (not stated).", defaultStars))
	}
	if f.Pace == "" {
		f.Pace = "moderate"
	}
	depart := f.DepartDate
	if depart == "" {
		depart = defaultDepart
		d.Assumptions = append(d.Assumptions, "Leaving around 10 June 2027 (the synthetic inventory covers June 2027).")
	}
	f.DepartDate = depart
	if f.Nights == 0 {
		d.Missing = append(d.Missing, "How many nights in total?")
	}
	if f.Budget == 0 {
		d.Missing = append(d.Missing, "What is your total budget in rupees?")
	}
	if len(f.Cities) == 0 && f.NCities == 0 {
		d.Missing = append(d.Missing, "Which cities, or how many cities would you like?")
	}
	d.Fields = f
	if len(d.Missing) > 0 || len(d.Errors) > 0 {
		d.Understood = understood(f)
		return d
	}
	if want := f.NCities; want > len(f.Cities) {
		picked, why := s.recommend(ctx, f, want-len(f.Cities))
		f.Cities = append(f.Cities, picked...)
		if len(picked) > 0 {
			d.Assumptions = append(d.Assumptions, "I picked "+names(picked)+" for you: "+why)
		}
	}
	d.Fields = f
	spec := buildSpec(f)
	raw, err := s.Solver.Call(ctx, "POST", "/spec/validate", spec)
	var verdict struct {
		Valid  bool `json:"valid"`
		Errors []struct {
			Loc []string `json:"loc"`
			Msg string   `json:"msg"`
		} `json:"errors"`
	}
	if err != nil || json.Unmarshal(raw, &verdict) != nil {
		d.Errors = append(d.Errors, "I could not validate the request against the solver.")
		d.Understood = understood(f)
		return d
	}
	if !verdict.Valid {
		for _, e := range verdict.Errors {
			d.Errors = append(d.Errors, strings.Join(e.Loc, ".")+": "+e.Msg)
		}
		d.Understood = understood(f)
		return d
	}
	d.Spec, _ = json.Marshal(spec)
	d.Understood = understood(f)
	d.Ready = true
	return d
}

func names(codes []string) string {
	var n []string
	for _, c := range codes {
		n = append(n, codeNames[c])
	}
	return strings.Join(n, ", ")
}

func understood(f llm.Fields) []string {
	out := []string{fmt.Sprintf("%d adult(s)%s, from %s", f.Adults, kids(f.Children), codeNames[f.Origin])}
	if len(f.Cities) > 0 {
		out = append(out, "Cities: "+names(f.Cities))
	}
	if f.Nights > 0 {
		out = append(out, fmt.Sprintf("%d nights in total, leaving around %s (±%d days)", f.Nights, f.DepartDate, f.FlexDays))
	}
	if f.Budget > 0 {
		out = append(out, "Budget "+money.INR(f.Budget))
	}
	if len(f.Interests) > 0 {
		out = append(out, "Interests: "+strings.Join(f.Interests, ", "))
	}
	if len(f.RequiredActivityTags) > 0 {
		out = append(out, "Must include: "+strings.Join(f.RequiredActivityTags, ", ")+" activity")
	}
	return out
}

func kids(n int) string {
	if n == 0 {
		return ""
	}
	return fmt.Sprintf(" and %d child(ren)", n)
}

func buildSpec(f llm.Fields) map[string]any {
	depart, _ := time.Parse("2006-01-02", f.DepartDate)
	per := f.Nights
	if len(f.Cities) > 0 {
		per = f.Nights / len(f.Cities)
	}
	minN, maxN := 1, 5
	if per >= 3 {
		minN = 2
	}
	if f.Nights < maxN {
		maxN = f.Nights
	}
	// a city may hold more than five nights when the trip needs it (Paris alone for 7 nights)
	if n := len(f.Cities); n > 0 && (f.Nights+n-1)/n > maxN {
		maxN = (f.Nights + n - 1) / n
	}
	var rules []map[string]any
	for _, c := range f.Cities {
		rules = append(rules, map[string]any{"code": c, "must": true, "min_nights": minN, "max_nights": maxN})
	}
	return map[string]any{
		"adults": f.Adults, "children": f.Children, "origin": f.Origin,
		"depart_earliest": depart.AddDate(0, 0, -f.FlexDays).Format("2006-01-02"),
		"return_latest":   depart.AddDate(0, 0, f.Nights+f.FlexDays).Format("2006-01-02"),
		"total_nights_min": f.Nights, "total_nights_max": f.Nights, "cities": rules,
		"budget": f.Budget, "currency": "INR", "min_stars": f.MinStars, "pace": f.Pace,
		"interests": nonNil(f.Interests), "required_activity_tags": nonNil(f.RequiredActivityTags),
	}
}

func nonNil(xs []string) []string {
	if xs == nil {
		return []string{}
	}
	return xs
}

// recommend picks `n` more destinations with the solver's explainable ranking.
func (s *Service) recommend(ctx context.Context, f llm.Fields, n int) ([]string, string) {
	month := 6
	if t, err := time.Parse("2006-01-02", f.DepartDate); err == nil {
		month = int(t.Month())
	}
	raw, err := s.Solver.Call(ctx, "POST", "/recommend", map[string]any{
		"origin": f.Origin, "interests": f.Interests, "month": month, "travellers": f.Adults + f.Children,
		"budget": f.Budget, "nights": max(2, f.Nights/max(1, f.NCities)), "limit": 14})
	if err != nil {
		return nil, ""
	}
	var ranked []struct {
		City    string   `json:"city"`
		Reasons []string `json:"reasons"`
	}
	if json.Unmarshal(raw, &ranked) != nil {
		return nil, ""
	}
	have := map[string]bool{}
	for _, c := range f.Cities {
		have[c] = true
	}
	var picked []string
	why := ""
	for _, r := range ranked {
		if len(picked) == n {
			break
		}
		if have[r.City] || (f.Region == "europe" && !europe[r.City]) {
			continue
		}
		picked = append(picked, r.City)
		if why == "" && len(r.Reasons) > 0 {
			why = "top match, " + r.Reasons[0] + "."
		}
	}
	return picked, why
}

// Questions returns follow-up questions whose effect the solver has measured.
func (s *Service) Questions(ctx context.Context, d Draft) ([]Question, error) {
	if len(d.Spec) == 0 {
		return nil, nil
	}
	raw, err := s.Solver.Call(ctx, "POST", "/probe", map[string]json.RawMessage{"spec": d.Spec})
	if err != nil {
		return nil, err
	}
	var rel []struct {
		Label    string `json:"label"`
		Feasible bool   `json:"feasible"`
		MinCost  *int   `json:"min_cost"`
		Saving   *int   `json:"saving"`
	}
	if err := json.Unmarshal(raw, &rel); err != nil {
		return nil, err
	}
	var qs []Question
	sort.SliceStable(rel, func(i, j int) bool { return val(rel[i].Saving) > val(rel[j].Saving) })
	for _, r := range rel {
		if !r.Feasible || r.MinCost == nil || len(qs) == maxQuestions {
			continue
		}
		switch {
		case val(r.Saving) > 0:
			qs = append(qs, Question{ID: "relax-" + r.Label, Relaxation: r.Label, Saving: *r.Saving,
				Text: fmt.Sprintf("Would you be open to this: %s? It could save about %s (indicative: measured with a time-limited solve).", r.Label, money.INR(*r.Saving))})
		case r.Saving == nil:
			qs = append(qs, Question{ID: "relax-" + r.Label, Relaxation: r.Label,
				Text: fmt.Sprintf("No trip fits as asked. The closest fix is: %s (cheapest plan then %s).", r.Label, money.INR(*r.MinCost))})
		}
	}
	return qs, nil
}

func val(p *int) int {
	if p == nil {
		return 0
	}
	return *p
}
