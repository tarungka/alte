// recorder/internal/audio/audio.go
package audio

import (
	"context"
	"time"
)

// Options configures a single recording.
type Options struct {
	OutputPath string
	Duration   time.Duration
}

// Recorder captures audio to a file and returns the file path.
type Recorder interface {
	Record(ctx context.Context, opts Options) (string, error)
}
