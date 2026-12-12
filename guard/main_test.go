package main

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func signed(t *testing.T, k *ecdsa.PrivateKey, claims map[string]any) string {
	hb, _ := json.Marshal(map[string]string{"alg": "ES256", "kid": "iamagnet-vpn-1"})
	cb, _ := json.Marshal(claims)
	in := b64.EncodeToString(hb) + "." + b64.EncodeToString(cb)
	sum := sha256.Sum256([]byte(in))
	r, s, _ := ecdsa.Sign(rand.Reader, k, sum[:])
	sig := make([]byte, 64)
	r.FillBytes(sig[:32])
	s.FillBytes(sig[32:])
	return in + "." + b64.EncodeToString(sig)
}

func TestGuard(t *testing.T) {
	k, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	other, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	g := &guard{pub: &k.PublicKey, kid: "iamagnet-vpn-1", host: "kc.example", on: true, now: time.Now}
	var seen http.Header
	h := g.wrap(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { seen = r.Header.Clone(); w.WriteHeader(200) }))
	now := time.Now().Unix()
	tok := func(key *ecdsa.PrivateKey, path string, extra map[string]any) string {
		c := map[string]any{"iss": "iamagnet-vpn", "aud": "kc.example", "htm": "GET", "htu": "https://kc.example" + path, "iat": now, "exp": now + 60}
		for a, b := range extra {
			c[a] = b
		}
		return signed(t, key, c)
	}
	do := func(path, token string) int {
		req := httptest.NewRequest("GET", "http://kc.example"+path, nil)
		if token != "" {
			req.Header.Set("X-IAMagnet-VPN", token)
		}
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, req)
		return rec.Code
	}
	// Sin VPN: consola y master denegados; API REST y otros realms abiertos
	for _, p := range []string{"/admin", "/admin/", "/admin/master/console/", "/realms/master/protocol/openid-connect/auth", "/realms/MASTER/account",
		"/admin/realms/../master/console/", "/admin;x=1/master/console/", "/admin/realms/%2e%2e/master/console/", "//admin/master/console/"} {
		if c := do(p, ""); c != 403 {
			t.Errorf("%s sin VPN: %d, se esperaba 403", p, c)
		}
	}
	for _, p := range []string{"/realms/empleados/protocol/openid-connect/auth", "/admin/realms/empleados/users", "/resources/x.css", "/", "/realms/clientes/account"} {
		if c := do(p, ""); c != 200 {
			t.Errorf("%s: %d, se esperaba 200", p, c)
		}
	}
	// Con VPN
	if c := do("/admin/master/console/", tok(k, "/admin/master/console/", nil)); c != 200 {
		t.Errorf("con VPN: %d", c)
	}
	if seen.Get("X-IAMagnet-VPN") != "" {
		t.Error("la cabecera de la VPN no debe llegar a Keycloak")
	}
	bad := []string{tok(other, "/admin/master/console/", nil), tok(k, "/admin/otra/", nil), tok(k, "/admin/master/console/", map[string]any{"aud": "otro"}),
		tok(k, "/admin/master/console/", map[string]any{"exp": now - 100, "iat": now - 160}), tok(k, "/admin/master/console/", map[string]any{"exp": now + 3600}),
		tok(k, "/admin/master/console/", map[string]any{"htm": "POST"}), "a.b.c"}
	for i, b := range bad {
		if c := do("/admin/master/console/", b); c != 403 {
			t.Errorf("token malo %d aceptado (%d)", i, c)
		}
	}
	// Emergencia: VPN_GUARD=off
	g.on = false
	if c := do("/admin/master/console/", ""); c != 200 {
		t.Errorf("con la guardia apagada: %d", c)
	}
}
