#!/usr/bin/env sh
# Use desde una terminal con Oracle Client. SQL*Plus solicita la clave.
set -eu
export NLS_LANG=AMERICAN_AMERICA.AL32UTF8
exec sqlplus -L "$@"
