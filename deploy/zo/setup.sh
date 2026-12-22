#!/bin/bash
# Install or update Subway on a managed Zo machine (Ubuntu 24.04). Run as root:
#   bash deploy/zo/setup.sh
# Running it again updates the code and leaves settings, routes and sign-ins alone.
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run this as root.' >&2; exit 1; }
source=$(cd "$(dirname "$0")/../.." && pwd)

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ca-certificates curl gunicorn python3 sudo >/dev/null

# conductor runs the service. subway holds the plans' sign-ins, which conductor cannot read.
for user in subway conductor; do
  id "$user" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "$user"
  chmod 700 "/home/$user"
done

install -d -m 755 /opt/subway
rm -rf /opt/subway/subway /opt/subway/bin
cp -R "$source/subway" "$source/bin" /opt/subway/
find /opt/subway -name __pycache__ -prune -exec rm -rf {} +
chown -R root:root /opt/subway
chmod -R u=rwX,go=rX /opt/subway
install -m 755 "$source/deploy/zo/start" /opt/subway/start
install -m 755 "$source/deploy/zo/subwayctl" "$source/deploy/zo/subway-login" /usr/local/bin/

install -d -m 750 -o root -g conductor /etc/subway
install -d -m 700 -o conductor -g conductor /var/lib/subway
if [[ ! -e /etc/subway/config.json ]]; then
  install -m 640 -o root -g conductor "$source/deploy/zo/config.example.json" /etc/subway/config.json
  echo 'Fill in /etc/subway/config.json before opening the dashboard.'
fi

# The only two things the service may do as the user who is signed in.
rules=$(mktemp)
cat > "$rules" <<'RULES'
conductor ALL=(subway) NOPASSWD: /opt/subway/bin/subway managed, /opt/subway/bin/subway apps
RULES
visudo -cqf "$rules"
install -m 440 "$rules" /etc/sudoers.d/subway
rm "$rules"

pkill -u conductor gunicorn || true
echo 'Subway is installed. Sign in to your plans with: subway-login'
