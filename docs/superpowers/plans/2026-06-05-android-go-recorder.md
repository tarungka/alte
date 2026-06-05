# Android Go Recorder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Pixel 9 capture tool: a single static Go binary that records audio via `termux-microphone-record` and uploads it to the Google Drive inbox folder, so the server-side Drive watcher (later plan) can ingest it.

**Architecture:** A small Go module under `recorder/` with focused internal packages behind interfaces: `config` (flags/env), `audio` (Recorder interface + Termux backend with an injectable command runner), `drive` (Uploader interface + a thin Google service-account backend), and `app` (orchestration: record → upload). `main.go` wires them. All logic is unit-tested on Linux with the Termux command and Drive client mocked; the binary cross-compiles to `android/arm64`. This is the Android slice of Plan 3 (Audio) from [the spec](../../spec.md); the server `/ingest/audio`, Drive watcher, and Gemini transcription are separate work.

**Tech Stack:** Go 1.23, `google.golang.org/api/drive/v3`, `golang.org/x/oauth2/google`, `google.golang.org/api/option`. Standard `testing` package. Cross-compiles CGO-free to `android/arm64`.

**Auth decision (flag for review):** Headless **service-account** auth. The recorder loads a service-account JSON key (`--credentials` / `ALTE_DRIVE_CREDENTIALS`) and uploads into a folder (`--folder` / `ALTE_DRIVE_FOLDER_ID`) that has been shared with the service account's email as Editor. No interactive OAuth — required for a Termux/headless environment. Generating the key and sharing the folder is an out-of-band setup step documented in the recorder README; a live device/Drive run is deferred.

**Conventions used throughout this plan:**
- All commands run from the `recorder/` directory unless stated otherwise.
- Module path is `github.com/tarungka/alte/recorder` (matches the GitHub repo).
- Test fakes live in `_test.go` files so they never enter the binary.

---

## File Structure

```
recorder/
  go.mod
  go.sum
  .gitignore                         # built binaries
  README.md                          # Termux + service-account setup runbook
  main.go                            # flags -> config -> wire -> app.Run
  internal/
    config/
      config.go                      # Config + Load(args)
      config_test.go
    audio/
      audio.go                       # Recorder interface + Options
      termux.go                      # TermuxRecorder + injectable Runner
      termux_test.go
    drive/
      drive.go                       # Uploader interface
      google.go                      # GoogleDriveUploader (service account, thin)
      google_test.go                 # credential-parse error path (no network)
    app/
      app.go                         # Run() orchestration + upload naming
      app_test.go                    # fakes for Recorder + Uploader
```

---

## Task 1: Go module, dependencies, and ignore file

**Files:**
- Create: `recorder/go.mod`, `recorder/go.sum`, `recorder/.gitignore`

- [ ] **Step 1: Initialize the module**

Run (from repo root):
```bash
mkdir -p recorder && cd recorder
go mod init github.com/tarungka/alte/recorder
```
Expected: creates `recorder/go.mod` with `module github.com/tarungka/alte/recorder` and `go 1.23`.

- [ ] **Step 2: Add the Drive + OAuth dependencies**

Run (from `recorder/`):
```bash
go get google.golang.org/api/drive/v3@latest
go get golang.org/x/oauth2/google@latest
go get google.golang.org/api/option@latest
```
Expected: populates `go.mod` require entries and `go.sum`. (Do NOT run `go mod tidy` yet — there is no code using these imports, so tidy would prune them. A later task tidies once code exists.)

- [ ] **Step 3: Create `recorder/.gitignore`**

```gitignore
/alte-recorder
/alte-recorder-*
*.test
```

- [ ] **Step 4: Verify the module resolves**

Run (from `recorder/`):
```bash
go build ./... 2>&1 | grep -v "no Go files" || true
go env GOMOD
```
Expected: `go env GOMOD` prints the path to `recorder/go.mod` (module is initialized). The build prints nothing actionable (no packages yet).

- [ ] **Step 5: Commit**

```bash
cd /mnt/md0/github/alte
git add recorder/go.mod recorder/go.sum recorder/.gitignore
git commit -m "chore(recorder): init go module + drive deps"
```

---

## Task 2: `config` package

**Files:**
- Create: `recorder/internal/config/config.go`, `recorder/internal/config/config_test.go`

- [ ] **Step 1: Write the failing test**

