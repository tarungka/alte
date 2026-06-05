// recorder/internal/audio/termux_test.go
package audio

import (
	"context"
	"errors"
	"testing"
	"time"
)

func TestTermuxRecorderInvokesStartAndStop(t *testing.T) {
	var calls [][]string
	r := &TermuxRecorder{
		Runner: func(ctx context.Context, name string, args ...string) ([]byte, error) {
			calls = append(calls, append([]string{name}, args...))
			return nil, nil
		},
		Sleep: func(time.Duration) {},
	}

	path, err := r.Record(context.Background(), Options{OutputPath: "/tmp/rec.m4a", Duration: 5 * time.Second})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if path != "/tmp/rec.m4a" {
		t.Errorf("path = %q", path)
	}
	if len(calls) != 2 {
		t.Fatalf("expected 2 calls, got %d: %v", len(calls), calls)
	}
	start := calls[0]
	if start[0] != "termux-microphone-record" || start[1] != "-f" || start[2] != "/tmp/rec.m4a" || start[3] != "-l" || start[4] != "5" {
		t.Errorf("start call = %v", start)
	}
	stop := calls[1]
	if stop[0] != "termux-microphone-record" || stop[1] != "-q" {
		t.Errorf("stop call = %v", stop)
	}
}

func TestTermuxRecorderStartErrorPropagates(t *testing.T) {
	r := &TermuxRecorder{
		Runner: func(ctx context.Context, name string, args ...string) ([]byte, error) {
			return []byte("boom"), errors.New("exec failed")
		},
		Sleep: func(time.Duration) {},
	}
	if _, err := r.Record(context.Background(), Options{OutputPath: "/tmp/x.m4a", Duration: time.Second}); err == nil {
		t.Fatal("expected error to propagate from start")
	}
}
