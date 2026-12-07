//go:build js && wasm

// The browser build: runs inside the service worker (web/sw.js). The worker hands every app request to goHandle and
// returns its answer; the todos persist through the worker's Cache API (loaded before start, saved after each change).
package main

import (
	"encoding/json"
	"io"
	"net/http/httptest"
	"strings"
	"syscall/js"

	"app/todo"
)

type cacheStore struct{}

func (cacheStore) Load() ([]todo.Todo, error) {
	var l []todo.Todo
	s := js.Global().Get("__todoData")
	if s.Type() == js.TypeString && s.String() != "" {
		err := json.Unmarshal([]byte(s.String()), &l)
		return l, err
	}
	return nil, nil
}

func (cacheStore) Save(l []todo.Todo) error {
	b, _ := json.Marshal(l)
	js.Global().Set("__todoData", string(b))
	js.Global().Call("__todoSave", string(b)) // async write to the Cache API; the in-memory copy is current
	return nil
}

func main() {
	h := todo.Handler(cacheStore{})
	js.Global().Set("goHandle", js.FuncOf(func(this js.Value, a []js.Value) any {
		req := httptest.NewRequest(a[0].String(), a[1].String(), strings.NewReader(a[2].String()))
		if ct := a[3].String(); ct != "" {
			req.Header.Set("Content-Type", ct)
		}
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, req)
		res := rec.Result()
		body, _ := io.ReadAll(res.Body)
		headers := map[string]any{}
		for k := range res.Header {
			headers[k] = res.Header.Get(k)
		}
		return map[string]any{"status": res.StatusCode, "headers": headers, "body": string(body)}
	}))
	js.Global().Call("__goReady")
	select {}
}
