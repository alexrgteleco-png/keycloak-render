#!/usr/bin/env python3
"""Genera los realms separados de IAMagnet (empleados, clientes, proveedores, marketing) en import/.

Las contraseñas nunca se escriben aquí: se usan los marcadores ${IAMAGNET_ADMIN_PASSWORD} y
${IAMAGNET_TEST_PASSWORD}, que Keycloak sustituye al importar con las variables de entorno del servicio.
Uso: python3 tools/gen_realms.py
"""
import json, os, copy

HERE = os.path.dirname(os.path.abspath(__file__))
IMPORT = os.path.join(HERE, "..", "import")
WEB = "https://iamagnet-demo.onrender.com"
LOCAL = "http://localhost:8080"
LOCALES = ["es", "ca", "en", "fr"]
# Misma política que el realm «iamagnet»: Keycloak valida la política al importar las contraseñas de las variables
# de entorno, y una política más estricta haría fallar el arranque. Se puede endurecer después en la consola.
POLICY = "length(8) and notUsername and notEmail"

base = json.load(open(os.path.join(IMPORT, "iamagnet-realm.json")))
_up = json.loads(base["components"]["org.keycloak.userprofile.UserProfileProvider"][0]["config"]["kc.user.profile.config"][0])
COMPANY_EMAIL_PATTERN = next(a for a in _up["attributes"] if a["name"] == "email")["validations"]["pattern"]["pattern"]

RW = {"view": ["admin", "user"], "edit": ["admin", "user"]}
RO = {"view": ["admin", "user"], "edit": ["admin"]}


def title_html(sub):
    return ('<span style="font-weight:800;letter-spacing:-.02em"><span style="color:#d7262e">IAM</span>agnet</span><br>'
            '<span style="font-size:.55em;font-weight:600">Ideas for <span style="color:#d7262e">eIDAS</span></span>'
            f'<br><span style="font-size:.45em;font-weight:600;color:#5b646e">{sub}</span>')


def attr(name, label, required=True, validations=None, perms=RW, annotations=None, multivalued=False):
    a = {"name": name, "displayName": label, "validations": validations or {}, "permissions": perms, "multivalued": multivalued}
    if required:
        a["required"] = {"roles": ["user"]}
    if annotations:
        a["annotations"] = annotations
    return a


def profile(email_pattern, email_help, extra, email_label="Correo de empresa"):
    email_v = {"email": {}, "length": {"max": 254}}
    if email_pattern:
        email_v["pattern"] = {"pattern": email_pattern, "error-message": "Usa un correo válido para este acceso."}
    attrs = [
        attr("username", "Usuario", required=False, validations={"length": {"min": 3, "max": 255}, "username-prohibited-characters": {}, "up-username-not-idn-homograph": {}}),
        attr("email", email_label, validations=email_v, annotations={"inputType": "html5-email", "inputHelperTextBefore": email_help}),
        attr("firstName", "Nombre", validations={"length": {"min": 2, "max": 80}, "person-name-prohibited-characters": {}}),
        attr("lastName", "Apellidos", validations={"length": {"max": 80}, "person-name-prohibited-characters": {}}),
    ] + extra
    cfg = {"unmanagedAttributePolicy": "ADMIN_EDIT", "attributes": attrs, "groups": []}
    return {"org.keycloak.userprofile.UserProfileProvider": [{"providerId": "declarative-user-profile", "subComponents": {},
            "config": {"kc.user.profile.config": [json.dumps(cfg, ensure_ascii=False)]}}]}


JOB = attr("jobTitle", "Cargo", required=False, validations={"length": {"max": 80}})
COMPANY = attr("company", "Empresa", validations={"length": {"min": 2, "max": 120}})
CONSENT = attr("marketingConsent", "Consentimiento", validations={"options": {"options": ["si"]}}, multivalued=True,
               annotations={"inputType": "multiselect-checkboxes", "inputOptionLabels": {"si": "Acepto recibir información de IAMagnet sobre sus servicios por correo electrónico. Puedo darme de baja en cualquier momento."}})


def web_client(perm_roles=None, desc=""):
    mappers = [
        {"name": "roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-realm-role-mapper",
         "config": {"claim.name": "roles", "multivalued": "true", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "true", "userinfo.token.claim": "true"}},
        {"name": "company", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper",
         "config": {"user.attribute": "company", "claim.name": "company", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "false", "userinfo.token.claim": "true"}},
        {"name": "jobTitle", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper",
         "config": {"user.attribute": "jobTitle", "claim.name": "job_title", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "false", "userinfo.token.claim": "true"}},
    ]
    if perm_roles:
        mappers.append({"name": "permisos", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper",
                        "config": {"usermodel.clientRoleMapping.clientId": "iamagnet-web", "claim.name": "permisos", "multivalued": "true", "jsonType.label": "String",
                                   "id.token.claim": "true", "access.token.claim": "true", "userinfo.token.claim": "true"}})
    return {"clientId": "iamagnet-web", "name": "Web de IAMagnet", "description": desc, "enabled": True, "publicClient": True, "protocol": "openid-connect",
            "standardFlowEnabled": True, "implicitFlowEnabled": False, "directAccessGrantsEnabled": False, "serviceAccountsEnabled": False,
            "frontchannelLogout": True, "consentRequired": False, "rootUrl": WEB, "baseUrl": "/",
            "redirectUris": [WEB + "/auth/callback", LOCAL + "/auth/callback"], "webOrigins": [WEB, LOCAL],
            "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": WEB + "/*##" + LOCAL + "/*"},
            "protocolMappers": mappers}


