# Keycloak en Render.com

Servidor central de autenticación (OIDC / SAML) para mis proyectos web.

- Servicio web `keycloak` (Docker, Frankfurt, plan Free) construido desde este `Dockerfile`.
- Base de datos `keycloak-db` (Postgres 17, Frankfurt, plan Free; caduca el 24/11/2026).
- Credenciales en las variables de entorno del servicio en Render, nunca en este repo.

## Variables de entorno

| Variable | Valor |
|---|---|
| `PORT` | `8080` |
| `KC_DB_URL_HOST` | host interno de `keycloak-db` |
| `KC_DB_URL_PORT` | `5432` |
| `KC_DB_URL_DATABASE` | nombre de la base de datos |
| `KC_DB_USERNAME` / `KC_DB_PASSWORD` | credenciales de `keycloak-db` |
| `KC_BOOTSTRAP_ADMIN_USERNAME` / `KC_BOOTSTRAP_ADMIN_PASSWORD` | admin temporal del primer arranque |
| `KC_HOSTNAME` | opcional, p. ej. `https://auth.tudominio.com` (por defecto la URL de onrender.com) |

## Tras el primer arranque

1. Entra en `https://<url>/admin`, crea un admin permanente en `master` y borra el temporal.
2. Crea un realm para los proyectos (no uses `master` para apps).
3. Un client OIDC por proyecto, con sus Valid redirect URIs y Web origins.
4. Issuer de cada app: `https://<url>/realms/<realm>`.

## Plan gratuito

El servicio se duerme tras 15 min sin tráfico y la base de datos gratuita se borra a los 30 días
(+14 de gracia). Para usuarios reales: servicio `starter` y Postgres `basic-256mb`.
Exporta el realm periódicamente (Realm settings → Action → Partial export).

## Realm `iamagnet` (web de IAMagnet)

`import/iamagnet-realm.json` se importa al arrancar con `--import-realm`; si el realm ya existe, no se toca.

- Cliente público `iamagnet-web` con PKCE (S256) para https://iamagnet-demo.onrender.com/auth/callback.
- Registro abierto con los mismos datos que el formulario de contacto: nombre, apellidos, cargo, empresa, correo de empresa española y consentimiento para recibir información.
- Rol `admin` para el usuario administrador `alexrgteleco@gmail.com`; su contraseña inicial sale de la variable de entorno `IAMAGNET_ADMIN_PASSWORD`.
- Roles de la web: `admin`, `proveedor`, `trabajador` y `cliente`. Un usuario sin ninguno de ellos está pendiente de alta hasta que un administrador lo aprueba desde el panel de la web.
- Cliente confidencial `iamagnet-backend` (cuenta de servicio con `view-users`, `query-users`, `manage-users` y `view-realm`) para que la web gestione las altas. Se autentica con una aserción JWT firmada (`private_key_jwt`); Keycloak lee la clave pública en https://iamagnet-demo.onrender.com/api/backend/jwks, así que no hay secreto compartido.
- Sin usuarios de prueba ni de simulación (retirados el 12-12-2026): cada realm solo tiene al administrador `alexrgteleco@gmail.com` (contraseña inicial de la variable `IAMAGNET_ADMIN_PASSWORD`, acceso total) y la cuenta de servicio del backend.
- Sin SMTP configurado: no hay verificación de correo ni recuperación de contraseña. Cuando haya servidor de correo, actívalos en la consola de administración.

## Realms separados por tipo de usuario

`tools/gen_realms.py` genera `import/empleados-realm.json`, `import/clientes-realm.json`, `import/proveedores-realm.json` e `import/marketing-realm.json`. Se importan al arrancar solo si el realm aún no existe; para cambiar un realm ya creado, usa la consola de administración (o bórralo y vuelve a desplegar).
Las contraseñas de los usuarios iniciales salen de `IAMAGNET_ADMIN_PASSWORD` y `IAMAGNET_TEST_PASSWORD`. Ningún secreto va en el repositorio. Todos los realms tienen el cliente público `iamagnet-web` (PKCE) y el cliente `iamagnet-backend` con `private_key_jwt`, igual que el realm `iamagnet`.

