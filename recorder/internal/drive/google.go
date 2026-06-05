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