BACKEND = {"clientId": "iamagnet-backend", "name": "Backend de la web de IAMagnet (gestión de altas)", "enabled": True, "publicClient": False,
           "clientAuthenticatorType": "client-jwt", "standardFlowEnabled": False, "implicitFlowEnabled": False, "directAccessGrantsEnabled": False,
           "serviceAccountsEnabled": True, "protocol": "openid-connect",
           # Keycloak 26.8.2+: la API de administración exige el ámbito kc-admin-api en el token (si falta, 401)
           "defaultClientScopes": ["basic", "web-origins", "acr", "profile", "roles", "email", "kc-admin-api"],
           "attributes": {"use.jwks.url": "true", "jwks.url": WEB + "/api/backend/jwks", "token.endpoint.auth.signing.alg": "RS256"}}
BACKEND_SA = {"username": "service-account-iamagnet-backend", "enabled": True, "serviceAccountClientId": "iamagnet-backend",
              "clientRoles": {"realm-management": ["view-users", "manage-users", "query-users", "view-realm"]}}


def passkeys(mediation="conditional"):
    # Política de WebAuthn sin contraseña (passkeys): credencial descubrible, verificación del usuario obligatoria
    return {"webAuthnPolicyPasswordlessRpEntityName": "IAMagnet", "webAuthnPolicyPasswordlessSignatureAlgorithms": ["ES256", "RS256"],
            "webAuthnPolicyPasswordlessRpId": "", "webAuthnPolicyPasswordlessAttestationConveyancePreference": "none",
            "webAuthnPolicyPasswordlessAuthenticatorAttachment": "not specified", "webAuthnPolicyPasswordlessRequireResidentKey": "Yes",
            "webAuthnPolicyPasswordlessUserVerificationRequirement": "required", "webAuthnPolicyPasswordlessCreateTimeout": 0,
            "webAuthnPolicyPasswordlessAvoidSameAuthenticatorRegister": True, "webAuthnPolicyPasswordlessAcceptableAaguids": [],
            "webAuthnPolicyPasswordlessExtraOrigins": [], "webAuthnPolicyPasswordlessPasskeysEnabled": True,
            "webAuthnPolicyPasswordlessMediation": mediation}


def realm(name, sub, **kw):
    r = {"realm": name, "enabled": True, "displayName": "IAMagnet · " + sub, "displayNameHtml": title_html(sub),
         "registrationAllowed": False, "registrationEmailAsUsername": True, "loginWithEmailAllowed": True, "duplicateEmailsAllowed": False,
         "verifyEmail": False, "resetPasswordAllowed": False, "rememberMe": False, "editUsernameAllowed": False,
         "bruteForceProtected": True, "failureFactor": 10, "permanentLockout": False, "maxFailureWaitSeconds": 900, "waitIncrementSeconds": 60,
         "passwordPolicy": POLICY,
         "internationalizationEnabled": True, "supportedLocales": LOCALES, "defaultLocale": "es", "sslRequired": "external",
         "accessTokenLifespan": 300, "ssoSessionIdleTimeout": 7200, "ssoSessionMaxLifespan": 36000,
         "revokeRefreshToken": True, "refreshTokenMaxReuse": 0, **passkeys()}
    r.update(kw)
    return r


def user(email, first, last, roles, password_var, company, job, client_roles=None, required=None, extra=None):
    u = {"username": email, "email": email, "emailVerified": True, "enabled": True, "firstName": first, "lastName": last,
         "attributes": {"company": [company], "jobTitle": [job], **(extra or {})},
         "credentials": [{"type": "password", "value": "${" + password_var + "}", "temporary": False}], "realmRoles": roles}
    if client_roles:
        u["clientRoles"] = {"iamagnet-web": client_roles}
    if required:
        u["requiredActions"] = required
    return u


def croles(items):
    return [{"name": n, "description": d, "clientRole": True} for n, d in items]


def rrole(name, desc, client=None, realm_comp=None):
    r = {"name": name, "description": desc}
    if client or realm_comp:
        r["composite"] = True
        r["composites"] = {}
        if client:
            r["composites"]["client"] = {"iamagnet-web": client}
        if realm_comp:
            r["composites"]["realm"] = realm_comp
    return r


def default_role(name, extra_realm=None, client=None):
    d = {"name": "default-roles-" + name, "composite": True, "composites": {"realm": ["user", "offline_access", "uma_authorization"] + (extra_realm or [])}}
    if client:
        d["composites"]["client"] = {"iamagnet-web": client}
    return d


# =====================================================================================
# 1. EMPLEADOS · experiencia sin contraseña (passkeys) avanzada
# =====================================================================================
EMP_EMAIL = r"^(?i)(alexrgteleco@gmail\.com|[a-z0-9._%+-]+@iamagnet\.es)$"
PK = "webauthn-passwordless"
RC = "recovery-authn-codes"


def ex(authenticator=None, requirement="REQUIRED", prio=10, flow=None, config=None):
    e = {"requirement": requirement, "priority": prio, "userSetupAllowed": False}
    if flow:
        e.update({"authenticatorFlow": True, "flowAlias": flow})
    else:
        e.update({"authenticatorFlow": False, "authenticator": authenticator})
    if config:
        e["authenticatorConfig"] = config
    return e


def flow(alias, desc, executions, top=False):
    return {"alias": alias, "description": desc, "providerId": "basic-flow", "topLevel": top, "builtIn": False, "authenticationExecutions": executions}


