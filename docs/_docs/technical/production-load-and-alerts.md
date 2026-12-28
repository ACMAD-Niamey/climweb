# Production: database pooling, error emails, logs and crawlers

## Database connections

The production app connects to Postgres through PgBouncer
(`climweb_pgbouncer_prod`). Requests that find the pool busy wait in a queue
(15 seconds at most) instead of failing with `too many clients already`.

| Pool | Used by | Setting | Default |
|---|---|---|---|
| `climweb_web` | site and CMS | `DB_WEB_POOL_SIZE` | 30 |
| `climweb_jobs` | Celery worker and beat | `DB_JOBS_POOL_SIZE` | 10 |

Migrations and backups connect to Postgres directly (`DIRECT_DATABASE_URL`).

See what is connected:

    docker exec climweb_db_prod psql -U "$CMS_DB_USER" -d "$CMS_DB_NAME" \
      -c "select client_addr, state, count(*) from pg_stat_activity group by 1,2 order by 3 desc;"

## Error emails

Each distinct error is emailed once per `ADMIN_ERROR_EMAIL_INTERVAL_SECONDS`
(default 3600). Every occurrence is in the container logs.

## Logs

    docker logs --since 1h climweb_prod

For a web viewer, start Dozzle and open it through an SSH tunnel:

    docker compose --profile logs up -d climweb_logs
    ssh -L 8081:127.0.0.1:8081 user@server   # then browse http://localhost:8081

## Crawlers

`deploy/nginx/nginx.prod.acmad.ssl.conf` allows each IP 5 page requests a
second (bursts of 40) and answers `429` beyond that.

Find the busiest visitors and user agents:

    docker logs --since 24h climweb_nginx_prod 2>/dev/null | awk '{print $1}' | sort | uniq -c | sort -rn | head -20
    docker logs --since 24h climweb_nginx_prod 2>/dev/null | awk -F'"' '{print $6}' | sort | uniq -c | sort -rn | head -20

## Banning repeat offenders with fail2ban

nginx writes rate-limit rejections to `cms/nginx-logs/error.log`. The server's
fail2ban can ban the IPs that keep appearing there.

**Deploy first, then add the jail.** A jail that points to a missing log file
can stop fail2ban from reloading or restarting, which would also affect the SSH
jail.

1. Confirm the server uses the config that has the rate limit
   (`nginx.prod.acmad.ssl.conf`):

       grep NGINX_CONFIG_PROD .env

2. Deploy, then confirm the log exists: `ls -l cms/nginx-logs/error.log`
3. Check Docker's firewall chain exists: `sudo iptables -L DOCKER-USER -n`
4. Copy the jail and log rotation files:

       sudo cp deploy/fail2ban/nginx-web.local /etc/fail2ban/jail.d/
       sudo cp deploy/fail2ban/logrotate-climweb-nginx /etc/logrotate.d/climweb-nginx

5. Edit the copies: replace `CHANGE_ME` in both paths, and add your office and
   admin public IPs to `ignoreip`.
6. Test the configuration, reload, and check:

       sudo fail2ban-client -t
       sudo fail2ban-client reload
       sudo fail2ban-client status nginx-limit-req

Unban an address with `sudo fail2ban-client set nginx-limit-req unbanip <ip>`.

The jail sets `banaction = iptables-multiport` itself, because a server default
of nftables or UFW may not apply the `DOCKER-USER` chain. The SSH jail needs no
change.
