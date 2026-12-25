// ForeAI desktop app: watches Uneekor VIEW's shot folder, coaches each new shot with a local Ollama model,
// and shows the results in a native window.
package main

import (
	"context"
	"embed"
	"io/fs"
	"log"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
)

// frontend/dist is the React build, copied from static/ by desktop/sync-frontend.ps1.
//
//go:embed all:frontend/dist
var frontendAssets embed.FS

func main() {
	state := NewAppState()
	watcher := NewWatcher(state, shotDir)
	go watcher.Run()

	api := &API{state: state, watcher: watcher, shotDir: shotDir}
	assets, err := fs.Sub(frontendAssets, "frontend/dist")
	if err != nil {
		log.Fatal(err)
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