# Interruptor: con PASSKEYS = False los empleados entran con usuario y contraseña (sin alta obligatoria de passkey).
# Los flujos sin contraseña se mantienen en el realm para volver a activarlos cambiando solo esta línea.
PASSKEYS = False
BROWSER = "navegador sin contraseña"
PASSWORD_BROWSER = "navegador con contraseña"
emp_flows = [
    flow(PASSWORD_BROWSER, "Temporal: sesión existente, o usuario y contraseña. Las passkeys se pueden registrar desde la cuenta pero no se exigen.", [
        ex("auth-cookie", "ALTERNATIVE", 10),
        ex(None, "ALTERNATIVE", 20, flow="con contraseña - formularios"),
    ], top=True),
    flow("con contraseña - formularios", "Usuario y contraseña", [
        ex("auth-username-password-form", "REQUIRED", 10),
    ]),
    flow(BROWSER, "Passkeys como único método: sesión existente, o usuario + passkey. La contraseña solo sirve una vez, para dar de alta la primera passkey.", [
        ex("auth-cookie", "ALTERNATIVE", 10),
        ex(None, "ALTERNATIVE", 20, flow="sin contraseña - formularios"),
    ], top=True),
    flow("sin contraseña - formularios", "Correo con autocompletado de passkeys (conditional UI) y botón «Iniciar sesión con passkey»", [
        ex("auth-username-form", "REQUIRED", 10),
        ex(None, "CONDITIONAL", 20, flow="sin contraseña - si no usó passkey"),
    ]),
    flow("sin contraseña - si no usó passkey", "Solo si el usuario escribió el correo en lugar de elegir una passkey", [
        ex("conditional-credential", "REQUIRED", 10, config="no ha usado passkey"),
        ex(None, "CONDITIONAL", 20, flow="sin contraseña - cuenta con passkey"),
        ex(None, "CONDITIONAL", 30, flow="sin contraseña - alta inicial"),
    ]),
    flow("sin contraseña - cuenta con passkey", "La cuenta ya tiene passkey: se pide la passkey (o un código de recuperación); nunca la contraseña", [
        ex("conditional-user-configured", "REQUIRED", 10),
        ex("webauthn-authenticator-passwordless", "ALTERNATIVE", 20),
        ex("auth-recovery-authn-code-form", "ALTERNATIVE", 30),
    ]),
    flow("sin contraseña - alta inicial", "Primer acceso sin passkey: contraseña de un solo uso entregada por el administrador y alta obligatoria de passkey y códigos de recuperación", [
        ex("conditional-credential", "REQUIRED", 10, config="sin passkey ni código usados"),
        ex("auth-password-form", "REQUIRED", 20),
    ]),
]
emp_configs = [
    {"alias": "no ha usado passkey", "config": {"credentials": PK, "included": "false"}},
    {"alias": "sin passkey ni código usados", "config": {"credentials": PK + "##" + RC, "included": "false"}},
]


def ra(alias, name, enabled, default=False, prio=10, provider=None, config=None):
    a = {"alias": alias, "name": name, "providerId": provider or alias, "enabled": enabled, "defaultAction": default, "priority": prio}
    if config:
        a["config"] = config
    return a


emp_required_actions = [
    ra("webauthn-register-passwordless", "Registrar passkey", True, PASSKEYS, 10),
    ra("CONFIGURE_RECOVERY_AUTHN_CODES", "Códigos de recuperación", True, PASSKEYS, 20, config={"warning_threshold": "4"}),
    ra("TERMS_AND_CONDITIONS", "Términos y condiciones", False, False, 30),
    ra("UPDATE_PROFILE", "Actualizar perfil", True, False, 40),
    ra("VERIFY_PROFILE", "Verificar perfil", True, False, 50),
    ra("delete_credential", "Eliminar credencial", True, False, 60),
    ra("update_user_locale", "Idioma del usuario", True, False, 70),
    ra("idp_link", "Vincular proveedor de identidad", True, False, 80),
    ra("VERIFY_EMAIL", "Verificar correo", False, False, 90),
    ra("UPDATE_PASSWORD", "Actualizar contraseña", False, False, 100),
    ra("CONFIGURE_TOTP", "Configurar OTP", False, False, 110),
    ra("webauthn-register", "Registrar llave de seguridad (2FA)", False, False, 120),
    ra("delete_account", "Borrar cuenta", False, False, 130),
]
ONBOARD = ["webauthn-register-passwordless", "CONFIGURE_RECOVERY_AUTHN_CODES"] if PASSKEYS else []

empleados = realm("empleados", "Empleados",
    failureFactor=5, ssoSessionIdleTimeout=28800, ssoSessionMaxLifespan=36000,
    **passkeys("optional"),
    browserFlow=BROWSER if PASSKEYS else PASSWORD_BROWSER, authenticationFlows=emp_flows, authenticatorConfig=emp_configs, requiredActions=emp_required_actions,
    roles={"realm": [rrole("admin", "Administrador de IAMagnet", realm_comp=["trabajador"]), rrole("trabajador", "Trabajador interno"),
                     rrole("user", "Usuario del realm")]},
    defaultRole=default_role("empleados"),
    clients=[web_client(desc="Acceso de empleados al área privada"), BACKEND],
    users=[
        user("alexrgteleco@gmail.com", "Alejandro", "Rodríguez García", ["admin", "default-roles-empleados"], "IAMAGNET_ADMIN_PASSWORD", "IAMagnet", "Administrador", required=ONBOARD),
        user("admin.prueba@iamagnet.es", "Prueba", "Administrador", ["admin", "default-roles-empleados"], "IAMAGNET_TEST_PASSWORD", "IAMagnet (pruebas)", "Administrador", required=ONBOARD),
        user("trabajador.prueba@iamagnet.es", "Prueba", "Trabajador", ["trabajador", "default-roles-empleados"], "IAMAGNET_TEST_PASSWORD", "IAMagnet (pruebas)", "Consultor", required=ONBOARD),
        BACKEND_SA],
    components=profile(EMP_EMAIL, "Solo cuentas de IAMagnet.", [attr("company", "Empresa", required=False, perms=RO), attr("jobTitle", "Cargo", required=False, perms=RO)], email_label="Correo de IAMagnet"),
)

