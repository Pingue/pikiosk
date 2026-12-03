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

# Pis set up before the merge have these user units symlinked directly from
# ~/.config/systemd/user/, pointing at the now-deleted /opt/pikiosk/files/...
# path. ~/.config takes priority over ~/.local/share in systemd's user unit
# search order, so a stale entry here shadows the correct symlink the pikiosk
# and localmanager Ansible roles manage and makes the unit look "not found".
echo "Clearing stale pre-merge unit files from ~/.config/systemd/user/..."
for unit in pikiosk localmanager splashscreen; do
	rm -f "/home/pi/.config/systemd/user/${unit}.service"
done
rm -f /home/pi/.config/systemd/user/default.target.wants/pikiosk.service
rm -f /home/pi/.config/systemd/user/default.target.wants/localmanager.service
rm -f /home/pi/.config/systemd/user/sysinit.target.wants/splashscreen.service
systemctl --user daemon-reload

echo "Re-running Ansible playbook..."
if ! command -v ansible-playbook >/dev/null 2>&1; then
	pipx install ansible
	pipx install ansible-core
	pipx ensurepath
fi
/home/pi/.local/bin/ansible-galaxy collection install community.general
/home/pi/.local/bin/ansible-playbook /opt/pikiosk/localmanager/ansible/setup.yml

echo "Done."
