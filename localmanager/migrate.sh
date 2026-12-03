#!/bin/bash

# For a Pi that still has the old pikiosk-localmanager repo checked out at
# /opt/pikiosk. Re-points it at the merged pikiosk repo, preserving the
# per-Pi runtime files that live alongside it (manager URL, cached checkin
# details, logo, test card toggle), then re-runs the Ansible playbook so
# services/symlinks match the new localmanager/ subfolder layout.

set -euo pipefail

if [ "$USER" != "pi" ] ; then
	echo "Please run as pi"
	exit 1
fi

echo "Stopping services..."
systemctl --user stop pikiosk localmanager splashscreen 2>/dev/null || true

echo "Preserving per-Pi state..."
TMP=$(mktemp -d)
for f in manager cacheddetails logo.png testcard_enabled; do
	[ -e "/opt/pikiosk/$f" ] && cp -a "/opt/pikiosk/$f" "$TMP/"
done

echo "Re-cloning from the merged repo..."
sudo rm -rf /opt/pikiosk
sudo mkdir /opt/pikiosk
sudo chown pi: /opt/pikiosk
git clone https://github.com/Pingue/pikiosk.git /opt/pikiosk

echo "Restoring per-Pi state..."
for f in manager cacheddetails logo.png testcard_enabled; do
	[ -e "$TMP/$f" ] && cp -a "$TMP/$f" /opt/pikiosk/
done
rm -rf "$TMP"

echo "Re-running Ansible playbook..."
if ! command -v ansible-playbook >/dev/null 2>&1; then
	pipx install ansible
	pipx install ansible-core
	pipx ensurepath
fi
/home/pi/.local/bin/ansible-galaxy collection install community.general
/home/pi/.local/bin/ansible-playbook /opt/pikiosk/localmanager/ansible/setup.yml

echo "Done."
