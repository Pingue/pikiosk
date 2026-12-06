from flask import Flask, flash, render_template, request, redirect
import json
import netifaces
import os
import subprocess


app = Flask(__name__)
app.secret_key = '2pn9hCRnCyrqKu9eNRqs'

# One-time URL override. kiosk.sh consumes OVERRIDE_FILE on its next start (moving
# it to OVERRIDE_ACTIVE_FILE) and the run after that goes back to the configured URL.
OVERRIDE_FILE = './override_url'
OVERRIDE_ACTIVE_FILE = './override_active'
TESTCARD_URL = 'file:///opt/pikiosk/testcard.png'
OVERRIDE_SCHEMES = ('http://', 'https://', 'file://')

def get_current_git_tag():
    return os.popen('git describe --tags').read().strip()

def read_file_or_empty(path):
    try:
        return open(path, 'r').read().strip()
    except FileNotFoundError:
        return ""

def normalise_override_url(url):
    """Returns a URL chromium can open, or None if it isn't one we allow.

    Bare absolute paths are treated as local files."""
    url = (url or "").strip()
    if url.startswith('/'):
        url = 'file://' + url
    if not url.lower().startswith(OVERRIDE_SCHEMES) or any(c in url for c in '\r\n'):
        return None
    return url

@app.route('/')
def home():
    tag = get_current_git_tag()

    def_gw_device = netifaces.gateways()['default'][netifaces.AF_INET][1]
    try:
        manager = open('./manager', 'r').read()
    except:
        manager = ""
    macaddr = netifaces.ifaddresses(def_gw_device)[netifaces.AF_LINK][0]['addr']
    try:
        cachedDetails = json.load(open('./cacheddetails'))
        name = cachedDetails['name']
        url = cachedDetails['url']
        rotation = cachedDetails['rotation']
        zoom = cachedDetails['zoom']
        frequency = cachedDetails.get('frequency') or "59.94"
    except:
        cachedDetails = { "last_seen_ip": "", "last_seen_timestamp": 0, "name": "", "rotation": 0, "status": 0, "url": "", "zoom": ""}
        name = "ERROR"
        url = "ERROR"
        rotation = 0
        zoom = 0
        frequency = "59.94"

    return render_template('index.html', manager=manager, mac=macaddr, name=name, url=url, rotation=rotation, zoom=zoom, frequency=frequency, tag=tag, override_active=read_file_or_empty(OVERRIDE_ACTIVE_FILE), override_pending=read_file_or_empty(OVERRIDE_FILE), testcard_url=TESTCARD_URL)
    

@app.route('/save')
def update():
    manager = request.args.get('manager')
    if manager is None:
        flash('Manager URL is required', 'danger')
        return redirect("/")
    f = open("./manager", "w")
    f.write(manager)
    f.close()
    url = request.args.get('url')
    name = request.args.get('name')
    rotation = request.args.get('rotation')
    zoom = request.args.get('zoom')
    frequency = request.args.get('frequency')
    cachedDetails = {'name': name, 'url': url, 'rotation': rotation, 'zoom': zoom, 'frequency': frequency}
    json.dump(cachedDetails, open('./cacheddetails', 'w'))
    return redirect("/")

@app.route('/reboot')
def reboot():
    subprocess.call(['reboot'])
    flash('Pi rebooting, please refresh the page in a short while', 'warning')
    return redirect("/")

@app.route('/shutdown')
def shutdown():
    subprocess.call(['poweroff'])
    flash('Pi shutting down', 'warning')
    return redirect("/")

@app.route('/reload')
def reload():
    command = 'systemctl restart --user pikiosk.service'
    subprocess.call(command.split(" "))
    flash('Pikiosk service reloaded', 'info')
    return redirect("/")

@app.route('/refresh')
def refresh():
    command = '/usr/bin/xdotool getactivewindow key F5'
    subprocess.call(command.split(" "), env={"DISPLAY": ":0"})
    flash('Page refreshed', 'info')
    return redirect("/")

@app.route('/override')
def override():
    url = normalise_override_url(request.args.get('url'))
    if url is None:
        return '{"error": "url must be an http(s):// or file:// URL, or an absolute path"}', 400
    f = open(OVERRIDE_FILE, 'w')
    f.write(url)
    f.close()
    command = 'systemctl restart --user pikiosk.service'
    subprocess.call(command.split(" "))
    flash(f'Showing {url} until the next reload', 'info')
    return redirect("/")

@app.route('/gitpull')
def gitpull():
    command = '/usr/bin/git pull'
    subprocess.call(command.split(" "))
    flash('git pull completed', 'success')
    return redirect("/")

@app.route('/configure')
def configure():
    command = '/opt/pikiosk/localmanager/setup.sh -l -m'
    subprocess.call(command.split(" "))
    flash('configure completed', 'success')
    return redirect("/")

@app.route('/restartlocalmanager')
def restartlocalmanager():
    command = 'systemctl restart --user localmanager.service'
    subprocess.call(command.split(" "))
    flash('Localmanager restarted', 'info')
    return redirect("/")

if __name__ == "__main__":
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=True, host='0.0.0.0', port=port)