| Realm | Quién | Registro | Acceso |
|---|---|---|---|
| `empleados` | Equipo de IAMagnet (`@iamagnet.es`) | Cerrado: los da de alta el administrador | Solo passkeys |
| `clientes` | Usuarios de empresas cliente, agrupados en organizaciones | Cerrado: los da de alta IAMagnet | Contraseña o passkey |
| `proveedores` | Fabricantes de software, agrupados en organizaciones | Abierto, pendiente hasta que IAMagnet asigna un rol | Contraseña o passkey |
| `marketing` | Subscriptores (área de subscriptores y formación eIDAS) | Abierto, con alta inmediata | Contraseña, passkey o Google |

### `empleados`: acceso sin contraseña

- Flujo del navegador `navegador sin contraseña`:
  1. Primero, la sesión existente.
  2. Después, el formulario de correo con passkeys: el navegador ofrece las passkeys guardadas al cargar la página (mediación `optional`), en el autocompletado del campo, o con el botón «Iniciar sesión con passkey».
  3. Si la cuenta ya tiene passkey y el usuario escribe su correo, se le pide la passkey o un código de recuperación, nunca la contraseña.
  4. Solo si la cuenta aún no tiene passkey se pide la contraseña inicial que entrega el administrador. Justo después, Keycloak obliga a registrar una passkey y a guardar 12 códigos de recuperación. Desde ese momento la contraseña ya no se acepta.
- Política de passkeys: credencial descubrible obligatoria, verificación del usuario obligatoria (huella, cara o PIN), ES256 y RS256, sin repetir autenticador y passkeys sincronizadas o de dispositivo (también desde el móvil con QR).
- Acciones obligatorias por defecto para usuarios nuevos: «Registrar passkey» y «Códigos de recuperación». Están desactivadas la contraseña, la OTP y la verificación de correo (no hay SMTP).
- Cada empleado gestiona sus passkeys y códigos en https://keycloak-8s55.onrender.com/realms/empleados/account (Acceso a la cuenta → Inicio de sesión). Si alguien pierde todos sus dispositivos y códigos, el administrador borra sus credenciales en la consola, le pone una contraseña inicial nueva y le añade la acción «Registrar passkey».
- Roles: `admin` (incluye `trabajador`) y `trabajador`.

### `clientes`

- Organizaciones activadas: cada empresa cliente es una organización y sus usuarios son miembros. El ámbito `organization` añade la empresa al token, así la web filtra sus datos.
- Roles:
  - `cliente`: relación, contratos, proyectos, documentos y servicio.
  - `cliente-finanzas`: además, facturas.
  - `cliente-responsable`: además, aceptar entregables y gestionar los usuarios de su empresa.
- Los permisos van como roles del cliente `iamagnet-web` en el claim `permisos`: `relacion:ver`, `contratos:ver`, `proyectos:ver`, `documentos:ver`, `facturas:ver`, `servicio:ver`, `servicio:abrir`, `aceptaciones:firmar` y `usuarios-empresa:gestionar`.

### `proveedores`

- Organizaciones activadas: cada fabricante es una organización. El registro pide producto y web, y el usuario queda pendiente hasta que IAMagnet le asigna `proveedor` o `proveedor-responsable`.
- Permisos:
  - `proveedor`: `partnership:ver`, `oportunidades:ver`, `certificaciones:ver`, `benchmark:revisar` (su ficha del benchmark, para proponer correcciones con documentación oficial), `materiales:ver`, `laboratorio:ver` y `escalados:abrir`.
  - `proveedor-responsable`: además, `partnership:gestionar` y `oportunidades:registrar`.

### `marketing`

