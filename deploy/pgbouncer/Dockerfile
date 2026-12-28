FROM alpine:3.20

# postgresql-client provides pg_isready for the healthcheck
RUN apk add --no-cache pgbouncer postgresql16-client \
    && adduser -D -H pooler \
    && install -d -o pooler /etc/pooler

COPY --chmod=755 entrypoint.sh /entrypoint.sh

USER pooler
EXPOSE 6432
ENTRYPOINT ["/entrypoint.sh"]