# =====================================================================================
# 2. CLIENTES · contratos, facturas, proyectos y todo lo de su relación con IAMagnet
# =====================================================================================
CLI_PERMS = [
    ("relacion:ver", "Resumen de la relación con IAMagnet: contactos, acuerdos de nivel de servicio y próximos hitos"),
    ("contratos:ver", "Estado de contratos, pedidos y renovaciones"),
    ("proyectos:ver", "Proyectos, fases, hitos, entregables y actas"),
    ("documentos:ver", "Documentación entregada (diseños, informes del assessment, manuales)"),
    ("facturas:ver", "Facturas, vencimientos y estado de cobro"),
    ("servicio:ver", "Servicio en operación: incidencias, peticiones y consumo de horas"),
    ("servicio:abrir", "Abrir incidencias y peticiones"),
    ("aceptaciones:firmar", "Aceptar entregables y actas de hito"),
    ("usuarios-empresa:gestionar", "Invitar o dar de baja a usuarios de su empresa"),
]
clientes = realm("clientes", "Clientes",
    organizationsEnabled=True,
    roles={"realm": [
        rrole("cliente", "Cliente: consulta de su relación, contratos, proyectos, documentos y servicio",
              client=["relacion:ver", "contratos:ver", "proyectos:ver", "documentos:ver", "servicio:ver", "servicio:abrir"]),
        rrole("cliente-finanzas", "Cliente (finanzas): además, facturas y vencimientos", client=["facturas:ver"], realm_comp=["cliente"]),
        rrole("cliente-responsable", "Responsable del cliente: todo lo anterior, aceptación de entregables y gestión de usuarios de su empresa",
              client=["aceptaciones:firmar", "usuarios-empresa:gestionar"], realm_comp=["cliente-finanzas"]),
        rrole("user", "Usuario del realm (sin acceso hasta que IAMagnet le asigne un rol)")],
        "client": {"iamagnet-web": croles(CLI_PERMS)}},
    defaultRole=default_role("clientes"),
    clients=[web_client(perm_roles=True, desc="Portal de clientes"), BACKEND],
    organizations=[{"name": "Cliente de prueba", "alias": "cliente-prueba", "enabled": True,
                    "description": "Organización de pruebas del portal de clientes",
                    "domains": [{"name": "cliente-prueba.iamagnet.es", "verified": False}],
                    "attributes": {"contratoMarco": ["PRUEBA-0001"]},
                    "members": [{"username": "cliente.prueba@iamagnet.es", "membershipType": "UNMANAGED"}]}],
    users=[user("cliente.prueba@iamagnet.es", "Prueba", "Cliente", ["cliente-responsable", "default-roles-clientes"], "IAMAGNET_TEST_PASSWORD", "Cliente de prueba", "Responsable de identidad digital"),
           BACKEND_SA],
    components=profile(COMPANY_EMAIL_PATTERN, "Correo de tu empresa.", [JOB, COMPANY]),
)

# =====================================================================================
# 3. PROVEEDORES DE SOFTWARE · estado de la relación (partnership) y funciones de colaboración
# =====================================================================================
PRV_PERMS = [
    ("partnership:ver", "Estado de la relación con IAMagnet: nivel, acuerdos, renovaciones y siguientes pasos"),
    ("partnership:gestionar", "Actualizar datos de la empresa, contactos y aceptar acuerdos"),
    ("oportunidades:ver", "Oportunidades conjuntas y su estado"),
    ("oportunidades:registrar", "Registrar oportunidades conjuntas"),
    ("certificaciones:ver", "Certificaciones del equipo de IAMagnet en su producto"),
    ("benchmark:revisar", "Ver la ficha de su producto en el benchmark y proponer correcciones con documentación oficial"),
    ("materiales:ver", "Informe para proveedores y materiales técnicos y comerciales conjuntos"),
    ("laboratorio:ver", "Pruebas de integración de su producto en el laboratorio de IAMagnet"),
    ("escalados:abrir", "Abrir escalados técnicos de proyectos compartidos"),
]
proveedores = realm("proveedores", "Proveedores de software",
    organizationsEnabled=True, registrationAllowed=True,
    roles={"realm": [
        rrole("proveedor", "Proveedor de software: estado de la relación, oportunidades, certificaciones, benchmark, materiales y laboratorio",
              client=["partnership:ver", "oportunidades:ver", "certificaciones:ver", "benchmark:revisar", "materiales:ver", "laboratorio:ver", "escalados:abrir"]),
        rrole("proveedor-responsable", "Responsable del proveedor: además, gestiona la relación y registra oportunidades",
              client=["partnership:gestionar", "oportunidades:registrar"], realm_comp=["proveedor"]),
        rrole("user", "Usuario registrado (pendiente de alta hasta que IAMagnet le asigne un rol)")],
        "client": {"iamagnet-web": croles(PRV_PERMS)}},
    defaultRole=default_role("proveedores"),
    clients=[web_client(perm_roles=True, desc="Portal de proveedores de software"), BACKEND],
    organizations=[{"name": "Fabricante de prueba", "alias": "fabricante-prueba", "enabled": True,
                    "description": "Organización de pruebas del portal de proveedores",
                    "domains": [{"name": "fabricante-prueba.iamagnet.es", "verified": False}],
                    "attributes": {"producto": ["Producto de prueba"], "estadoRelacion": ["en evaluación"]},
                    "members": [{"username": "proveedor.prueba@iamagnet.es", "membershipType": "UNMANAGED"}]}],
    users=[user("proveedor.prueba@iamagnet.es", "Prueba", "Proveedor", ["proveedor-responsable", "default-roles-proveedores"], "IAMAGNET_TEST_PASSWORD", "Fabricante de prueba", "Responsable de alianzas",
                extra={"product": ["Producto de prueba"]}),
           user("pendiente.prueba@iamagnet.es", "Prueba", "Pendiente", ["default-roles-proveedores"], "IAMAGNET_TEST_PASSWORD", "Fabricante pendiente", "Product manager",
                extra={"product": ["Producto pendiente"]}),
           BACKEND_SA],
    components=profile(COMPANY_EMAIL_PATTERN, "Correo de tu empresa. IAMagnet revisará tu solicitud antes de darte acceso.", [
        JOB, COMPANY,
        attr("product", "Producto o solución", validations={"length": {"min": 2, "max": 120}}),
        attr("website", "Web del producto", required=False, validations={"uri": {}, "length": {"max": 200}}),
        attr("marketingConsent", "Consentimiento", required=False, validations={"options": {"options": ["si"]}}, multivalued=True,
             annotations=CONSENT["annotations"])]),
)