- Registro abierto con cualquier correo (desde el 22-12-2026 se admiten correos gratuitos y personales) y sector. La newsletter (y su consentimiento `newsletterConsent`) se retiró el 21-12-2026: en un realm ya creado hay que quitar a mano el atributo del perfil y el rol `newsletter:recibir` (ver más abajo).
- Login social con Google (aplazado hasta el 7-1-2027; en la plantilla está desactivado): cualquier cuenta de Google se registra y entra. Credenciales del cliente OAuth de Google en las variables `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` del servicio; URI de redirección autorizada en Google: `https://keycloak-8s55.onrender.com/realms/marketing/broker/google/endpoint`. En el primer acceso, «Review Profile» pide la empresa (obligatoria) y deja completar cargo y sector. Si ya existe una cuenta con el mismo correo, Keycloak pide confirmar la vinculación y la contraseña de esa cuenta. En un realm ya creado se configura a mano en la consola (Identity providers → Google).
- Todo usuario nuevo recibe `suscriptor` (`formacion-basica:ver`): formación básica de conceptos eIDAS, no la formación interna. Sesión recordada 30 días.

## Realm `clinica` (prototipo eIDAS 2 para pymes: clínica de fisioterapia)

`tools/gen_clinica_realm.py` genera `import/clinica-realm.json` (se importa al arrancar si el realm no existe).

- **Pacientes:** solo se dan de alta con la EUDI Wallet. El proveedor de identidad `eudi-wallet` (OIDC, código + PKCE, `private_key_jwt` sin secreto) es el servicio de onboarding de https://iamagnet-demo.onrender.com/eudi-idp, que verifica el PID con el certificado de acceso de la wallet de referencia de la UE y crea al paciente con los datos del PID, sin contraseña y con la acción obligatoria «Registrar passkey».
- Si alguien vuelve de la wallet sin haber pasado por ese alta, el flujo de primer acceso `clinica sin alta previa` deniega la entrada.
- Roles: `ClinicaAdmin` (única cuenta de la web de gestión, usuario `ClinicaAdmin` con la contraseña de `IAMAGNET_ADMIN_PASSWORD` hasta que registre su passkey) y `ClinicaEnduser` (la web de la clínica lo concede cuando el paciente tiene PID verificado y passkey).
- Clientes: `clinica-web` (web de gestión, PKCE), `clinica-app` (app Android, PKCE, `es.iamagnet.clinica:/oauth2redirect`), `clinica-backend` y `clinica-onboarding` (cuentas de servicio con `private_key_jwt`).
- Flujo del navegador `clinica navegador`: sesión, redirección al proveedor con `kc_idp_hint=eudi-wallet`, o usuario con passkey (la contraseña solo existe para el administrador antes de tener passkey).

## Aplicaciones de IAMagnet (suite /apps de la web)

- `tools/catalog.json` (copia de `iamagnet-demo/suite/catalog.json`) define las aplicaciones, sus roles y los pares de roles incompatibles.
- Cada aplicación es un cliente OIDC público con PKCE (`app-crm`, `app-finanzas`… en `empleados`; `portal-clientes`, `portal-proveedores` y `formacion-eidas` en su realm). Sus roles son roles de ese cliente.
- Los roles se asignan con grupos `/Aplicaciones/<aplicación>/<rol>`. Cada usuario ve sus aplicaciones y roles en su cuenta: `/realms/<realm>/account/groups`.
- El administrador está en `/Aplicaciones/<aplicación>/Acceso total` en todas las aplicaciones (excepción a la segregación, que queda marcada en la monitorización).
- `reimport/`: los realms que se dejen ahí se sobrescriben una vez al arrancar (`kc.sh import --override true`). Se vacía en el commit siguiente, porque el plan gratuito reinicia el servicio a menudo.

### Modelo de roles y Gobierno de identidades

- `tools/catalog.json` también lleva el modelo de roles: departamento propietario de cada aplicación (`dept`) y, por rol, su tipo y su techo de sensibilidad (`roleMeta`). Keycloak solo usa los roles y los grupos; el resto lo aplica la web.
- Cliente `app-gobierno` (Gobierno de identidades) con los roles Propietario de roles, Aprobador de accesos, Administrador IAM y Revisor de accesos. La web solo enseña la aplicación a quien tiene uno de esos roles con un ámbito vigente.
- La aprobación y el aprovisionamiento de accesos pasan de «Seguridad interna» (antes «Identidad y seguridad interna») a Gobierno de identidades; en Seguridad interna queda el autoservicio de solicitudes.
- La cuenta de servicio `iamagnet-backend` del realm `empleados` tiene además `view-clients` y `manage-clients`: al activar una identidad agéntica, la web crea su cliente confidencial (`agt-…`, `private_key_jwt` con las claves públicas del agente, sin secretos) y lo desactiva al suspenderla o retirarla.

