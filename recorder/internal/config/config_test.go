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
