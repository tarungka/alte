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
