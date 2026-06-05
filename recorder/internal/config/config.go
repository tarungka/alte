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