```go
// recorder/internal/config/config_test.go
package config

import "testing"

func TestLoadValid(t *testing.T) {
	cfg, err := Load([]string{
		"--credentials", "/tmp/sa.json",
		"--folder", "folder123",
		"--title", "Morning note",
		"--duration", "30",
	})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if cfg.CredentialsFile != "/tmp/sa.json" {
		t.Errorf("credentials = %q", cfg.CredentialsFile)
	}
	if cfg.FolderID != "folder123" {
		t.Errorf("folder = %q", cfg.FolderID)
	}
	if cfg.Title != "Morning note" {
		t.Errorf("title = %q", cfg.Title)
	}
	if cfg.Duration.Seconds() != 30 {
		t.Errorf("duration = %v", cfg.Duration)
	}
}

func TestLoadMissingCredentials(t *testing.T) {
	if _, err := Load([]string{"--folder", "f"}); err == nil {
		t.Fatal("expected error for missing credentials")
	}
}

func TestLoadMissingFolder(t *testing.T) {
	if _, err := Load([]string{"--credentials", "/tmp/sa.json"}); err == nil {
		t.Fatal("expected error for missing folder")
	}
}

func TestLoadNonPositiveDuration(t *testing.T) {
	if _, err := Load([]string{"--credentials", "c", "--folder", "f", "--duration", "0"}); err == nil {
		t.Fatal("expected error for non-positive duration")
	}
}
```

- [ ] **Step 2: Run test to verify it fails**

Run (from `recorder/`): `go test ./internal/config/`
Expected: FAIL — `undefined: Load` / build error.

- [ ] **Step 3: Write minimal implementation**

```go
// recorder/internal/config/config.go
package config

import (
	"errors"
	"flag"
	"os"
	"time"
)

// Config holds the recorder's runtime settings.
type Config struct {
	CredentialsFile string
	FolderID        string
	Title           string
	Duration        time.Duration
}

// Load parses CLI args (falling back to env vars) into a validated Config.
func Load(args []string) (Config, error) {
	fs := flag.NewFlagSet("alte-recorder", flag.ContinueOnError)
	title := fs.String("title", "", "optional source title")
	creds := fs.String("credentials", os.Getenv("ALTE_DRIVE_CREDENTIALS"), "path to Google service-account JSON key")
	folder := fs.String("folder", os.Getenv("ALTE_DRIVE_FOLDER_ID"), "Drive inbox folder ID")
	durSec := fs.Int("duration", 60, "recording duration in seconds")
	if err := fs.Parse(args); err != nil {
		return Config{}, err
	}

	cfg := Config{
		CredentialsFile: *creds,
		FolderID:        *folder,
		Title:           *title,
		Duration:        time.Duration(*durSec) * time.Second,
	}
	if cfg.CredentialsFile == "" {
		return Config{}, errors.New("missing credentials: set --credentials or ALTE_DRIVE_CREDENTIALS")
	}
	if cfg.FolderID == "" {
		return Config{}, errors.New("missing folder: set --folder or ALTE_DRIVE_FOLDER_ID")
	}
	if cfg.Duration <= 0 {
		return Config{}, errors.New("duration must be positive")
	}
	return cfg, nil
}
```

- [ ] **Step 4: Run test to verify it passes**

Run (from `recorder/`): `go test ./internal/config/`
Expected: PASS (`ok ... github.com/tarungka/alte/recorder/internal/config`).

- [ ] **Step 5: Commit**

```bash
cd /mnt/md0/github/alte
git add recorder/internal/config
git commit -m "feat(recorder): config flags + validation"
```

---

## Task 3: `audio` package (Recorder + Termux backend)

**Files:**
- Create: `recorder/internal/audio/audio.go`, `recorder/internal/audio/termux.go`, `recorder/internal/audio/termux_test.go`

- [ ] **Step 1: Write the interface file**

```go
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
```

- [ ] **Step 2: Write the failing test**

```go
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
```

- [ ] **Step 3: Run test to verify it fails**

Run (from `recorder/`): `go test ./internal/audio/`
Expected: FAIL — `undefined: TermuxRecorder`.

- [ ] **Step 4: Write minimal implementation**

```go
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
	Runner Runner             // defaults to exec when nil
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
```

- [ ] **Step 5: Run test to verify it passes**

Run (from `recorder/`): `go test ./internal/audio/`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
cd /mnt/md0/github/alte
git add recorder/internal/audio
git commit -m "feat(recorder): audio Recorder interface + Termux backend"
```

---

## Task 4: `drive` package (Uploader + Google backend)

**Files:**
- Create: `recorder/internal/drive/drive.go`, `recorder/internal/drive/google.go`, `recorder/internal/drive/google_test.go`

- [ ] **Step 1: Write the interface file**

```go
// recorder/internal/drive/drive.go
package drive

import "context"

// Uploader uploads a local file and returns the remote file ID.
type Uploader interface {
	Upload(ctx context.Context, localPath, name string) (string, error)
}
```

- [ ] **Step 2: Write the failing test (credential-parse error path, no network)**

```go
// recorder/internal/drive/google_test.go
package drive