# =====================================================================================
# 4. MARKETING · subscriptores (área de subscriptores y formación eIDAS). La newsletter se retiró el 21-12-2026.
# =====================================================================================
MKT_PERMS = [("formacion-basica:ver", "Formación básica de conceptos eIDAS 2 y EUDI Wallet (no incluye la formación interna)")]
# Roles de los bloques de pago de la Academia eIDAS: la web los concede al validar el pago. Tienen que existir en el realm,
# porque la cuenta de servicio iamagnet-backend no tiene manage-realm y no puede crearlos.
FORMACION_ROLES = [rrole(n, "Academia eIDAS · " + t + " (se concede solo con pago validado)") for n, t in [
    ("formacion-iam-ciam", "Formación IAM/CIAM"), ("formacion-eidas-basica", "Formación eIDAS Básica"),
    ("formacion-eidas-extendida", "Formación eIDAS Extendida"), ("formacion-integracion-ciam", "Integración eIDAS con los canales digitales y el CIAM")]]
marketing = realm("marketing", "Subscriptores y formación eIDAS",
    loginTheme="iamagnet-subscriptores",   # pantallas propias (themes/); en un realm ya creado se elige en Realm settings → Themes
    registrationAllowed=True, rememberMe=True, ssoSessionIdleTimeout=86400, ssoSessionMaxLifespan=2592000,
    ssoSessionIdleTimeoutRememberMe=2592000, ssoSessionMaxLifespanRememberMe=2592000,
    roles={"realm": [rrole("suscriptor", "Subscriptor con acceso a la formación básica de eIDAS", client=["formacion-basica:ver"]),
                     rrole("user", "Usuario del realm")] + FORMACION_ROLES,
           "client": {"iamagnet-web": croles(MKT_PERMS)}},
    defaultRole=default_role("marketing", extra_realm=["suscriptor"]),
    clients=[web_client(perm_roles=True, desc="Área de subscriptores y formación básica de eIDAS"), BACKEND],
    users=[user("suscriptor.prueba@iamagnet.es", "Prueba", "Suscriptor", ["default-roles-marketing"], "IAMAGNET_TEST_PASSWORD", "Empresa de prueba", "Responsable de transformación digital",
                extra={"interests": ["banca"]}),
           BACKEND_SA],
    # 22-12-2026 (decisión suya): cualquier correo, también gratuito o personal; el alta la sigue revisando IAMagnet.
    components=profile(None, "Cualquier correo electrónico. También puedes entrar con tu cuenta de Google.", email_label="Correo electrónico", extra=[
        JOB, COMPANY,
        attr("interests", "Sector", required=False, multivalued=True,
             validations={"options": {"options": ["banca", "seguros", "telecomunicaciones", "energia", "salud", "comercio", "transporte", "otro"]}},
             annotations={"inputType": "multiselect", "inputOptionLabels": {"banca": "Banca", "seguros": "Seguros", "telecomunicaciones": "Telecomunicaciones",
                          "energia": "Energía", "salud": "Salud", "comercio": "Comercio", "transporte": "Transporte", "otro": "Otro"}})]),
)


# =====================================================================================
# 5. APLICACIONES (catálogo compartido con la web): un cliente OIDC por app, roles de cliente para
#    segregar tareas y grupos /Aplicaciones/<app>/<rol>. La consola de cuenta de Keycloak muestra a
#    cada usuario sus grupos (= aplicaciones y roles) en «Grupos».
# =====================================================================================
# Catálogo: única fuente en iamagnet-demo/suite/catalog.json (tools/sync_catalog.py lo copia y guarda su huella)
import hashlib
_cat_bytes = open(os.path.join(HERE, "catalog.json"), "rb").read()
CATALOG_SHA = hashlib.sha256(_cat_bytes).hexdigest()
if open(os.path.join(HERE, "catalog.sha256")).read().strip() != CATALOG_SHA:
    raise SystemExit("tools/catalog.json no coincide con tools/catalog.sha256: ejecuta tools/sync_catalog.py")
_src = os.path.join(HERE, "..", "..", "iamagnet-demo", "suite", "catalog.json")
if os.path.exists(_src) and hashlib.sha256(open(_src, "rb").read()).hexdigest() != CATALOG_SHA:
    raise SystemExit("El catálogo de iamagnet-demo ha cambiado: ejecuta tools/sync_catalog.py antes de generar los realms")
CATALOG = json.loads(_cat_bytes)["apps"]
TOTAL = "Acceso total"
PORTAL_PERMS_FROM = {"clientes": "portal-clientes", "proveedores": "portal-proveedores", "marketing": "formacion-eidas"}
PORTAL_REALM_ROLE = {("clientes", "Consulta"): "cliente", ("clientes", "Finanzas"): "cliente-finanzas", ("clientes", "Responsable"): "cliente-responsable",
                     ("proveedores", "Proveedor"): "proveedor", ("proveedores", "Responsable"): "proveedor-responsable", ("marketing", "Suscriptor"): "suscriptor"}


