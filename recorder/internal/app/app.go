// recorder/internal/app/app.go
package app

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"time"

	"github.com/tarungka/alte/recorder/internal/audio"
	"github.com/tarungka/alte/recorder/internal/drive"
)

// Run records audio then uploads it to Drive, returning the Drive file ID.
// now is injected so the generated name is deterministic and testable.
func Run(ctx context.Context, rec audio.Recorder, up drive.Uploader, title string, dur time.Duration, now time.Time) (string, error) {
	out := filepath.Join(os.TempDir(), fmt.Sprintf("alte-rec-%d.m4a", now.UnixNano()))
	path, err := rec.Record(ctx, audio.Options{OutputPath: out, Duration: dur})
	if err != nil {
		return "", fmt.Errorf("record: %w", err)
	}
	id, err := up.Upload(ctx, path, uploadName(title, now))
	if err != nil {
		return "", fmt.Errorf("upload: %w", err)
	}
	return id, nil
}

func uploadName(title string, now time.Time) string {
	stamp := now.UTC().Format("20060102-150405")
	if title == "" {
		return fmt.Sprintf("alte-%s.m4a", stamp)
	}
	return fmt.Sprintf("alte-%s-%s.m4a", stamp, sanitize(title))
}

func sanitize(s string) string {
	out := make([]rune, 0, len(s))
	for _, r := range s {
		switch {
		case r >= 'a' && r <= 'z', r >= 'A' && r <= 'Z', r >= '0' && r <= '9', r == '-', r == '_':
			out = append(out, r)
		case r == ' ':
			out = append(out, '-')
		}
	}
	if len(out) == 0 {
		return "note"
	}
	return string(out)
}
