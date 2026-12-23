// IAMagnet · guardia delante de Keycloak: la consola de administración, el realm master y el inicio de sesión y el
// registro de todas las webs de IAMagnet solo a través de la VPN.
//
// Escucha en :8080 (el puerto público de siempre) y reenvía a Keycloak en 127.0.0.1:8081. Exige la cabecera
// X-IAMagnet-VPN (JWT ES256 de 60 s firmado por la pasarela VPN, aud = este host) en:
//   - /admin y /admin/... (la consola), salvo /admin/realms/... (API REST, protegida por los tokens de Keycloak:
//     la usan los servicios de IAMagnet de servidor a servidor),
//   - /realms/master/... (inicio de sesión de los administradores de Keycloak),
//   - /realms/<realm>/... de cualquier realm menos el de la clínica (empleados, subscriptores «marketing», clientes…):
//     inicio de sesión, registro, cuenta y todo lo que abre un navegador (22-12-2026: todas las webs exigen VPN), salvo:
//     · lo que usan los servicios de servidor a servidor: descubrimiento, claves, token, userinfo, introspección,
//     revocación y cierre de sesión;
//     · en empleados, el inicio de sesión del propio cliente de la VPN (client_id=iamagnet-vpn), que tiene que poder entrar antes
//     de que la VPN esté conectada. Esa sesión solo sirve para la VPN: el resto de clientes sigue exigiendo la VPN.
//
// La clínica (realm clinica) es otro servicio, con usuarios de fuera, y pasa sin cambios.
// Variables: VPN_GUARD=off desactiva la exigencia (emergencia), VPN_GATEWAY_JWK cambia la clave pública,
// KC_PUBLIC_HOST (por defecto RENDER_EXTERNAL_HOSTNAME) fija el host esperado en aud.
package main

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"log"
	"math/big"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strings"
	"time"
)

const defaultJWK = `{"kty":"EC","crv":"P-256","x":"r1iENq3D5zLh0dyWeSDZpnSzDs8J2NhA52FiCoHgUXE","y":"689j8ftHAoatlrnDB0lwbeCPwcPMv62yNWjzjZ6rpjE","kid":"iamagnet-vpn-1"}`

var b64 = base64.RawURLEncoding

type guard struct {
	pub  *ecdsa.PublicKey
	kid  string
	host string
	on   bool
	// hasta cuándo el realm de empleados está abierto sin VPN (excepción temporal)
	empleadosHasta time.Time
	now            func() time.Time
}

func loadKey(raw string) (*ecdsa.PublicKey, string) {
	var j struct{ Kty, Crv, X, Y, Kid string }
	if json.Unmarshal([]byte(raw), &j) != nil || j.Kty != "EC" || j.Crv != "P-256" {
		log.Fatal("VPN_GATEWAY_JWK no válida")
	}
	x, _ := b64.DecodeString(j.X)
	y, _ := b64.DecodeString(j.Y)
	pub := &ecdsa.PublicKey{Curve: elliptic.P256(), X: new(big.Int).SetBytes(x), Y: new(big.Int).SetBytes(y)}
	if !pub.Curve.IsOnCurve(pub.X, pub.Y) {
		log.Fatal("VPN_GATEWAY_JWK fuera de la curva")
	}
	return pub, j.Kid
}

// norm: ruta tal como la interpretará Keycloak (sin parámetros de segmento ;x=y, sin . ni .., en minúsculas)
func norm(p string) string {
	var out []string
	for _, seg := range strings.Split(strings.ReplaceAll(p, "\\", "/"), "/") {
		seg, _, _ = strings.Cut(seg, ";")
		switch seg {
		case "", ".":
		case "..":
			if len(out) > 0 {
				out = out[:len(out)-1]
			}
		default:
			out = append(out, strings.ToLower(seg))
		}
	}
	return "/" + strings.Join(out, "/")
}

// Cliente de la VPN: su inicio de sesión se hace antes de tener la VPN
const vpnClient = "iamagnet-vpn"

// Realms de webs que no son de IAMagnet: se sirven sin VPN
var realmsOpen = map[string]bool{"clinica": true}

// Rutas de un realm que usan los servicios (no el navegador) y no necesitan VPN
var serviceOpen = map[string]bool{
	"":                                                   true,
	"/.well-known/openid-configuration":                  true,
	"/.well-known/uma2-configuration":                    true,
	"/protocol/openid-connect/certs":                     true,
	"/protocol/openid-connect/token":                     true,
	"/protocol/openid-connect/token/introspect":          true,
	"/protocol/openid-connect/userinfo":                  true,
	"/protocol/openid-connect/revoke":                    true,
	"/protocol/openid-connect/logout":                    true,
	"/protocol/openid-connect/logout/backchannel-logout": true,
}