def app_client(a):
    base = WEB + "/apps/" + a["id"]
    return {"clientId": a["client"], "name": a["name"], "description": a["desc"], "enabled": True, "publicClient": True, "protocol": "openid-connect",
            "standardFlowEnabled": True, "implicitFlowEnabled": False, "directAccessGrantsEnabled": False, "serviceAccountsEnabled": False,
            "frontchannelLogout": True, "consentRequired": False, "rootUrl": WEB, "baseUrl": "/apps/" + a["id"] + "/",
            "alwaysDisplayInConsole": a["id"] in ("lanzador", "portal-clientes", "portal-proveedores", "formacion-eidas"),
            "redirectUris": [base + "/callback", LOCAL + "/apps/" + a["id"] + "/callback"], "webOrigins": [WEB, LOCAL],
            # M10: cada cliente solo pone en sus tokens sus propios roles (sin fullScope); el lanzador, los de todas las apps
            "fullScopeAllowed": False,
            "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": WEB + "/*##" + LOCAL + "/*", "iamagnet.catalogo": CATALOG_SHA},
            "protocolMappers": ([
                # M5: organización con su id (reclamación «organizacion»), para aislar cada portal por id y no solo por alias
                {"name": "organizacion", "protocol": "openid-connect", "protocolMapper": "oidc-organization-membership-mapper",
                 "config": {"claim.name": "organizacion", "multivalued": "true", "jsonType.label": "JSON", "addOrganizationId": "true", "addOrganizationAttributes": "false",
                            "id.token.claim": "true", "access.token.claim": "true", "userinfo.token.claim": "true", "introspection.token.claim": "true"}}] if a["realm"] in ("clientes", "proveedores") else []) + [
                {"name": "roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-realm-role-mapper",
                 "config": {"claim.name": "roles", "multivalued": "true", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "true", "userinfo.token.claim": "true"}},
                *[{"name": "roles " + x["id"], "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper",
                   "config": {"usermodel.clientRoleMapping.clientId": x["client"], "claim.name": ("apps." + x["id"].replace("-", "_")) if a["id"] == "lanzador" else "app_roles",
                              "multivalued": "true", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "false", "userinfo.token.claim": "true"}}
                  for x in (CATALOG if a["id"] == "lanzador" else [a]) if x["realm"] == a["realm"] and x["roles"]],
                {"name": "company", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-attribute-mapper",
                 "config": {"user.attribute": "company", "claim.name": "company", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "false", "userinfo.token.claim": "true"}}]}


def add_apps(r, members):
    """members: {username: [rutas de grupo]}"""
    name = r["realm"]
    apps = [a for a in CATALOG if a["realm"] == name]
    # los permisos de los portales pasan del cliente iamagnet-web al cliente de su app
    pc = PORTAL_PERMS_FROM.get(name)
    if pc and "iamagnet-web" in r["roles"].get("client", {}):
        r["roles"]["client"][pc] = r["roles"]["client"].pop("iamagnet-web")
        for role in r["roles"]["realm"] + [r["defaultRole"]]:
            cl = role.get("composites", {}).get("client")
            if cl and "iamagnet-web" in cl:
                cl[pc] = cl.pop("iamagnet-web")
        for c in r["clients"]:
            if c["clientId"] == "iamagnet-web":
                c["protocolMappers"] = [m for m in c["protocolMappers"] if m["name"] != "permisos"]
    r["roles"].setdefault("client", {})
    sub = []
    for a in apps:
        r["clients"].append(app_client(a))
        if a["roles"]:
            existing = {x["name"] for x in r["roles"]["client"].get(a["client"], [])}
            r["roles"]["client"].setdefault(a["client"], []).extend(
                {"name": k, "description": v, "clientRole": True} for k, v in a["roles"].items() if k not in existing)
        if not a["roles"]:
            continue
        groups = a.get("groups") or {v: [k] for k, v in a["roles"].items()}
        g = {"name": a["name"], "attributes": {"aplicacion": [a["id"]], "url": [WEB + "/apps/" + a["id"] + "/"]}, "subGroups": []}
        for label, roles in groups.items():
            sg = {"name": label, "clientRoles": {a["client"]: roles}, "subGroups": []}
            rr = PORTAL_REALM_ROLE.get((name, label))
            if rr:
                sg["realmRoles"] = [rr]
            g["subGroups"].append(sg)
        g["subGroups"].append({"name": TOTAL, "clientRoles": {a["client"]: list(a["roles"])}, "subGroups": [],
                               "attributes": {"nota": ["Acceso completo del administrador (excepción a la segregación de tareas)"]}})
        sub.append(g)
    r["groups"] = [{"name": "Aplicaciones", "subGroups": sub}]
    # el lanzador muestra los roles de todas las apps: su ámbito incluye los roles de cliente de cada una
    if any(a["id"] == "lanzador" for a in apps):
        csm = r.setdefault("clientScopeMappings", {})
        for a in apps:
            if a["roles"] and a["id"] != "lanzador":
                csm.setdefault(a["client"], []).append({"client": "app-lanzador", "roles": list(a["roles"])})
    # M12: eventos de usuario y de administración para el puente de señales (CAEP) de la web; se guardan 7 días
    if name in ("empleados", "clientes", "proveedores"):
        r.update({"eventsEnabled": True, "eventsExpiration": 604800, "adminEventsEnabled": True, "adminEventsDetailsEnabled": True,
                  "enabledEventTypes": ["UPDATE_PASSWORD", "UPDATE_CREDENTIAL", "REMOVE_CREDENTIAL", "REMOVE_TOTP", "LOGOUT", "DELETE_ACCOUNT", "LOGIN_ERROR"]})
        r.setdefault("attributes", {})["adminEventsExpiration"] = "604800"
    for u in r["users"]:
        if u["username"] in members:
            u["groups"] = members[u["username"]]


