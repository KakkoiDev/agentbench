// Package todo: the todo list as pure functions (data in, data out). No I/O here: storage and HTTP live at the edges
// (web.go, the server and browser mains), so the same code runs on a server and in a browser (WebAssembly).
package todo

import "strings"

type Todo struct {
	ID   string `json:"id"`
	Text string `json:"text"`
	Done bool   `json:"done"`
}

// Add appends a todo with the trimmed text; an empty text leaves the list as it was.
func Add(list []Todo, id, text string) []Todo {
	text = strings.TrimSpace(text)
	if text == "" {
		return list
	}
	return append(clone(list), Todo{ID: id, Text: text})
}

// Update applies f to the todo with this id. ok is false when there is none.
func Update(list []Todo, id string, f func(Todo) Todo) (out []Todo, ok bool) {
	out = clone(list)
	for i, t := range out {
		if t.ID == id {
			out[i] = f(t)
			return out, true
		}
	}
	return list, false
}

func Toggle(t Todo) Todo { t.Done = !t.Done; return t }

// Retext changes the text (trimmed); an empty text keeps the old one.
func Retext(text string) func(Todo) Todo {
	return func(t Todo) Todo {
		if s := strings.TrimSpace(text); s != "" {
			t.Text = s
		}
		return t
	}
}

func Delete(list []Todo, id string) (out []Todo, ok bool) {
	for _, t := range list {
		if t.ID == id {
			ok = true
			continue
		}
		out = append(out, t)
	}
	if !ok {
		return list, false
	}
	return out, true
}

// Filter: "active" (not done), "done", anything else: all.
func Filter(list []Todo, filter string) []Todo {
	var out []Todo
	for _, t := range list {
		if filter == "all" || (filter == "active" && !t.Done) || (filter == "done" && t.Done) {
			out = append(out, t)
		}
	}
	return out
}

func Left(list []Todo) string {
	n := len(Filter(list, "active"))
	if n == 1 {
		return "1 item left"
	}
	return itoa(n) + " items left"
}

func NormalFilter(f string) string {
	if f == "active" || f == "done" {
		return f
	}
	return "all"
}

func clone(list []Todo) []Todo { return append([]Todo(nil), list...) }

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	s := ""
	for ; n > 0; n /= 10 {
		s = string(rune('0'+n%10)) + s
	}
	return s
}
