package approval_test

import (
	"errors"
	"testing"
	"time"

	"surely/gateway/internal/approval"
)

func issuer() *approval.Issuer { return approval.NewIssuer([]byte("test-secret"), time.Minute) }

func TestNoTokenIsRefused(t *testing.T) {
	if _, err := issuer().Verify("", "apply_repair", "RP-1"); !errors.Is(err, approval.ErrMissing) {
		t.Fatalf("err = %v, want ErrMissing", err)
	}
}

func TestAValidTokenIsAcceptedOnceAndNamesTheApprover(t *testing.T) {
	i := issuer()
	tok, _ := i.Issue("apply_repair", "RP-1", "advisor-ansh")

	by, err := i.Verify(tok, "apply_repair", "RP-1")
	if err != nil || by != "advisor-ansh" {
		t.Fatalf("by = %q, err = %v", by, err)
	}
	if _, err := i.Verify(tok, "apply_repair", "RP-1"); !errors.Is(err, approval.ErrSpent) {
		t.Fatalf("second use err = %v, want ErrSpent", err)
	}
}

func TestATokenIsBoundToOneActionOnOneResource(t *testing.T) {
	i := issuer()
	tok, _ := i.Issue("apply_repair", "RP-1", "a")

	if _, err := i.Verify(tok, "book_trip", "RP-1"); !errors.Is(err, approval.ErrWrongScope) {
		t.Fatalf("wrong action err = %v", err)
	}
	if _, err := i.Verify(tok, "apply_repair", "RP-2"); !errors.Is(err, approval.ErrWrongScope) {
		t.Fatalf("wrong resource err = %v", err)
	}
}

func TestTamperedAndForeignTokensAreInvalid(t *testing.T) {
	i := issuer()
	tok, _ := i.Issue("apply_repair", "RP-1", "a")
	other, _ := approval.NewIssuer([]byte("another-secret"), time.Minute).Issue("apply_repair", "RP-1", "a")

	for name, bad := range map[string]string{"tampered": tok + "0", "foreign": other, "garbage": "not.a.token"} {
		if _, err := i.Verify(bad, "apply_repair", "RP-1"); !errors.Is(err, approval.ErrInvalid) {
			t.Fatalf("%s: err = %v, want ErrInvalid", name, err)
		}
	}
}

func TestExpiredTokensAreRefused(t *testing.T) {
	now := time.Now()
	i := issuer().WithClock(func() time.Time { return now })
	tok, _ := i.Issue("hold_trip", "BK-1", "a")
	now = now.Add(2 * time.Minute)

	if _, err := i.Verify(tok, "hold_trip", "BK-1"); !errors.Is(err, approval.ErrExpired) {
		t.Fatalf("err = %v, want ErrExpired", err)
	}
}
