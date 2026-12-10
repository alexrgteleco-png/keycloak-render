#!/usr/bin/env python3
"""Genera import/clinica-realm.json: realm del prototipo «eIDAS 2 para pymes» (clínica de fisioterapia).

- Pacientes: se dan de alta SOLO con la EUDI Wallet (proveedor de identidad «eudi-wallet», servido por
  https://iamagnet-demo.onrender.com/eudi-idp) y entran SOLO con passkey. Nunca tienen contraseña.
  El servicio de onboarding crea al paciente con los datos del PID, sin rol, con la acción obligatoria
  «Registrar passkey». La web de la clínica le asigna ClinicaEnduser cuando comprueba que ya tiene passkey.
- Administración: usuario ClinicaAdmin con el rol ClinicaAdmin (contraseña inicial de IAMAGNET_ADMIN_PASSWORD;
  en cuanto registre una passkey, la contraseña deja de aceptarse).
Ningún secreto en el repositorio: los servicios se autentican con private_key_jwt (JWKS publicados por cada servicio).
Uso: python3 tools/gen_clinica_realm.py
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "import", "clinica-realm.json")

KC = "https://keycloak-8s55.onrender.com/realms/clinica"
WEB = "https://clinica-fisio-demo.onrender.com"
IDP = "https://iamagnet-demo.onrender.com"
LOCAL = "http://localhost:8090"
APP_REDIRECT = "es.iamagnet.clinica:/oauth2redirect"
APP_LOGOUT = "es.iamagnet.clinica:/logout"
PK = "webauthn-passwordless"

RW = {"view": ["admin", "user"], "edit": ["admin", "user"]}
RO = {"view": ["admin", "user"], "edit": ["admin"]}


def attr(name, label, validations=None, perms=RW, required_for=None, annotations=None):
    a = {"name": name, "displayName": label, "validations": validations or {}, "permissions": perms, "multivalued": False}
    if required_for:
        a["required"] = {"roles": required_for}
    if annotations:
        a["annotations"] = annotations
    return a


# Perfil de usuario: el correo es opcional (el PID no lo trae) y los datos de identidad solo los cambia la clínica.
# Los atributos del PID (birthdate, nationalities, emisor…) y las citas son atributos no gestionados que solo ve el administrador.
PROFILE = {
    "unmanagedAttributePolicy": "ADMIN_EDIT",
    "attributes": [
        attr("username", "Usuario", {"length": {"min": 3, "max": 255}, "username-prohibited-characters": {}, "up-username-not-idn-homograph": {}}, perms=RO),
        attr("email", "Correo electrónico", {"email": {}, "length": {"max": 254}}, annotations={"inputType": "html5-email"}),
        attr("firstName", "Nombre", {"length": {"max": 120}, "person-name-prohibited-characters": {}}, perms=RO, required_for=["admin"]),
        attr("lastName", "Apellidos", {"length": {"max": 120}, "person-name-prohibited-characters": {}}, perms=RO, required_for=["admin"]),
    ],
    "groups": [],
}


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


BROWSER = "clinica navegador"
NO_PREVIA = "clinica sin alta previa"
FLOWS = [
    flow(BROWSER, "Sesión existente, alta con EUDI Wallet (kc_idp_hint=eudi-wallet) o passkey. La contraseña solo existe para el administrador mientras no tenga passkey.", [
        ex("auth-cookie", "ALTERNATIVE", 10),
        ex("identity-provider-redirector", "ALTERNATIVE", 20),
        ex(None, "ALTERNATIVE", 30, flow="clinica formularios"),
    ], top=True),
    flow("clinica formularios", "Usuario con autocompletado de passkeys y botón «Iniciar sesión con passkey»", [
        ex("auth-username-form", "REQUIRED", 10),
        ex(None, "CONDITIONAL", 20, flow="clinica si no usó passkey"),
    ]),
    flow("clinica si no usó passkey", "Solo si el usuario escribió su nombre de usuario en lugar de elegir una passkey", [
        ex("conditional-credential", "REQUIRED", 10, config="clinica no ha usado passkey"),
        ex(None, "CONDITIONAL", 20, flow="clinica cuenta con passkey"),
        ex(None, "CONDITIONAL", 30, flow="clinica sin passkey"),
    ]),
    flow("clinica cuenta con passkey", "La cuenta tiene passkey: se pide la passkey, nunca la contraseña", [
        ex("conditional-user-configured", "REQUIRED", 10),
        ex("webauthn-authenticator-passwordless", "REQUIRED", 20),
    ]),
    flow("clinica sin passkey", "Cuenta sin passkey (solo el administrador antes de registrarla): contraseña", [
        ex("conditional-credential", "REQUIRED", 10, config="clinica sigue sin passkey"),
        ex("auth-password-form", "REQUIRED", 20),
    ]),
    # Primer acceso desde la wallet sin que el servicio de onboarding haya creado y vinculado al paciente: se deniega.
    # Así ningún usuario entra al realm sin pasar por la verificación del PID hecha por el onboarding.
    flow(NO_PREVIA, "Deniega el acceso por la EUDI Wallet si el paciente no fue creado por el servicio de onboarding", [
        ex("deny-access-authenticator", "REQUIRED", 10),
    ], top=True),
]
CONFIGS = [
    {"alias": "clinica no ha usado passkey", "config": {"credentials": PK, "included": "false"}},
    {"alias": "clinica sigue sin passkey", "config": {"credentials": PK, "included": "false"}},
]


def ra(alias, name, enabled, default=False, prio=10):
    return {"alias": alias, "name": name, "providerId": alias, "enabled": enabled, "defaultAction": default, "priority": prio, "config": {}}


REQUIRED_ACTIONS = [
    ra("webauthn-register-passwordless", "Registrar passkey", True, False, 10),
    ra("UPDATE_PROFILE", "Actualizar perfil", True, False, 20),
    ra("VERIFY_PROFILE", "Verificar perfil", False, False, 30),
    ra("delete_credential", "Eliminar credencial", True, False, 40),
    ra("update_user_locale", "Idioma del usuario", True, False, 50),
    ra("idp_link", "Vincular proveedor de identidad", True, False, 60),
    ra("UPDATE_PASSWORD", "Actualizar contraseña", True, False, 70),
    ra("VERIFY_EMAIL", "Verificar correo", False, False, 80),
    ra("CONFIGURE_TOTP", "Configurar OTP", False, False, 90),
    ra("webauthn-register", "Registrar llave de seguridad (2FA)", False, False, 100),
    ra("CONFIGURE_RECOVERY_AUTHN_CODES", "Códigos de recuperación", False, False, 110),
    ra("TERMS_AND_CONDITIONS", "Términos y condiciones", False, False, 120),
    ra("delete_account", "Borrar cuenta", False, False, 130),
]

ROLES_MAPPER = {"name": "roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-realm-role-mapper",
                "config": {"claim.name": "roles", "multivalued": "true", "jsonType.label": "String", "id.token.claim": "true", "access.token.claim": "true", "userinfo.token.claim": "true"}}


def public_client(client_id, name, desc, redirects, origins, logout):
    return {"clientId": client_id, "name": name, "description": desc, "enabled": True, "publicClient": True, "protocol": "openid-connect",
            "standardFlowEnabled": True, "implicitFlowEnabled": False, "directAccessGrantsEnabled": False, "serviceAccountsEnabled": False,
            "frontchannelLogout": True, "consentRequired": False, "redirectUris": redirects, "webOrigins": origins,
            "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": "##".join(logout)},
            "protocolMappers": [ROLES_MAPPER]}


def jwt_client(client_id, name, jwks_url):
    return {"clientId": client_id, "name": name, "enabled": True, "publicClient": False, "clientAuthenticatorType": "client-jwt",
            "standardFlowEnabled": False, "implicitFlowEnabled": False, "directAccessGrantsEnabled": False, "serviceAccountsEnabled": True,
            "protocol": "openid-connect", "attributes": {"use.jwks.url": "true", "jwks.url": jwks_url, "token.endpoint.auth.signing.alg": "RS256"}}


def sa(client_id, roles):
    return {"username": "service-account-" + client_id, "enabled": True, "serviceAccountClientId": client_id, "clientRoles": {"realm-management": roles}}


IDP_CFG = {
    "issuer": IDP + "/eudi-idp",
    "authorizationUrl": IDP + "/eudi-idp/authorize",
    "tokenUrl": IDP + "/eudi-idp/token",
    "jwksUrl": IDP + "/.well-known/jwks.json",
    "useJwksUrl": "true", "validateSignature": "true",
    "clientId": "keycloak-clinica",
    # Keycloak se autentica ante el IdP con una aserción firmada con las claves del realm: sin secreto compartido
    "clientAuthMethod": "private_key_jwt", "clientAssertionSigningAlg": "RS256",
    "pkceEnabled": "true", "pkceMethod": "S256",
    "defaultScope": "openid", "disableUserInfo": "true", "syncMode": "IMPORT",
    "backchannelSupported": "false", "loginHint": "false", "uiLocales": "false", "guiOrder": "1",
    "hideOnLoginPage": "false",
    # La app añade origen=app: el IdP indica a la wallet que devuelva al usuario a la app al terminar
    "forwardParameters": "origen",
}

realm = {
    "realm": "clinica", "enabled": True,
    "displayName": "Clínica de Fisioterapia · demo IAMagnet",
    "displayNameHtml": ('<span style="font-weight:800">Clínica de Fisioterapia</span><br>'
                        '<span style="font-size:.5em;font-weight:600">demo eIDAS 2 de <span style="color:#d7262e">IAM</span>agnet</span>'),
    "registrationAllowed": False, "registrationEmailAsUsername": False, "loginWithEmailAllowed": True, "duplicateEmailsAllowed": False,
    "verifyEmail": False, "resetPasswordAllowed": False, "rememberMe": False, "editUsernameAllowed": False,
    "bruteForceProtected": True, "failureFactor": 10, "permanentLockout": False, "maxFailureWaitSeconds": 900, "waitIncrementSeconds": 60,
    "passwordPolicy": "length(8) and notUsername",
    "internationalizationEnabled": True, "supportedLocales": ["es", "en"], "defaultLocale": "es", "sslRequired": "external",
    "accessTokenLifespan": 300, "ssoSessionIdleTimeout": 7200, "ssoSessionMaxLifespan": 36000,
    "revokeRefreshToken": True, "refreshTokenMaxReuse": 0,
    # Passkeys: credencial descubrible, verificación del usuario obligatoria, autocompletado (conditional UI)
    "webAuthnPolicyPasswordlessRpEntityName": "Clínica Fisio (demo IAMagnet)", "webAuthnPolicyPasswordlessSignatureAlgorithms": ["ES256", "RS256"],
    "webAuthnPolicyPasswordlessRpId": "", "webAuthnPolicyPasswordlessAttestationConveyancePreference": "none",
    "webAuthnPolicyPasswordlessAuthenticatorAttachment": "not specified", "webAuthnPolicyPasswordlessRequireResidentKey": "Yes",
    "webAuthnPolicyPasswordlessUserVerificationRequirement": "required", "webAuthnPolicyPasswordlessCreateTimeout": 0,
    "webAuthnPolicyPasswordlessAvoidSameAuthenticatorRegister": True, "webAuthnPolicyPasswordlessAcceptableAaguids": [],
    "webAuthnPolicyPasswordlessExtraOrigins": [], "webAuthnPolicyPasswordlessPasskeysEnabled": True,
    "webAuthnPolicyPasswordlessMediation": "conditional",
    "browserFlow": BROWSER, "authenticationFlows": FLOWS, "authenticatorConfig": CONFIGS, "requiredActions": REQUIRED_ACTIONS,
    "roles": {"realm": [
        {"name": "ClinicaAdmin", "description": "Administración de la clínica: única persona que entra en la web de gestión de citas"},
        {"name": "ClinicaEnduser", "description": "Paciente con alta completa (PID de la EUDI Wallet verificado y passkey registrada)"},
        {"name": "user", "description": "Usuario del realm"},
    ]},
    "defaultRole": {"name": "default-roles-clinica", "composite": True, "composites": {"realm": ["user", "offline_access", "uma_authorization"]}},
    "clients": [
        public_client("clinica-web", "Gestión de citas de la clínica", "Web de administración (solo rol ClinicaAdmin)",
                      [WEB + "/auth/callback", LOCAL + "/auth/callback"], [WEB, LOCAL], [WEB + "/*", LOCAL + "/*"]),
        public_client("clinica-app", "App de pacientes (Android)", "Pedir y gestionar citas; alta con EUDI Wallet y acceso con passkey",
                      [APP_REDIRECT], [], [APP_LOGOUT]),
        jwt_client("clinica-backend", "Backend de la web de la clínica (pacientes y citas)", WEB + "/api/backend/jwks"),
        jwt_client("clinica-onboarding", "Onboarding de pacientes con EUDI Wallet (IAMagnet)", IDP + "/eudi-idp/backend/jwks"),
    ],
    "users": [
        {"username": "clinicaadmin", "email": "clinicaadmin@iamagnet.es", "emailVerified": True, "enabled": True,
         "firstName": "Administración", "lastName": "Clínica",
         "credentials": [{"type": "password", "value": "${IAMAGNET_ADMIN_PASSWORD}", "temporary": False}],
         "realmRoles": ["ClinicaAdmin", "default-roles-clinica"]},
        sa("clinica-backend", ["view-users", "query-users", "manage-users", "view-realm"]),
        sa("clinica-onboarding", ["view-users", "query-users", "manage-users"]),
    ],
    "identityProviders": [{
        "alias": "eudi-wallet", "displayName": "Registrarme con mi EUDI Wallet", "providerId": "oidc", "enabled": True,
        "trustEmail": False, "storeToken": False, "addReadTokenRoleOnCreate": False, "linkOnly": False, "hideOnLogin": False,
        "firstBrokerLoginFlowAlias": NO_PREVIA, "config": IDP_CFG,
    }],
    "components": {"org.keycloak.userprofile.UserProfileProvider": [{"providerId": "declarative-user-profile", "subComponents": {},
                   "config": {"kc.user.profile.config": [json.dumps(PROFILE, ensure_ascii=False)]}}]},
}

with open(OUT, "w") as f:
    json.dump(realm, f, ensure_ascii=False, indent=1)
    f.write("\n")
print("escrito", os.path.relpath(OUT))
