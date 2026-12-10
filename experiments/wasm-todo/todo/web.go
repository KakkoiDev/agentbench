package todo

import (
	"crypto/rand"
	"embed"
	"encoding/hex"
	"html/template"
	"net/http"
	"sync"
)

//go:embed page.html
var files embed.FS
var page = template.Must(template.ParseFS(files, "page.html"))

// Store is the edge: a JSON file on a server, the Cache API in a browser.
type Store interface {
	Load() ([]Todo, error)
	Save([]Todo) error
}

// Handler serves the app's contract (spec 01-todo): pages and form posts, 303 back to the page.
func Handler(store Store) http.Handler {
	var mu sync.Mutex
	change := func(w http.ResponseWriter, r *http.Request, f func([]Todo) ([]Todo, bool)) {
		mu.Lock()
		defer mu.Unlock()
		list, err := store.Load()
		if err != nil {
			http.Error(w, err.Error(), 500)
			return
		}
		next, ok := f(list)
		if !ok {
			http.NotFound(w, r)
			return
		}
		if err := store.Save(next); err != nil {
			http.Error(w, err.Error(), 500)
			return
		}
		http.Redirect(w, r, "/", http.StatusSeeOther)
	}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		list, err := store.Load()
		mu.Unlock()
		if err != nil {
			http.Error(w, err.Error(), 500)
			return
		}
		f := NormalFilter(r.URL.Query().Get("filter"))
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		page.Execute(w, map[string]any{"Todos": Filter(list, f), "Left": Left(list), "Filter": f})
	})
	mux.HandleFunc("POST /todos", func(w http.ResponseWriter, r *http.Request) {
		change(w, r, func(l []Todo) ([]Todo, bool) { return Add(l, newID(), r.FormValue("text")), true })
	})
	mux.HandleFunc("POST /todos/{id}/toggle", func(w http.ResponseWriter, r *http.Request) {
		change(w, r, func(l []Todo) ([]Todo, bool) { return Update(l, r.PathValue("id"), Toggle) })
	})
	mux.HandleFunc("POST /todos/{id}/delete", func(w http.ResponseWriter, r *http.Request) {
		change(w, r, func(l []Todo) ([]Todo, bool) { return Delete(l, r.PathValue("id")) })
	})
	mux.HandleFunc("POST /todos/{id}/edit", func(w http.ResponseWriter, r *http.Request) {
		change(w, r, func(l []Todo) ([]Todo, bool) { return Update(l, r.PathValue("id"), Retext(r.FormValue("text"))) })
	})
	return mux
}

func newID() string {
	b := make([]byte, 8)
	rand.Read(b)
	return hex.EncodeToString(b)
}
