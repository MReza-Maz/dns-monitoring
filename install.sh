#!/usr/bin/env bash
set -euo pipefail
SRC="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DEST=/opt/dns-monitor
[[ $EUID -eq 0 ]] || { echo "Run: sudo bash install.sh" >&2; exit 1; }
command -v rndc >/dev/null || { echo "rndc not found; install BIND utilities." >&2; exit 1; }
install -d -m 0755 "$DEST" "$DEST/web"
install -m 0644 "$SRC/app.py" "$DEST/app.py"
install -m 0644 "$SRC/config.ini" "$DEST/config.ini"
install -m 0644 "$SRC/web/"* "$DEST/web/"
install -m 0644 "$SRC/dns-monitor.service" /etc/systemd/system/dns-monitor.service
systemctl daemon-reload
systemctl enable --now dns-monitor.service
echo "Dashboard: http://<DNS-SERVER-IP>:80"
echo "Query logging/statistics setup is documented in README.md; configure before expecting client metrics."
