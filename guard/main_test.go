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
	for _, p := range []string{"/admin/realms/empleados/users", "/resources/x.css", "/",
		// la clínica es otro servicio: abierta
		"/realms/clinica/protocol/openid-connect/auth", "/realms/clinica/login-actions/authenticate", "/realms/clinica/broker/eudi-wallet/endpoint",
		// servidor a servidor en el resto de realms
		"/realms/marketing", "/realms/marketing/.well-known/openid-configuration", "/realms/marketing/protocol/openid-connect/certs", "/realms/marketing/protocol/openid-connect/token",
		"/realms/marketing/protocol/openid-connect/logout", "/realms/iamagnet/.well-known/openid-configuration", "/realms/clientes/protocol/openid-connect/userinfo",
		// servidor a servidor en el realm de empleados
		"/realms/empleados/.well-known/openid-configuration", "/realms/empleados/protocol/openid-connect/certs", "/realms/empleados/protocol/openid-connect/token",
		"/realms/empleados/protocol/openid-connect/userinfo", "/realms/empleados/protocol/openid-connect/token/introspect", "/realms/empleados/protocol/openid-connect/logout",
		// el cliente de la VPN inicia sesión antes de tener la VPN
		"/realms/empleados/protocol/openid-connect/auth?client_id=iamagnet-vpn&response_type=code", "/realms/empleados/login-actions/authenticate?session_code=x&execution=y&client_id=iamagnet-vpn&tab_id=z",
		"/realms/empleados/login-actions/required-action?execution=webauthn-register-passwordless&client_id=iamagnet-vpn&tab_id=z"} {
		if c := do(p, ""); c != 200 {
			t.Errorf("%s: %d, se esperaba 200", p, c)
		}
	}
	// Inicio de sesión de empleados (web, apps, cuenta) sin VPN: denegado
	for _, p := range []string{"/realms/empleados/protocol/openid-connect/auth?client_id=iamagnet-web", "/realms/empleados/protocol/openid-connect/auth?client_id=app-crm",
		"/realms/empleados/protocol/openid-connect/auth", "/realms/empleados/login-actions/authenticate?session_code=x&client_id=iamagnet-web",
		"/realms/empleados/login-actions/authenticate?session_code=x", "/realms/empleados/account", "/realms/empleados/account/groups", "/realms/EMPLEADOS/account",
		"/realms/empleados/protocol/openid-connect/auth?client_id=iamagnet-web&client_id=iamagnet-vpn", "/realms/empleados/protocol/openid-connect/auth?client_id=iamagnet-vpn&client_id=iamagnet-web", "/realms/empleados/./protocol/openid-connect/auth?client_id=iamagnet-web",
		"/realms/clientes/../empleados/protocol/openid-connect/auth", "/realms/empleados/protocol/openid-connect/registrations?client_id=iamagnet-vpn"} {
		if c := do(p, ""); c != 403 {
			t.Errorf("%s sin VPN: %d, se esperaba 403", p, c)
		}
	}
	// Subscriptores y el resto de webs (22-12-2026): inicio de sesión, registro y cuenta también exigen VPN
	for _, p := range []string{"/realms/marketing/protocol/openid-connect/auth?client_id=iamagnet-web", "/realms/marketing/protocol/openid-connect/registrations?client_id=iamagnet-web",
		"/realms/marketing/account/", "/realms/MARKETING/account", "/realms/marketing/login-actions/registration?client_id=iamagnet-web", "/realms/marketing/broker/google/endpoint",
		"/realms/clientes/account", "/realms/proveedores/protocol/openid-connect/registrations", "/realms/iamagnet/account", "/realms/clinica/../marketing/account",
		// el permiso del cliente de la VPN solo vale en empleados
		"/realms/marketing/protocol/openid-connect/auth?client_id=iamagnet-vpn"} {
		if c := do(p, ""); c != 403 {
			t.Errorf("%s sin VPN: %d, se esperaba 403", p, c)
		}
	}
	if c := do("/realms/marketing/protocol/openid-connect/auth?client_id=iamagnet-web", tok(k, "/realms/marketing/protocol/openid-connect/auth", nil)); c != 200 {
		t.Errorf("login de subscriptores con VPN: %d", c)
	}
	if c := do("/realms/empleados/protocol/openid-connect/auth?client_id=iamagnet-web", tok(k, "/realms/empleados/protocol/openid-connect/auth", nil)); c != 200 {
		t.Errorf("login de empleados con VPN: %d", c)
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
	g.on = true
	// Excepción temporal del realm de empleados: abre el login de empleados, nunca la consola ni master
	g.empleadosHasta = time.Now().Add(time.Hour)
	if c := do("/realms/empleados/protocol/openid-connect/auth", ""); c != 200 {
		t.Errorf("empleados con la excepción temporal: %d", c)
	}
	for _, p := range []string{"/admin/master/console/", "/realms/master/protocol/openid-connect/auth", "/realms/marketing/account"} {
		if c := do(p, ""); c != 403 {
			t.Errorf("%s con la excepción: %d, se esperaba 403", p, c)
		}
	}
	g.empleadosHasta = time.Now().Add(-time.Minute)
	if c := do("/realms/empleados/protocol/openid-connect/auth", ""); c != 403 {
		t.Errorf("excepción caducada: %d", c)
	}
}
