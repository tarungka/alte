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