def gp(app_id, label):
    a = next(x for x in CATALOG if x["id"] == app_id)
    return "/Aplicaciones/" + a["name"] + "/" + (label if label == TOTAL or a.get("groups") else a["roles"][label])


INTERNAL = [a["id"] for a in CATALOG if a["realm"] == "empleados" and a["roles"]]
ALL_INTERNAL = [gp(i, TOTAL) for i in INTERNAL]
ONB = ONBOARD


def tu(email, first, last, job, groups):
    return user(email, first, last, ["trabajador", "default-roles-empleados"], "IAMAGNET_TEST_PASSWORD", "IAMagnet (pruebas)", job, required=ONB) | {"groups": groups}


# usuarios de prueba por rol (cada uno con roles compatibles entre sí)
empleados["users"][-1:-1] = [
    tu("comercial.prueba@iamagnet.es", "Prueba", "Comercial", "Comercial", [gp("crm", "comercial"), gp("proyectos", "consulta"), gp("finanzas", "solicitante"), gp("personas", "empleado"), gp("colaboracion", "editor"), gp("seguridad", "solicitante"), gp("direccion", "marketing"), gp("academia", "formacion:aprender")]),
    tu("aprobador.prueba@iamagnet.es", "Prueba", "Aprobador", "Director de operaciones", [gp("crm", "aprobador-ofertas"), gp("proyectos", "aprobador-cambios"), gp("finanzas", "aprobador"), gp("personas", "responsable"), gp("colaboracion", "publicador"), gp("gobierno", "aprobador-accesos"), gp("plataforma", "aprobador-release"), gp("direccion", "aprobador-contenidos"), gp("direccion", "direccion"), gp("academia", "cursos:gestionar")]),
    tu("jefeproyecto.prueba@iamagnet.es", "Prueba", "Jefe de proyecto", "Jefe de proyecto", [gp("proyectos", "jefe-proyecto"), gp("crm", "preventa"), gp("servicio", "coordinador"), gp("finanzas", "solicitante"), gp("personas", "responsable"), gp("seguridad", "solicitante"), gp("academia", "formacion:aprender")]),
    tu("consultor.prueba@iamagnet.es", "Prueba", "Consultor", "Consultor IAM", [gp("proyectos", "consultor"), gp("servicio", "agente"), gp("finanzas", "solicitante"), gp("personas", "empleado"), gp("colaboracion", "editor"), gp("plataforma", "desarrollador"), gp("seguridad", "solicitante"), gp("academia", "formacion:aprender")]),
    tu("finanzas.prueba@iamagnet.es", "Prueba", "Finanzas", "Administración", [gp("finanzas", "facturacion"), gp("finanzas", "contabilidad"), gp("personas", "empleado")]),
    tu("tesoreria.prueba@iamagnet.es", "Prueba", "Tesorería", "Tesorería", [gp("finanzas", "tesoreria"), gp("personas", "empleado")]),
    tu("rrhh.prueba@iamagnet.es", "Prueba", "RR. HH.", "Personas", [gp("personas", "rrhh"), gp("cumplimiento", "dpd")]),
    tu("seguridad.prueba@iamagnet.es", "Prueba", "Seguridad", "Administrador IAM", [gp("gobierno", "administrador-iam"), gp("seguridad", "operaciones-seguridad"), gp("plataforma", "operador-laboratorio"), gp("cumplimiento", "propietario-control"), gp("servicio", "gestor-servicio")]),
    tu("auditor.prueba@iamagnet.es", "Prueba", "Auditor", "Auditor interno", [gp("monitor", "auditor"), gp("seguridad", "auditor"), gp("cumplimiento", "auditor"), gp("gobierno", "revisor-accesos"), gp("finanzas", "consulta"), gp("proyectos", "consulta"), gp("academia", "estadisticas:ver")]),
    tu("conflicto.prueba@iamagnet.es", "Prueba", "Conflicto SoD", "Caso de prueba de segregación", [gp("finanzas", "facturacion"), gp("finanzas", "aprobador")]),
]
add_apps(empleados, {"alexrgteleco@gmail.com": ALL_INTERNAL, "admin.prueba@iamagnet.es": ALL_INTERNAL,
                     "trabajador.prueba@iamagnet.es": [gp("proyectos", "consultor"), gp("personas", "empleado"), gp("finanzas", "solicitante"), gp("colaboracion", "editor"), gp("academia", "formacion:aprender")]})


def admin_in(r, apps_ids, org=None):
    u = user("alexrgteleco@gmail.com", "Alejandro", "Rodríguez García", ["default-roles-" + r["realm"]], "IAMAGNET_ADMIN_PASSWORD", "IAMagnet", "Administrador")
    r["users"].insert(0, u)
    return {"alexrgteleco@gmail.com": [gp(i, TOTAL) for i in apps_ids]}


m = admin_in(clientes, ["portal-clientes", "academia-clientes"]); m["cliente.prueba@iamagnet.es"] = [gp("portal-clientes", "Responsable"), gp("academia-clientes", "Alumno")]
add_apps(clientes, m)
for u in clientes["users"]:
    if u["username"] == "cliente.prueba@iamagnet.es":
        u["realmRoles"] = ["default-roles-clientes"]
m = admin_in(proveedores, ["portal-proveedores"]); m["proveedor.prueba@iamagnet.es"] = [gp("portal-proveedores", "Responsable")]
add_apps(proveedores, m)
for u in proveedores["users"]:
    if u["username"] == "proveedor.prueba@iamagnet.es":
        u["realmRoles"] = ["default-roles-proveedores"]