// realmOf: realm y resto de la ruta («marketing», «/account»); realm vacío si no es una ruta de realm
func realmOf(p string) (string, string) {
	rest, ok := strings.CutPrefix(p, "/realms/")
	if !ok {
		return "", ""
	}
	realm, sub, more := strings.Cut(rest, "/")
	if more {
		sub = "/" + sub
	}
	return realm, sub
}

// protectedReq: ¿esta petición exige VPN? (ruta y, en el realm de empleados, el cliente que inicia sesión)
func protectedReq(r *http.Request) bool {
	if protected(r.URL.Path) || protected(r.URL.EscapedPath()) {
		return true
	}
	realm, sub := realmOf(norm(r.URL.Path))
	if realm == "" || realmsOpen[realm] || serviceOpen[sub] {
		return false
	}
	// Inicio de sesión del cliente de la VPN: autorización y pantallas de login (login-actions llevan client_id en la URL)
	if ids := r.URL.Query()["client_id"]; realm == "empleados" && len(ids) == 1 && ids[0] == vpnClient && (sub == "/protocol/openid-connect/auth" || strings.HasPrefix(sub, "/login-actions/")) {
		return false
	}
	return true
}

// protected: ¿esta ruta exige VPN siempre? (consola de administración y realm master)
func protected(raw string) bool {
	p := norm(raw)
	if p == "/admin" || (strings.HasPrefix(p, "/admin/") && !strings.HasPrefix(p, "/admin/realms/")) {
		return true
	}
	if p == "/realms/master" || strings.HasPrefix(p, "/realms/master/") {
		return true
	}
	// Rutas ambiguas (.., ;, \\) hacia la administración: se tratan como protegidas
	return strings.Contains(strings.ToLower(raw), "admin") && (strings.Contains(raw, "..") || strings.Contains(raw, ";") || strings.Contains(raw, "\\"))
}

func (g *guard) valid(tok, method, path string) bool {
	parts := strings.Split(tok, ".")
	if len(parts) != 3 || len(tok) > 8192 {
		return false
	}
	hb, e1 := b64.DecodeString(parts[0])
	cb, e2 := b64.DecodeString(parts[1])
	sig, e3 := b64.DecodeString(parts[2])
	if e1 != nil || e2 != nil || e3 != nil || len(sig) != 64 {
		return false
	}
	var h struct{ Alg, Kid string }
	var c struct {
		Iss, Aud, Htm, Htu string
		Iat, Exp           int64
	}
	if json.Unmarshal(hb, &h) != nil || json.Unmarshal(cb, &c) != nil || h.Alg != "ES256" || (h.Kid != "" && h.Kid != g.kid) {
		return false
	}
	sum := sha256.Sum256([]byte(parts[0] + "." + parts[1]))
	if !ecdsa.Verify(g.pub, sum[:], new(big.Int).SetBytes(sig[:32]), new(big.Int).SetBytes(sig[32:])) {
		return false
	}
	now := g.now().Unix()
	if c.Iss != "iamagnet-vpn" || c.Aud != g.host || c.Exp < now-5 || c.Iat > now+30 || c.Exp-c.Iat > 120 || !strings.EqualFold(c.Htm, method) {
		return false
	}
	u, err := url.Parse(c.Htu)
	return err == nil && u.Path == path
}

const page = `<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Conéctate a la VPN · IAMagnet</title>
<style>body{font-family:system-ui,"Segoe UI",sans-serif;max-width:560px;margin:64px auto;padding:0 20px;color:#14213d;line-height:1.5}</style></head>
<body><h1>Conéctate a la VPN de IAMagnet</h1><p>El inicio de sesión y el registro de las webs de IAMagnet y la consola de administración de Keycloak solo están disponibles desde un equipo conectado a la VPN corporativa, con un usuario del grupo <b>VPNUsers</b>.</p><p>Abre <b>IAMagnet VPN</b> en tu equipo, inicia sesión y vuelve a intentarlo.</p></body></html>`

// starting: página de espera mientras arranca el servicio de acceso; se recarga sola
const starting = `<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="8"><title>Un momento · IAMagnet</title>
<style>:root{color-scheme:light dark}body{font-family:Manrope,system-ui,"Segoe UI",sans-serif;margin:0;min-height:100vh;display:grid;place-content:center;padding:24px;line-height:1.55;color:light-dark(#15181c,#eef0f2);background:light-dark(#fff,#121518)}h1{font-size:34px;line-height:1.1;margin:0 0 10px;letter-spacing:-.02em}p{margin:0;max-width:44ch}i{display:block;width:34px;height:34px;margin-bottom:22px;border-radius:50%;border:4px solid #d7262e;border-right-color:transparent;animation:g 1s linear infinite}@keyframes g{to{transform:rotate(1turn)}}@media(prefers-reduced-motion:reduce){i{animation:none}}</style></head>
<body><main><i></i><h1>Un momento</h1><p>El acceso a IAMagnet se está poniendo en marcha. Esta página se vuelve a cargar sola en unos segundos.</p></main></body></html>`

