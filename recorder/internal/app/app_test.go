// recorder/internal/app/app_test.go
package app

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"

	"github.com/tarungka/alte/recorder/internal/audio"
)

type fakeRecorder struct {
	path string
	err  error
	got  audio.Options
}

func (f *fakeRecorder) Record(ctx context.Context, opts audio.Options) (string, error) {
	f.got = opts
	return f.path, f.err
}

type fakeUploader struct {
	id      string
	err     error
	gotPath string
	gotName string
}

func (f *fakeUploader) Upload(ctx context.Context, localPath, name string) (string, error) {
	f.gotPath = localPath
	f.gotName = name
	return f.id, f.err
}

func fixedTime() time.Time {
	return time.Date(2026, 6, 5, 13, 30, 15, 0, time.UTC)
}

func TestRunRecordsThenUploads(t *testing.T) {
	rec := &fakeRecorder{path: "/tmp/rec.m4a"}
	up := &fakeUploader{id: "drive-id-1"}

	id, err := Run(context.Background(), rec, up, "Morning note", 5*time.Second, fixedTime())
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if id != "drive-id-1" {
		t.Errorf("id = %q", id)
	}
	if up.gotPath != "/tmp/rec.m4a" {
		t.Errorf("uploaded path = %q", up.gotPath)
	}
	if !strings.HasPrefix(up.gotName, "alte-20260605-133015") {
		t.Errorf("name = %q (want timestamped prefix)", up.gotName)
	}
	if !strings.Contains(up.gotName, "Morning-note") {
		t.Errorf("name = %q (want sanitized title)", up.gotName)
	}
	if rec.got.Duration != 5*time.Second {
		t.Errorf("recorder duration = %v", rec.got.Duration)
	}
}

func TestRunRecorderErrorStops(t *testing.T) {
	rec := &fakeRecorder{err: errors.New("mic busy")}
	up := &fakeUploader{id: "x"}
	if _, err := Run(context.Background(), rec, up, "", time.Second, fixedTime()); err == nil {
		t.Fatal("expected recorder error")
	}
	if up.gotName != "" {
		t.Error("uploader should not run after recorder failure")
	}
}

func TestRunUploaderErrorPropagates(t *testing.T) {
	rec := &fakeRecorder{path: "/tmp/rec.m4a"}
	up := &fakeUploader{err: errors.New("network")}
	if _, err := Run(context.Background(), rec, up, "", time.Second, fixedTime()); err == nil {
		t.Fatal("expected uploader error")
	}
}
