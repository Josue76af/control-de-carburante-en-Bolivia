#!/usr/bin/env bash
# Desde la raíz en EC2. Solo lectura. No usar con trazas de shell.
propietario_env_valido() {
  local owner=$1 efectivo=$2 invocador=$3
  [[ $owner == 0 || $owner == "$efectivo" ]] && return 0
  # Solo root puede atribuir la ejecución al usuario original de sudo.
  [[ $efectivo == 0 && $invocador =~ ^[1-9][0-9]*$ && $owner == "$invocador" ]]
}

publicacion_oracle_valida() {
  [[ $1 == 1521/tcp && $2 == 127.0.0.1 ]]
}

# Permite probar las políticas sin consultar el host.
[[ ${BASH_SOURCE[0]} == "$0" ]] || return 0

set +x
set -uo pipefail
export LC_ALL=C
domain=${1:-}
if [[ ! $domain =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$ ]]; then
  echo 'Uso: bash deploy/seguridad/verificar-infraestructura.sh dominio-publico'
  exit 2
fi
rc=0
fail() { echo "REVISAR $1"; rc=1; }
pending() { echo "PENDIENTE $1"; if ((rc==0)); then rc=2; fi; }

if [[ -f .env && ! -L .env ]]; then
  mode=$(stat -c %a .env)
  owner=$(stat -c %u .env)
  [[ $mode == 600 || $mode == 400 ]] || fail 'modo de .env'
  propietario_env_valido "$owner" "$EUID" "${SUDO_UID:-}" || fail 'propietario de .env'
else
  pending 'configuración privada ausente o enlazada'
fi

if sockets=$(ss -H -lntu 2>/dev/null); then
  while read -r proto _ _ _ addr _; do
    case "$addr" in
      *:1521|*:8000|*:15529|*:8080)
        case "$addr" in
          127.*:*|'[::1]:'*) echo "Local ${addr##*:} $proto" ;;
          *) fail "escucha fuera de loopback ${addr##*:} $proto" ;;
        esac ;;
      *:22|*:80|*:443) echo "Escucha ${addr##*:} $proto" ;;
    esac
  done <<< "$sockets"
else
  pending 'lectura de sockets'
fi

# Docker puede publicar mediante NAT sin proceso visible en ss.
if ids=$(docker --host unix:///var/run/docker.sock ps -q 2>/dev/null) && [[ -n $ids ]]; then
  web80=0 web443=0
  for id in $ids; do
    if ! info=$(docker --host unix:///var/run/docker.sock inspect --format '{{.HostConfig.NetworkMode}} {{len .NetworkSettings.Networks}}{{println}}{{range $port,$list := .NetworkSettings.Ports}}{{range $list}}{{println $port .HostIp .HostPort}}{{end}}{{end}}' "$id" 2>/dev/null); then
      pending 'inspección de contenedor'
      continue
    fi
    read -r network count <<< "$info"
    echo "Redes conectadas: $count"
    [[ $network != host ]] || fail 'contenedor en red host'
    while read -r target ip port; do
      [[ -n $port ]] || continue
      echo "Publicación $port hacia $target"
      if [[ $target == 1521/* ]]; then
        publicacion_oracle_valida "$target" "$ip" || fail "Oracle fuera de 127.0.0.1 TCP en $port"
        continue
      fi
      [[ $ip == 127.* || $ip == ::1 ]] && continue
      case "$target:$port" in
        80/tcp:80) web80=1 ;;
        443/tcp:443) web443=1 ;;
        443/udp:443) ;;
        *) fail "publicación adicional $port hacia $target" ;;
      esac
    done <<< "$info"
  done
  ((web80 && web443)) || fail 'faltan publicaciones HTTP/HTTPS de Caddy'
else
  pending 'Docker local sin acceso o sin contenedores'
fi

opts=(-q --noproxy '*' --max-time 12 --silent --fail --proto '=https')
if headers=$(curl "${opts[@]}" -D - -o /dev/null "https://$domain/"); then
  for name in Strict-Transport-Security Content-Security-Policy X-Content-Type-Options X-Frame-Options Referrer-Policy Permissions-Policy; do
    grep -qi "^$name:" <<< "$headers" || fail "$name"
  done
  echo 'Validación TLS realizada'
else
  fail 'HTTPS o certificado'
fi
if api=$(curl "${opts[@]}" -D - -o /dev/null -w '%{http_code}' "https://$domain/api/v1/health"); then
  [[ $api == *200 ]] || fail 'estado HTTP de health'
  grep -qi '^cache-control:.*no-store' <<< "$api" || fail 'caché de API'
else
  fail 'salud de la API'
fi
echo 'Verificar aparte Security Groups, redes, EBS y copias. Código local 0 sin alertas, 1 revisar, 2 incompleto.'
exit "$rc"