func (g *guard) wrap(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		tok := r.Header.Get("X-IAMagnet-VPN")
		r.Header.Del("X-IAMagnet-VPN")
		// Excepción temporal (VPN_EMPLEADOS_SIN_VPN_HASTA): el realm de empleados se abre sin VPN hasta esa hora; la consola y master, nunca.
		// Quién entra lo decide después la web, que solo deja pasar sin VPN a los usuarios exentos (VPN_EXEMPT_USERS).
		realm, _ := realmOf(norm(r.URL.Path))
		temporal := realm == "empleados" && g.now().Before(g.empleadosHasta) && !protected(r.URL.Path) && !protected(r.URL.EscapedPath())
		if g.on && !temporal && protectedReq(r) && !g.valid(tok, r.Method, r.URL.Path) {
			log.Printf("denegado sin VPN: %s %s desde %s", r.Method, r.URL.Path, strings.Split(r.Header.Get("X-Forwarded-For"), ",")[0])
			w.Header().Set("content-type", "text/html; charset=utf-8")
			w.Header().Set("cache-control", "no-store")
			w.Header().Set("content-security-policy", "default-src 'none'; style-src 'unsafe-inline'")
			w.WriteHeader(http.StatusForbidden)
			w.Write([]byte(page))
			return
		}
		next.ServeHTTP(w, r)
	})
}

func env(k, d string) string {
	if v := strings.TrimSpace(os.Getenv(k)); v != "" {
		return v
	}
	return d
}

func main() {
	pub, kid := loadKey(env("VPN_GATEWAY_JWK", defaultJWK))
	host := env("KC_PUBLIC_HOST", env("RENDER_EXTERNAL_HOSTNAME", "keycloak-8s55.onrender.com"))
	g := &guard{pub: pub, kid: kid, host: host, on: env("VPN_GUARD", "on") != "off", now: time.Now}
	if v := env("VPN_EMPLEADOS_SIN_VPN_HASTA", ""); v != "" {
		if t, err := time.Parse(time.RFC3339, v); err == nil {
			g.empleadosHasta = t
			if time.Now().Before(t) {
				log.Printf("EXCEPCIÓN TEMPORAL: el realm de empleados se abre sin VPN hasta %s", t.Format(time.RFC3339))
			}
		} else {
			log.Printf("VPN_EMPLEADOS_SIN_VPN_HASTA no válida (%v): se ignora", err)
		}
	}
	up, _ := url.Parse(env("KC_UPSTREAM", "http://127.0.0.1:8081"))
	tr := http.DefaultTransport.(*http.Transport).Clone()
	tr.DisableCompression = true
	rp := &httputil.ReverseProxy{Transport: tr, FlushInterval: -1, Rewrite: func(pr *httputil.ProxyRequest) {
		pr.SetURL(up)
		pr.Out.Host = pr.In.Host
		// Keycloak (KC_PROXY_HEADERS=xforwarded) necesita las cabeceras X-Forwarded-* que pone Render
		for _, h := range []string{"X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Forwarded-Port"} {
			if v := pr.In.Header.Values(h); len(v) > 0 {
				pr.Out.Header[h] = v
			}
		}
	}, ErrorHandler: func(w http.ResponseWriter, r *http.Request, err error) {
		w.Header().Set("retry-after", "10")
		w.Header().Set("cache-control", "no-store")
		if r.Method != http.MethodGet || !strings.Contains(r.Header.Get("Accept"), "text/html") {
			http.Error(w, "Keycloak está arrancando. Vuelve a intentarlo en unos segundos.", http.StatusServiceUnavailable)
			return
		}
		w.Header().Set("content-type", "text/html; charset=utf-8")
		w.Header().Set("content-security-policy", "default-src 'none'; style-src 'unsafe-inline'")
		w.WriteHeader(http.StatusServiceUnavailable)
		w.Write([]byte(starting))
	}}
	log.Printf("guardia VPN de Keycloak en :8080 → %s (host %s, exigencia %v)", up, host, g.on)
	srv := &http.Server{Addr: env("GUARD_ADDR", ":8080"), Handler: g.wrap(rp), ReadHeaderTimeout: 30 * time.Second}
	log.Fatal(srv.ListenAndServe())
}
