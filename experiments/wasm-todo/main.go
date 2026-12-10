//go:build !(js && wasm)

// The server: listens on 127.0.0.1:$PORT, the todos in $DATA_DIR/todos.json.
package main

import (
	"encoding/json"
	"errors"
	"io/fs"
	"log"
	"net/http"
	"os"
	"path/filepath"

	"app/todo"
)

type fileStore string

func (f fileStore) Load() ([]todo.Todo, error) {
	b, err := os.ReadFile(string(f))
	if errors.Is(err, fs.ErrNotExist) {
		return nil, nil
	}
	var l []todo.Todo
	if err == nil {
		err = json.Unmarshal(b, &l)
	}
	return l, err
}

func (f fileStore) Save(l []todo.Todo) error {
	b, _ := json.Marshal(l)
	tmp := string(f) + ".tmp"
	if err := os.WriteFile(tmp, b, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, string(f))
}

func main() {
	mux := http.NewServeMux()
	mux.Handle("/", todo.Handler(fileStore(filepath.Join(os.Getenv("DATA_DIR"), "todos.json"))))
	mux.Handle("GET /htmx.min.js", http.FileServer(http.Dir("web")))
	log.Fatal(http.ListenAndServe("127.0.0.1:"+os.Getenv("PORT"), mux))
}
