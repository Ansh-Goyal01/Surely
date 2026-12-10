package saga_test

import (
	"context"
	"errors"
	"sync"
	"sync/atomic"
	"testing"

	"surely/gateway/internal/saga"
)

func step(name string, log *[]string, failDo bool) saga.Step {
	return saga.Step{
		Name: name,
		Do: func(context.Context) error {
			*log = append(*log, "do:"+name)
			if failDo {
				return errors.New("boom")
			}
			return nil
		},
		Undo: func(context.Context) error { *log = append(*log, "undo:"+name); return nil },
	}
}

func TestCompletedSagaRunsEveryStepInOrder(t *testing.T) {
	var log []string
	res := saga.NewRunner(nil).Run(context.Background(), "k", []saga.Step{step("a", &log, false), step("b", &log, false)})

	if res.Status != saga.StatusCompleted || len(res.Completed) != 2 {
		t.Fatalf("result = %+v", res)
	}
	if got := log; len(got) != 2 || got[0] != "do:a" || got[1] != "do:b" {
		t.Fatalf("log = %v", got)
	}
}

func TestFailureCompensatesCompletedStepsInReverse(t *testing.T) {
	var log []string
	res := saga.NewRunner(nil).Run(context.Background(), "k",
		[]saga.Step{step("a", &log, false), step("b", &log, false), step("c", &log, true)})

	if res.Status != saga.StatusRolledBack {
		t.Fatalf("status = %s, want rolled_back", res.Status)
	}
	want := []string{"do:a", "do:b", "do:c", "undo:b", "undo:a"}
	for i, w := range want {
		if i >= len(log) || log[i] != w {
			t.Fatalf("log = %v, want %v", log, want)
		}
	}
}

func TestCompletedKeyIsNeverExecutedTwice(t *testing.T) {
	var runs atomic.Int32
	steps := []saga.Step{{Name: "once", Do: func(context.Context) error { runs.Add(1); return nil }}}
	r := saga.NewRunner(nil)

	r.Run(context.Background(), "same", steps)
	again := r.Run(context.Background(), "same", steps)

	if runs.Load() != 1 || again.Status != saga.StatusCompleted {
		t.Fatalf("runs = %d, result = %+v", runs.Load(), again)
	}
}

func TestConcurrentSubmissionsOfOneKeyExecuteOnce(t *testing.T) {
	var runs atomic.Int32
	steps := []saga.Step{{Name: "once", Do: func(context.Context) error { runs.Add(1); return nil }}}
	r := saga.NewRunner(nil)
	var wg sync.WaitGroup
	for i := 0; i < 20; i++ {
		wg.Add(1)
		go func() { defer wg.Done(); r.Run(context.Background(), "race", steps) }()
	}
	wg.Wait()

	if runs.Load() != 1 {
		t.Fatalf("step ran %d times, want 1", runs.Load())
	}
}

func TestRolledBackKeyCanBeRetried(t *testing.T) {
	var fail atomic.Bool
	fail.Store(true)
	steps := []saga.Step{{Name: "flaky", Do: func(context.Context) error {
		if fail.Load() {
			return errors.New("down")
		}
		return nil
	}}}
	r := saga.NewRunner(nil)

	first := r.Run(context.Background(), "retry", steps)
	fail.Store(false)
	second := r.Run(context.Background(), "retry", steps)

	if first.Status != saga.StatusRolledBack || second.Status != saga.StatusCompleted {
		t.Fatalf("first = %s, second = %s", first.Status, second.Status)
	}
}

func TestFailedCompensationIsReportedNotHidden(t *testing.T) {
	steps := []saga.Step{
		{Name: "a", Do: func(context.Context) error { return nil }, Undo: func(context.Context) error { return errors.New("stuck") }},
		{Name: "b", Do: func(context.Context) error { return errors.New("boom") }},
	}

	res := saga.NewRunner(nil).Run(context.Background(), "k", steps)

	if res.Status != saga.StatusRollbackFailed {
		t.Fatalf("status = %s, want rollback_failed", res.Status)
	}
}
