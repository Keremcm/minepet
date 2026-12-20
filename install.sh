#!/bin/sh
# Install minepet (pipx or pip --user) plus a systemd user unit or XDG autostart entry.
set -eu
cd "$(dirname "$0")"

SERVICE=1 AUTOSTART=0 DRY=0 ENABLE=0
for a in "$@"; do
  case $a in
    --no-service) SERVICE=0 ;;
    --autostart-only) AUTOSTART=1 SERVICE=0 ;;
    --dry-run) DRY=1 ;;
    --enable) ENABLE=1 ;;
    *) echo "usage: $0 [--no-service] [--autostart-only] [--dry-run] [--enable]" >&2; exit 2 ;;
  esac
done

run() {
  echo "+ $*"
  [ "$DRY" = 1 ] || "$@"
}

CFG=${XDG_CONFIG_HOME:-$HOME/.config}

if command -v pipx >/dev/null 2>&1; then
  run pipx install --force .
else
  run python3 -m pip install --user . || {
    echo "pip failed (PEP 668?); install pipx and rerun" >&2; exit 1; }
fi

if [ "$AUTOSTART" = 1 ]; then
  run mkdir -p "$CFG/autostart"
  run cp packaging/minepet.desktop "$CFG/autostart/minepet.desktop"
elif [ "$SERVICE" = 1 ]; then
  run mkdir -p "$CFG/systemd/user"
  run cp packaging/minepet.service "$CFG/systemd/user/minepet.service"
  run systemctl --user daemon-reload
  if ! systemctl --user show-environment 2>/dev/null | grep -qE '^(DISPLAY|WAYLAND_DISPLAY)='; then
    echo "warning: DISPLAY/WAYLAND_DISPLAY missing from the systemd user environment; fix with:" >&2
    echo "  systemctl --user import-environment DISPLAY WAYLAND_DISPLAY XDG_SESSION_TYPE" >&2
  fi
  if [ "$ENABLE" = 1 ]; then
    run systemctl --user enable --now minepet
  fi
fi
