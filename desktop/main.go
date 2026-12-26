// ForeAI desktop app: watches Uneekor VIEW's shot folder, coaches each new shot with a local Ollama model,
// and shows the results in a native window.
package main

import (
	"context"
	"embed"
	"io/fs"
	"log"
	"net/http"
	"os"
	"strings"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
)

// frontend/dist is the React build. `npm run build` in frontend/ writes it here.
//
//go:embed all:frontend/dist
var frontendAssets embed.FS

func main() {
	// The release build has no console, so send log output to a file.
	if logFile, err := os.OpenFile(appLogPath(), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644); err == nil {
		log.SetOutput(logFile)
		defer logFile.Close()
	}
	log.Printf("ForeAI starting")

	state := NewAppState()
	watcher := NewWatcher(state, shotDir)
	go watcher.Run()

	api := &API{state: state, watcher: watcher, shotDir: shotDir}
	assets, err := fs.Sub(frontendAssets, "frontend/dist")
	if err != nil {
		log.Fatal(err)
	}

	// FOREAI_HTTP=127.0.0.1:8765 serves the same app over plain HTTP (no window), for scripts and browsers.
	if address := os.Getenv("FOREAI_HTTP"); address != "" {
		log.Fatal(serveHTTP(address, api, assets, watcher))
	}

	err = wails.Run(&options.App{
		Title:     "ForeAI",
		Width:     1200,
		Height:    820,
		MinWidth:  900,
		MinHeight: 600,
		// The React screens call /api/... ; Wails sends those requests to the Go handler.
		AssetServer: &assetserver.Options{
			Assets:  assets,
			Handler: api,
		},
		BackgroundColour: &options.RGBA{R: 7, G: 16, B: 11, A: 1},
		OnShutdown: func(ctx context.Context) {
			watcher.Stop()
		},
	})
	if err != nil {
		log.Fatal(err)
	}
}

// serveHTTP serves the React app and the API on a plain local address.
func serveHTTP(address string, api *API, assets fs.FS, watcher *Watcher) error {
	files := http.FileServer(http.FS(assets))
	mux := http.NewServeMux()
	mux.Handle("/api/", api)
	mux.Handle("/", http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if strings.HasPrefix(r.URL.Path, "/api/") {
			api.ServeHTTP(w, r)
			return
		}
		files.ServeHTTP(w, r)
	}))
	defer watcher.Stop()
	log.Printf("ForeAI: http://%s", address)
	return http.ListenAndServe(address, mux)
}
