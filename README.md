# BIND DNS Monitor

A read-only BIND `named` dashboard using Python standard library only (no pip).

## 1. Configure BIND query logging (needed for client and query-type metrics)

Query logging can generate significant disk I/O and records client IP addresses and queried names. Enable it only if allowed by your security/privacy policy.

Review `/etc/bind/named.conf` and included files. Merge `bind-querylog.conf` into the existing `logging {}` block; do not add a duplicate block. Merge the `statistics-file` line from `bind-stats.conf` into the existing `options {}` block if you want BIND statistics.

Create the log directory and validate/reload:

```bash
sudo install -d -o bind -g bind -m 0750 /var/log/named
sudo named-checkconf
sudo rndc reconfig
```

If BIND cannot write the file, check `journalctl -u named` and AppArmor denials. Use a log path permitted by the installed AppArmor profile or add a carefully scoped local AppArmor rule.

Generate a statistics dump and confirm the actual path:

```bash
sudo rndc stats
sudo find /var/cache/bind /var/named /var/log -name 'named.stats' -o -name '*stats*' 2>/dev/null
```

Set `query_log` and `stats_file` in `/opt/dns-monitor/config.ini` to the actual paths on your host.

## 2. Install dashboard

```bash
sudo bash install.sh
```

Open `http://SERVER-IP:80`.

## Commands

```bash
systemctl status dns-monitor
journalctl -u dns-monitor -f
curl -s http://127.0.0.1:80/api/status
```

## Configuration

Edit `/opt/dns-monitor/config.ini`, then `sudo systemctl restart dns-monitor`.

- `client_window_minutes`: window for unique client count and per-client query counts.
- `query_window_seconds`: recent window used for estimated queries/second.
- `max_log_bytes`: maximum query-log size read per refresh. Configure BIND log rotation accordingly.

## Metric meaning / limitations

- Logged query total and query-type counts cover the currently retained query log file, not lifetime totals. Rotation changes these totals.
- Unique clients are IP addresses observed in the configured time window, not clients currently connected.
- Query rate is estimated from timestamps in the query log.
- BIND statistics labels vary by version; missing fields are shown as unavailable.
- UDP/TCP checks verify local listening sockets, not end-to-end DNS resolution.
- Dashboard has no authentication. Restrict TCP/8081 to a trusted management network or put it behind an authenticated reverse proxy. Do not expose it directly to the Internet.
