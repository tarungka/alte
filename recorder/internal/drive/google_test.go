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
