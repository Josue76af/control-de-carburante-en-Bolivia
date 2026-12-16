#!/usr/bin/env bash
# Sin acceso a .env, Docker, red ni sudo.
set -eu
source "$(dirname "${BASH_SOURCE[0]}")/verificar-infraestructura.sh"

rechazar() {
  if "$@"; then
    echo "Aceptación indebida en $1" >&2
    exit 1
  fi
}

propietario_env_valido 0 1000 ''
propietario_env_valido 1000 1000 ''
propietario_env_valido 0 0 1000
propietario_env_valido 1000 0 1000
rechazar propietario_env_valido 1001 0 1000
rechazar propietario_env_valido 1001 1000 1001
rechazar propietario_env_valido 1001 0 ''
rechazar propietario_env_valido 1001 0 '1001x'
rechazar propietario_env_valido 1001 0 '*'

publicacion_oracle_valida 1521/tcp 127.0.0.1
rechazar publicacion_oracle_valida 1521/tcp 0.0.0.0
rechazar publicacion_oracle_valida 1521/tcp ::
rechazar publicacion_oracle_valida 1521/tcp ::1
rechazar publicacion_oracle_valida 1521/tcp 127.0.0.2
rechazar publicacion_oracle_valida 1521/udp 127.0.0.1
echo 'OK: propietario de .env y publicación de Oracle'
