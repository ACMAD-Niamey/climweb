#!/bin/sh
# Generates the PgBouncer config from the environment so no credentials live in git.
set -eu

: "${DB_HOST:?}" "${DB_NAME:?}" "${DB_USER:?}" "${DB_PASSWORD:?}"

umask 077
# userlist.txt escapes a double quote by doubling it
escaped_password=$(printf '%s' "$DB_PASSWORD" | sed 's/"/""/g')
printf '"%s" "%s"\n' "$DB_USER" "$escaped_password" > /etc/pooler/userlist.txt

# Two names for one database give two separate pools, so heavy background
# imports can only exhaust their own pool and never starve the website.
cat > /etc/pooler/pgbouncer.ini <<EOF
[databases]
climweb_web = host=$DB_HOST port=5432 dbname=$DB_NAME pool_size=${WEB_POOL_SIZE:-30}
climweb_jobs = host=$DB_HOST port=5432 dbname=$DB_NAME pool_size=${JOBS_POOL_SIZE:-10}

[pgbouncer]
listen_addr = 0.0.0.0
listen_port = 6432
unix_socket_dir =
auth_type = scram-sha-256
auth_file = /etc/pooler/userlist.txt
pool_mode = transaction
max_client_conn = ${MAX_CLIENT_CONN:-500}
reserve_pool_size = 5
; seconds a request may queue for a connection before failing
query_wait_timeout = ${QUERY_WAIT_TIMEOUT:-15}
ignore_startup_parameters = extra_float_digits,options
EOF

exec pgbouncer /etc/pooler/pgbouncer.ini