import (
	"context"
	"testing"
)

func TestNewGoogleDriveUploaderRejectsBadCredentials(t *testing.T) {
	_, err := NewGoogleDriveUploader(context.Background(), []byte("not-json"), "folder123")
	if err == nil {
		t.Fatal("expected error for invalid service-account JSON")
	}
}
```

- [ ] **Step 3: Run test to verify it fails**

Run (from `recorder/`): `go test ./internal/drive/`
Expected: FAIL — `undefined: NewGoogleDriveUploader`.

- [ ] **Step 4: Write minimal implementation**

```go
// recorder/internal/drive/google.go
package drive

import (
	"context"
	"fmt"
	"os"

	"golang.org/x/oauth2/google"
	driveapi "google.golang.org/api/drive/v3"
	"google.golang.org/api/option"
)

// GoogleDriveUploader uploads files into a Drive folder using a service account.
type GoogleDriveUploader struct {
	service  *driveapi.Service
	folderID string
}

// NewGoogleDriveUploader builds an uploader from a service-account JSON key and
// a destination folder ID. The folder must be shared with the service account.
func NewGoogleDriveUploader(ctx context.Context, credentialsJSON []byte, folderID string) (*GoogleDriveUploader, error) {
	cfg, err := google.JWTConfigFromJSON(credentialsJSON, driveapi.DriveFileScope)
	if err != nil {
		return nil, fmt.Errorf("parse service-account credentials: %w", err)
	}
	svc, err := driveapi.NewService(ctx, option.WithHTTPClient(cfg.Client(ctx)))
	if err != nil {
		return nil, fmt.Errorf("create drive service: %w", err)
	}
	return &GoogleDriveUploader{service: svc, folderID: folderID}, nil
}

// Upload creates a file in the configured folder and returns its Drive ID.
func (u *GoogleDriveUploader) Upload(ctx context.Context, localPath, name string) (string, error) {
	f, err := os.Open(localPath)
	if err != nil {
		return "", fmt.Errorf("open %s: %w", localPath, err)
	}
	defer f.Close()

	meta := &driveapi.File{Name: name, Parents: []string{u.folderID}}
	created, err := u.service.Files.Create(meta).Media(f).Context(ctx).Do()
	if err != nil {
		return "", fmt.Errorf("upload to drive: %w", err)
	}
	return created.Id, nil
}
```

- [ ] **Step 5: Run test to verify it passes**

Run (from `recorder/`): `go test ./internal/drive/`
Expected: PASS. (Compiling this file pulls the Drive/OAuth deps fetched in Task 1.)

- [ ] **Step 6: Commit**

```bash
cd /mnt/md0/github/alte
git add recorder/internal/drive
git commit -m "feat(recorder): drive Uploader interface + service-account backend"
```

---

## Task 5: `app` package (orchestration)

**Files:**
- Create: `recorder/internal/app/app.go`, `recorder/internal/app/app_test.go`

- [ ] **Step 1: Write the failing test**

```go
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
	id       string
	err      error
	gotPath  string
	gotName  string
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
```

- [ ] **Step 2: Run test to verify it fails**

Run (from `recorder/`): `go test ./internal/app/`
Expected: FAIL — `undefined: Run`.

- [ ] **Step 3: Write minimal implementation**

```go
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
```

- [ ] **Step 4: Run test to verify it passes**

Run (from `recorder/`): `go test ./internal/app/`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
cd /mnt/md0/github/alte
git add recorder/internal/app
git commit -m "feat(recorder): record->upload orchestration"
```

---

## Task 6: `main.go` wiring

**Files:**
- Create: `recorder/main.go`

- [ ] **Step 1: Write the implementation**

```go
// recorder/main.go
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	"github.com/tarungka/alte/recorder/internal/app"
	"github.com/tarungka/alte/recorder/internal/audio"
	"github.com/tarungka/alte/recorder/internal/config"
	"github.com/tarungka/alte/recorder/internal/drive"
)

func main() {
	cfg, err := config.Load(os.Args[1:])
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(2)
	}

	ctx := context.Background()
	creds, err := os.ReadFile(cfg.CredentialsFile)
	if err != nil {
		fmt.Fprintln(os.Stderr, "error: read credentials:", err)
		os.Exit(1)
	}
	up, err := drive.NewGoogleDriveUploader(ctx, creds, cfg.FolderID)
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}

	id, err := app.Run(ctx, audio.NewTermuxRecorder(), up, cfg.Title, cfg.Duration, time.Now())
	if err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
	fmt.Printf("uploaded to Drive: %s\n", id)
}
```

