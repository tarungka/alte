// recorder/internal/drive/drive.go
package drive

import "context"

// Uploader uploads a local file and returns the remote file ID.
type Uploader interface {
	Upload(ctx context.Context, localPath, name string) (string, error)
}
