// IAMagnet · detalles de las pantallas de subscriptores. Sin este fichero los formularios funcionan igual.
const $ = (id) => document.getElementById(id);

// Botón en espera al enviar, para no mandar dos veces; al volver con «atrás» se reactiva
const busy = (el, on) => { el.classList.toggle("busy", on); if (on) el.setAttribute("aria-busy", "true"); else el.removeAttribute("aria-busy"); };
for (const f of document.querySelectorAll("form")) {
  f.addEventListener("submit", (e) => {
    if (e.defaultPrevented) return;
    if (f.dataset.sent) return e.preventDefault();
    f.dataset.sent = "1";
    const b = f.querySelector(".b-p"); if (b) busy(b, true);
  });
}
for (const a of document.querySelectorAll("a[data-once]")) a.addEventListener("click", (e) => { if (a.classList.contains("busy")) e.preventDefault(); else busy(a, true); });
addEventListener("pageshow", () => { document.querySelectorAll("form").forEach((f) => delete f.dataset.sent); document.querySelectorAll(".busy").forEach((b) => busy(b, false)); });

// Aviso de mayúsculas en las contraseñas
for (const i of document.querySelectorAll('input[type="password"]')) {
  const tip = i.closest(".g")?.querySelector(".caps"); if (!tip) continue;
  const see = (e) => { if (e.getModifierState) tip.hidden = !e.getModifierState("CapsLock"); };
  i.addEventListener("keydown", see); i.addEventListener("keyup", see); i.addEventListener("blur", () => { tip.hidden = true; });
}

// Sin passkeys en el navegador, sobra su botón
if (!window.PublicKeyCredential && document.body.dataset.page === "login") $("authenticateWebAuthnButton")?.remove();

// Registro: requisitos de la contraseña a la vista mientras se escribe
const form = $("kc-register-form"), rules = $("pw-rules");
if (form && rules) {
  const pw = $("password"), again = $("password-confirm"), mail = $("email"), min = Number(form.dataset.min) || 8;
  const set = (r, ok) => rules.querySelector(`[data-r="${r}"]`).classList.toggle("ok", ok);
  const check = () => {
    const p = pw.value; rules.hidden = !p && !again.value;
    set("min", p.length >= min);
    set("mail", !!p && p.toLowerCase() !== (mail?.value || "").trim().toLowerCase());
    set("same", !!p && p === again.value);
  };
  for (const i of [pw, again, mail]) i?.addEventListener("input", check);
}

// Tras un error del servidor, el foco va al primer campo que hay que corregir
document.querySelector('#kc-register-form [aria-invalid="true"]')?.focus();
