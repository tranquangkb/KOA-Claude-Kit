// Package app holds the core logic.
package app

// Health returns "ok"; a smoke test calls it to prove the module builds and tests run.
func Health() string {
	return "ok"
}
