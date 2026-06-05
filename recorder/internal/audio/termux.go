// recorder/internal/audio/termux.go
package audio

import (
	"context"
	"fmt"
	"os/exec"
	"strconv"
	"time"
)

// Runner executes an external command and returns its combined output.
type Runner func(ctx context.Context, name string, args ...string) ([]byte, error)

func execRunner(ctx context.Context, name string, args ...string) ([]byte, error) {
	return exec.CommandContext(ctx, name, args...).CombinedOutput()
}

// TermuxRecorder records audio on Android via the termux-microphone-record CLI.
type TermuxRecorder struct {
	Runner Runner              // defaults to exec when nil
	Sleep  func(time.Duration) // defaults to time.Sleep when nil
}

// NewTermuxRecorder returns a recorder wired to the real exec + sleep.
func NewTermuxRecorder() *TermuxRecorder {
	return &TermuxRecorder{Runner: execRunner, Sleep: time.Sleep}
}

// Record starts a time-limited recording, waits for it, then stops it.
func (r *TermuxRecorder) Record(ctx context.Context, opts Options) (string, error) {
	run := r.Runner
	if run == nil {
		run = execRunner
	}
	sleep := r.Sleep
	if sleep == nil {
		sleep = time.Sleep
	}

	secs := int(opts.Duration.Seconds())
	if secs < 1 {
		secs = 1
	}
	if out, err := run(ctx, "termux-microphone-record", "-f", opts.OutputPath, "-l", strconv.Itoa(secs)); err != nil {
		return "", fmt.Errorf("start recording: %w: %s", err, out)
	}
	sleep(opts.Duration)
	if out, err := run(ctx, "termux-microphone-record", "-q"); err != nil {
		return "", fmt.Errorf("stop recording: %w: %s", err, out)
	}
	return opts.OutputPath, nil
}
