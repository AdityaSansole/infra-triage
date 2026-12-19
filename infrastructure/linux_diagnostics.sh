#!/usr/bin/env bash
# Read-only diagnostic summary for a disposable Linux / systemd lab VM.
# Never modifies host state, services, firewall rules, or SELinux enforcement.
set -euo pipefail

echo "=== Host and kernel ==="
uname -sr
uptime

echo ""
echo "=== Memory utilization ==="
free -h

echo ""
echo "=== Filesystem space and inodes ==="
df -h -x tmpfs -x devtmpfs -x squashfs || df -h
df -i -x tmpfs -x devtmpfs -x squashfs || df -i

echo ""
echo "=== Failed systemd units ==="
if command -v systemctl >/dev/null 2>&1; then
  systemctl list-units --state=failed --no-pager --plain || true
else
  echo "systemctl not installed"
fi

echo ""
echo "=== Recent journal warnings ==="
if command -v journalctl >/dev/null 2>&1; then
  journalctl --no-pager -p warning -n 10 --since="-10min" || true
else
  echo "journalctl not installed"
fi
