package llm_test

import (
	"context"
	"encoding/json"
	"reflect"
	"testing"

	"surely/gateway/internal/llm"
)

func TestJourneyOneRequestIsUnderstood(t *testing.T) {
	f := llm.NewMock().Parse("4 cities in Europe, 10 nights, 2 adults, ₹4 lakh, love museums, flexible by 2 days")

	if f.NCities != 4 || f.Region != "europe" || f.Nights != 10 || f.Adults != 2 || f.Budget != 400_000 || f.FlexDays != 2 {
		t.Fatalf("fields = %+v", f)
	}
	if !reflect.DeepEqual(f.Interests, []string{"museums"}) {
		t.Fatalf("interests = %v", f.Interests)
	}
}

func TestFlexibilityIsNotMistakenForNights(t *testing.T) {
	f := llm.NewMock().Parse("a week in Rome, flexible by 3 days")
	if f.Nights != 0 || f.FlexDays != 3 {
		t.Fatalf("nights = %d, flex = %d", f.Nights, f.FlexDays)
	}
}

func TestNamedCitiesBudgetsAndDates(t *testing.T) {
	f := llm.NewMock().Parse("We are 2 adults and 1 kid flying from Delhi to see Paris, Rome and Florence for 8 nights from 12 June, budget INR 3,50,000, 4-star hotels")

	if !reflect.DeepEqual(f.Cities, []string{"PAR", "ROM", "FLR"}) || f.Origin != "DEL" {
		t.Fatalf("cities = %v origin = %q", f.Cities, f.Origin)
	}
	if f.Children != 1 || f.Nights != 8 || f.DepartDate != "2027-06-12" || f.MinStars != 4 || f.Budget != 350_000 {
		t.Fatalf("fields = %+v", f)
	}
}

func TestJourneyTwoRefinementSwapsACityAndAddsAClass(t *testing.T) {
	base := llm.Fields{Cities: []string{"PAR", "ROM", "BCN"}, Nights: 9}

	got := llm.NewMock().Refine(base, "swap Barcelona for Amsterdam and add a cooking class")

	if !reflect.DeepEqual(got.Cities, []string{"PAR", "ROM", "AMS"}) || !reflect.DeepEqual(got.RequiredActivityTags, []string{"cooking"}) {
		t.Fatalf("fields = %+v", got)
	}
}

func TestCompleteSpeaksJSONForBothTasks(t *testing.T) {
	m := llm.NewMock()
	out, err := m.Complete(context.Background(), "INTAKE", "3 nights in Rome for 2 adults")
	var f llm.Fields
	if err != nil || json.Unmarshal([]byte(out), &f) != nil || f.Nights != 3 {
		t.Fatalf("out = %s err = %v", out, err)
	}
	cur, _ := json.Marshal(llm.Fields{Cities: []string{"ROM", "BCN"}})
	out, _ = m.Complete(context.Background(), "REFINE", string(cur)+"\n---\ndrop Barcelona")
	_ = json.Unmarshal([]byte(out), &f)
	if !reflect.DeepEqual(f.Cities, []string{"ROM"}) {
		t.Fatalf("refined = %v", f.Cities)
	}
}

func TestFromEnvDefaultsToTheOfflineMockAndRejectsIncompleteConfig(t *testing.T) {
	env := func(m map[string]string) func(string) string { return func(k string) string { return m[k] } }

	c, err := llm.FromEnv(env(nil))
	if err != nil || c.Name() != "mock" {
		t.Fatalf("default = %v %v", c, err)
	}
	if _, err := llm.FromEnv(env(map[string]string{"LLM_PROVIDER": "anthropic"})); err == nil {
		t.Fatal("anthropic without model/key must fail loudly, not silently fall back")
	}
	if _, err := llm.FromEnv(env(map[string]string{"LLM_PROVIDER": "nope"})); err == nil {
		t.Fatal("unknown provider must fail")
	}
}