m = admin_in(marketing, ["formacion-eidas"]); m["suscriptor.prueba@iamagnet.es"] = [gp("formacion-eidas", "Suscriptor")]
add_apps(marketing, m)
marketing["defaultGroups"] = [gp("formacion-eidas", "Suscriptor")]
# Login social con Google (22-12-2026, petición suya): cualquier cuenta de Google se registra y entra como subscriptor.
# Credenciales del cliente OAuth de Google en las variables GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET del servicio (nunca aquí).
# Primer acceso con el flujo «first broker login»: «Review Profile» (solo si falta algo) pide la empresa, que es obligatoria,
# y deja completar cargo y sector. Si ya hay una cuenta con ese correo, Keycloak pide confirmar la vinculación y la
# contraseña de esa cuenta (no hay SMTP para verificar por correo): nadie se apropia de una cuenta solo con Google.
marketing["identityProviders"] = [{
    # Aplazado hasta el 7-1-2027 (sin cliente OAuth todavía): desactivado, para que una reimportación no muestre un botón roto.
    "alias": "google", "displayName": "Google", "providerId": "google", "enabled": False, "trustEmail": True,
    "storeToken": False, "addReadTokenRoleOnCreate": False, "authenticateByDefault": False, "linkOnly": False, "hideOnLogin": False,
    "firstBrokerLoginFlowAlias": "first broker login",
    "config": {"clientId": "${GOOGLE_CLIENT_ID}", "clientSecret": "${GOOGLE_CLIENT_SECRET}", "defaultScope": "openid profile email",
               "syncMode": "IMPORT", "guiOrder": "1", "hideOnLoginPage": "false"}}]
marketing["defaultRole"]["composites"]["realm"] = [x for x in marketing["defaultRole"]["composites"]["realm"] if x != "suscriptor"]
marketing["defaultRole"]["composites"].pop("client", None)

# =====================================================================================
# 6. SIN DATOS DE PRUEBA NI DE SIMULACIÓN (12-12-2026): cada realm solo tiene al administrador (acceso total) y la cuenta
#    de servicio del backend. Las personas, clientes y proveedores reales se dan de alta desde la web o la consola.
#    Ids fijos (uuid5) para que el administrador conserve su id en los realms de portales.
# =====================================================================================
import uuid
def fixed_id(key): return str(uuid.uuid5(uuid.NAMESPACE_URL, "iamagnet-sim:" + key))
SA_E = next(u for u in empleados["users"] if u.get("serviceAccountClientId"))
# la app Gobierno de identidades da de alta las identidades agénticas como clientes confidenciales: el backend del realm
# empleados también gestiona clientes
SA_E = SA_E | {"clientRoles": {"realm-management": SA_E["clientRoles"]["realm-management"] + ["view-clients", "manage-clients", "view-events"]}}
ADMIN_E = next(u for u in empleados["users"] if u["username"] == "alexrgteleco@gmail.com")
empleados["users"] = [ADMIN_E, SA_E]
# VPN corporativa: solo el grupo VPNUsers puede conectarse; el administrador está dentro para no perder el acceso.
# Cliente público iamagnet-vpn (PKCE, redirección a 127.0.0.1:8891) con los grupos en el token de acceso.
# Para los realms ya creados lo prepara la web al arrancar (iamagnet-demo/vpn-setup.js), con la misma definición.
empleados["groups"].append({"name": "VPNUsers", "path": "/VPNUsers", "attributes": {"descripcion": ["Personas con acceso a la VPN corporativa de IAMagnet"]}, "subGroups": []})
ADMIN_E["groups"] = ADMIN_E["groups"] + ["/VPNUsers"]
empleados["clients"].append(json.loads('{"clientId": "iamagnet-vpn", "name": "IAMagnet VPN", "description": "Cliente de la VPN corporativa (Windows)", "enabled": true, "publicClient": true, "protocol": "openid-connect", "standardFlowEnabled": true, "implicitFlowEnabled": false, "directAccessGrantsEnabled": false, "serviceAccountsEnabled": false, "frontchannelLogout": false, "fullScopeAllowed": false, "redirectUris": ["http://127.0.0.1:8891/callback"], "webOrigins": [], "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": "http://127.0.0.1:8891/*"}, "protocolMappers": [{"name": "grupos", "protocol": "openid-connect", "protocolMapper": "oidc-group-membership-mapper", "consentRequired": false, "config": {"full.path": "false", "claim.name": "groups", "access.token.claim": "true", "id.token.claim": "false", "userinfo.token.claim": "true", "introspection.token.claim": "true"}}]}'))
for r, key in ((clientes, "clientes"), (proveedores, "proveedores")):
    sa = next(u for u in r["users"] if u.get("serviceAccountClientId"))
    # deriva del catálogo (M8) y puente de señales (M12): el backend del portal lee clientes y eventos
    sa = sa | {"clientRoles": {"realm-management": sorted(set(sa["clientRoles"].get("realm-management", []) + ["view-clients", "view-events"]))}}
    admin = next(u for u in r["users"] if u["username"] == "alexrgteleco@gmail.com")
    admin["id"] = fixed_id("alexrgteleco@gmail.com#" + key)
    r["users"] = [admin, sa]
    r["organizations"] = []
sa = next(u for u in marketing["users"] if u.get("serviceAccountClientId"))
admin = next(u for u in marketing["users"] if u["username"] == "alexrgteleco@gmail.com")
admin["id"] = fixed_id("alexrgteleco@gmail.com#marketing")
marketing["users"] = [admin, sa]

OUT = os.environ.get("OUT_DIR", IMPORT)
os.makedirs(OUT, exist_ok=True)
for r in (empleados, clientes, proveedores, marketing):
    p = os.path.join(OUT, f"{r['realm']}-realm.json")
    with open(p, "w") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("escrito", os.path.relpath(p))
