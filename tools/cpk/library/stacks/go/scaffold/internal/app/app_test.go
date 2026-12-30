package app

import "testing"

func TestHealth(t *testing.T) {
	if got := Health(); got != "ok" {
		t.Fatalf("Health() = %q, want ok", got)
	}
}
