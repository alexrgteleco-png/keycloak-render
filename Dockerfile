# Keycloak para Render.com — ajustado para el plan Free (512 MB RAM, 0.1 CPU)

# Fase 1: build optimizado
FROM quay.io/keycloak/keycloak:26.7.2 AS builder

ENV KC_DB=postgres
ENV KC_HEALTH_ENABLED=true
ENV KC_METRICS_ENABLED=false
# Una sola instancia: caché local, sin clúster (ahorra memoria y el arranque de JGroups/Infinispan distribuido)
ENV KC_CACHE=local

WORKDIR /opt/keycloak
RUN /opt/keycloak/bin/kc.sh build

# Fase 1b: guardia VPN (consola de administración y realm master solo a través de la VPN de IAMagnet)
FROM golang:1.24-alpine AS guard
WORKDIR /src
COPY guard/ ./
RUN CGO_ENABLED=0 go test ./... && CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /vpn-guard .

# Fase 2: imagen final
FROM quay.io/keycloak/keycloak:26.7.2
COPY --from=builder /opt/keycloak/ /opt/keycloak/
COPY --from=guard /vpn-guard /opt/keycloak/bin/vpn-guard

# Render termina el TLS en su proxy y reenvía HTTP al contenedor
ENV KC_DB=postgres
ENV KC_HTTP_ENABLED=true
# Keycloak escucha solo en local (8081); el puerto público 8080 es de la guardia VPN, que reenvía a Keycloak.
# Emergencia: VPN_GUARD=off en Render deja pasar la consola sin VPN.
# Excepción temporal: hasta esta hora el inicio de sesión de empleados funciona sin VPN (la consola y master siguen con VPN);
# la web solo deja pasar sin VPN al administrador (VPN_EXEMPT_USERS). Para cerrarla antes, borra o adelanta la línea.
ENV VPN_EMPLEADOS_SIN_VPN_HASTA=2026-12-16T20:45:00+01:00
ENV KC_HTTP_HOST=127.0.0.1
ENV KC_HTTP_PORT=8081
ENV KC_PROXY_HEADERS=xforwarded

# --- Ahorro de memoria ---
# JVM: heap limitado, sin compilador C2, pilas y caché de código pequeñas
ENV JAVA_OPTS_KC_HEAP="-XX:MaxRAMPercentage=45 -XX:InitialRAMPercentage=25 -XX:MaxMetaspaceSize=200m -XX:ReservedCodeCacheSize=48m -Xss512k -XX:TieredStopAtLevel=1 -XX:+ExitOnOutOfMemoryError"
# Memoria nativa: menos arenas de malloc (glibc reserva mucha memoria por hilo)
ENV MALLOC_ARENA_MAX=2
# Pool de conexiones a la base de datos pequeño (la Postgres free admite pocas conexiones)
ENV KC_DB_POOL_INITIAL_SIZE=1
ENV KC_DB_POOL_MIN_SIZE=1
ENV KC_DB_POOL_MAX_SIZE=5
# Menos hilos HTTP de trabajo
ENV KC_HTTP_POOL_MAX_THREADS=16
# Cachés en memoria más pequeñas (por defecto 10000 entradas cada una)
ENV KC_CACHE_EMBEDDED_REALMS_MAX_COUNT=500
ENV KC_CACHE_EMBEDDED_USERS_MAX_COUNT=1000
ENV KC_CACHE_EMBEDDED_AUTHORIZATION_MAX_COUNT=500
ENV KC_CACHE_EMBEDDED_KEYS_MAX_COUNT=200

# Realm «iamagnet» (web de IAMagnet): se importa al arrancar solo si aún no existe.
# La contraseña inicial del administrador llega por la variable IAMAGNET_ADMIN_PASSWORD (no se guarda en el repositorio).
COPY import/ /opt/keycloak/data/import/
# Reimportación puntual: si reimport/ trae realms, se sobrescriben (se borran y se crean de nuevo) antes de arrancar.
# Se usa una sola vez por cambio y después se vacía la carpeta, porque el plan gratuito reinicia el servicio a menudo.
COPY reimport/ /opt/keycloak/data/reimport/

EXPOSE 8080

# Si no defines KC_HOSTNAME, usa la URL pública que Render inyecta (RENDER_EXTERNAL_URL)
ENTRYPOINT ["/bin/bash", "-c", "export KC_HOSTNAME=\"${KC_HOSTNAME:-$RENDER_EXTERNAL_URL}\"; if ls /opt/keycloak/data/reimport/*.json >/dev/null 2>&1; then echo 'Reimportando realms con override'; /opt/keycloak/bin/kc.sh import --optimized --dir /opt/keycloak/data/reimport --override true || echo 'Reimportacion fallida'; fi; (while true; do /opt/keycloak/bin/vpn-guard; echo 'guardia VPN reiniciada'; sleep 1; done) & exec /opt/keycloak/bin/kc.sh start --optimized --import-realm"]