- [ ] **Step 2: Verify it builds**

Run (from `recorder/`): `go build ./...`
Expected: builds with no errors (produces no output).

- [ ] **Step 3: Commit**

```bash
cd /mnt/md0/github/alte
git add recorder/main.go
git commit -m "feat(recorder): main wiring (config->drive->app)"
```

---

## Task 7: Tidy, vet, full test, cross-compile, README

**Files:**
- Create: `recorder/README.md`
- Modify: `recorder/go.mod`, `recorder/go.sum` (via tidy)

- [ ] **Step 1: Tidy modules**

Run (from `recorder/`): `go mod tidy`
Expected: `go.mod`/`go.sum` settle to exactly the used deps; no errors.

- [ ] **Step 2: Vet and test everything**

Run (from `recorder/`):
```bash
go vet ./...
go test ./...
```
Expected: `go vet` prints nothing; `go test ./...` shows `ok` for `internal/config`, `internal/audio`, `internal/drive`, `internal/app` (and no failures).

- [ ] **Step 3: Cross-compile the Android binary**

Run (from `recorder/`):
```bash
GOOS=android GOARCH=arm64 CGO_ENABLED=0 go build -o /tmp/alte-recorder-android ./
file /tmp/alte-recorder-android
```
Expected: build succeeds; `file` reports an ARM aarch64 ELF executable. Also confirm a host build: `go build -o /tmp/alte-recorder-host ./` succeeds.

- [ ] **Step 4: Write the README runbook**

```markdown
# Alte Recorder (Android / Termux)

Records audio on a Pixel 9 and uploads it to the Alte Google Drive inbox folder.
The server-side Drive watcher then ingests it.

## One-time setup

1. **Service account:** in Google Cloud, create a service account, enable the
   Drive API, and download its JSON key.
2. **Inbox folder:** create the Drive inbox folder and share it with the service
   account's email address as **Editor**. Note the folder ID (from its URL).
3. **Termux:** install Termux and the **Termux:API** app, then
   `pkg install termux-api`. Verify `termux-microphone-record` works.
4. Copy the service-account JSON and the recorder binary onto the phone.

## Build

```bash
# Android binary (from recorder/)
GOOS=android GOARCH=arm64 CGO_ENABLED=0 go build -o alte-recorder-android ./
```

## Run (in Termux)

```bash
export ALTE_DRIVE_CREDENTIALS=/path/to/service-account.json
export ALTE_DRIVE_FOLDER_ID=<drive-folder-id>
./alte-recorder-android --title "Morning note" --duration 30
```

Prints the uploaded Drive file ID on success.

## Flags

- `--title`   optional source title (sanitized into the filename)
- `--duration` recording length in seconds (default 60)
- `--credentials` service-account JSON path (or `ALTE_DRIVE_CREDENTIALS`)
- `--folder`  Drive inbox folder ID (or `ALTE_DRIVE_FOLDER_ID`)

## Deferred

A live device + real-Drive end-to-end run is not yet verified. All logic is unit
tested on the host with the Termux command and Drive client mocked, and the
binary cross-compiles to android/arm64.
```

- [ ] **Step 5: Commit**

```bash
cd /mnt/md0/github/alte
git add recorder/go.mod recorder/go.sum recorder/README.md
git commit -m "chore(recorder): tidy, README runbook, verify cross-compile"
```

---

## Self-Review Notes (addressed)

- **Spec coverage (Android recorder slice):** module + deps (Task 1), config flags/env (Task 2), Recorder interface + Termux backend with injectable runner (Task 3), Uploader interface + service-account Drive backend (Task 4), record→upload orchestration with deterministic naming (Task 5), `main` wiring (Task 6), tidy/vet/test/cross-compile + README (Task 7). Server `/ingest/audio`, the Drive watcher, and Gemini transcription are **out of scope** (other plans).
- **Type consistency:** `audio.Recorder.Record(ctx, Options) (string, error)`, `drive.Uploader.Upload(ctx, localPath, name) (string, error)`, and `app.Run(ctx, audio.Recorder, drive.Uploader, title, dur, now) (string, error)` are used identically across Tasks 3–6. Constructors `NewTermuxRecorder()` and `NewGoogleDriveUploader(ctx, json, folderID)` match their call sites in `main.go`.
- **No placeholders:** every code step is complete; commands include expected output. Fakes live only in `_test.go` files.

---

## Deferred / Depends-On

- **Server side (separate plan):** `POST /ingest/audio`, the Google Drive watcher that polls the inbox folder and ingests new files, and Gemini transcription — the recorder's uploads are inert until the watcher exists.
- **Live verification:** real service-account key + shared folder + on-device Termux run.