## VPN corporativa (guardia delante de Keycloak)

- `guard/` es una guardia (Go, biblioteca estándar) que escucha en el puerto público 8080 y reenvía a Keycloak, que ahora escucha solo en `127.0.0.1:8081`.
- Solo responden con la cabecera `X-IAMagnet-VPN` firmada por la pasarela VPN de IAMagnet (`iamagnet-vpn`):
  - la consola de administración (`/admin`, salvo la API REST `/admin/realms/...`) y el realm `master`;
  - desde el 22-12-2026, todos los realms menos `clinica` (empleados, `marketing` de los subscriptores, clientes…) en todo lo que abre el navegador, también el registro: inicio de sesión de la web y de las apps, cuenta, passkeys… Sin VPN no se puede empezar el login de empleados.
- Excepciones, sin VPN: lo que usan los servicios de servidor a servidor (descubrimiento, claves, token, userinfo, introspección, revocación y cierre de sesión) y el inicio de sesión del propio cliente de la VPN (`client_id=iamagnet-vpn`, un único `client_id` en la URL), que tiene que poder entrar antes de que la VPN esté conectada. Esa sesión solo sirve para la VPN.
- La clínica (realm `clinica`) y la API REST siguen igual.
- Emergencia: la variable `VPN_GUARD=off` en Render desactiva la exigencia.
- Realm `empleados`: grupo `VPNUsers` (solo sus miembros pueden conectarse a la VPN; el administrador está dentro) y cliente público `iamagnet-vpn` (PKCE, redirección a `http://127.0.0.1:8891/callback`, grupos en el token). En los realms ya creados los prepara la web al arrancar.

### Retirada de la newsletter en el realm `marketing` ya creado (21-12-2026)

El import solo se aplica a realms nuevos. En el Keycloak en marcha, en la consola de administración del realm `marketing`:

1. Realm settings → User profile: borrar el atributo `newsletterConsent`.
2. Clients → `iamagnet-web` → Roles y Clients → `formacion-eidas` → Roles: borrar `newsletter:recibir` (deja de figurar en el
   rol `suscriptor` y en el grupo «Suscriptor»). Sin esto, la detección de deriva de la web avisa de un rol fuera del catálogo.

## Pantallas propias de los subscriptores (tema `iamagnet-subscriptores`, 23-12-2026)

`themes/iamagnet-subscriptores/login` tiene las pantallas de acceso y registro del realm `marketing`, con plantillas, estilos y textos de IAMagnet. Parte del tema `base` (sin estilos), así que no se carga nada del aspecto de Keycloak, y las pantallas sin plantilla propia (verificación, códigos, passkeys…) salen con el mismo diseño.

- La contraseña va del navegador a Keycloak, sin pasar por la web: se conservan las passkeys, Google, el bloqueo por intentos y la sesión única con la formación.
- Activar en el realm ya creado: consola → realm `marketing` → Realm settings → Themes → Login theme → `iamagnet-subscriptores`. En un realm nuevo ya viene en el import.
- **Volver atrás:** el mismo desplegable en «Choose an option» (vacío). Es inmediato, sin desplegar y sin tocar cuentas.
- Al cambiar CSS o JS, subir `assets` en `theme.properties` (el navegador guarda los estáticos 30 días).
- Al subir de versión de Keycloak, comparar `template.ftl`, `login.ftl`, `register.ftl` y `user-profile-commons.ftl` con los del tema `base` nuevo.
- `IAMAGNET_WEB_URL` cambia la web de los enlaces (por defecto https://iamagnet-demo.onrender.com).
- «¿Has olvidado tu contraseña?» aparece solo al activar Forgot password en el realm (hace falta servidor de correo); mientras, se ofrece escribir a hola@iamagnet.es.
