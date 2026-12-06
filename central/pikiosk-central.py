from flask import Flask, g, render_template, request
import os
import re
import requests
import sqlite3
import time

app = Flask(__name__)
db_path = os.environ.get('DB_PATH', '/data/db.sqlite3')
MAC_PATTERN = re.compile(r'^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$')

def cursortodict(cursor):
    desc = cursor.description
    column_names = [col[0] for col in desc]
    data = [dict(zip(column_names, row))  
            for row in cursor.fetchall()]
    return data

def get_db_connection():
    if 'db' not in g:
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        con.execute('CREATE TABLE IF NOT EXISTS pis (mac TEXT PRIMARY KEY, name TEXT, last_seen_ip TEXT, last_seen_timestamp INTEGER, url TEXT, rotation INT, zoom INT, version TEXT, os TEXT, hardware TEXT, frequency REAL)')
        columns = [row['name'] for row in con.execute('PRAGMA table_info(pis)')]
        if 'frequency' not in columns:
            con.execute('ALTER TABLE pis ADD COLUMN frequency REAL')
        con.commit()
        g.db = con
    return g.db

@app.teardown_appcontext
def close_db_connection(exception):
    con = g.pop('db', None)
    if con is not None:
        con.close()

def get_current_git_tag():
    if os.environ.get('PIKIOSK_VERSION'):
        return os.environ['PIKIOSK_VERSION']
    return os.popen('git describe --tags').read().strip()

@app.route('/')
def home():
    tag = get_current_git_tag()
    con = get_db_connection()
    cur = con.cursor()
    cur.execute('SELECT * FROM pis')
    data = cursortodict(cur)
    for pi in data:
        if pi['last_seen_timestamp']:
            pi['last_seen_timestamp'] = time.strftime('%Y-%m-%d %H:%M', time.localtime(pi['last_seen_timestamp']))
        else:
            pi['last_seen_timestamp'] = 'N/A'
    return render_template('index.html', data=data, tag=tag)

@app.route('/checkin')
def checkin():
    con = get_db_connection()
    mac = request.args.get('mac')
    ip = request.args.get('ip')
    version = request.args.get('version')
    os_param = request.args.get('os')
    hardware = request.args.get('hardware')

    if mac == None or mac == "None" or mac == "":
        return '{"error": "No MAC address provided"}', 400
    pi = con.execute('SELECT * FROM pis WHERE mac = ?', (mac,)).fetchone()
    if pi:
        timestamp = int(time.time())
        con.execute('UPDATE pis SET last_seen_ip=?, last_seen_timestamp=?, version=?, os=?, hardware=? WHERE mac=?', (ip, timestamp, version, os_param, hardware, mac))
        con.commit()
    else:
        return '{"error": "MAC Address not configured"}', 400

    return{"success": f"Checked in {mac} on {ip} on {version} on {os_param} on {hardware}"}

@app.route('/pi')
def pi():
    con = get_db_connection()
    mac = request.args.get('mac')
    ip = request.args.get('ip')
    version = request.args.get('version')
    os_param = request.args.get('os')
    hardware = request.args.get('hardware')

    if mac == None or mac == "None" or mac == "":
        return '{"error": "No MAC address provided"}', 400
    pi = con.execute('SELECT * FROM pis WHERE mac = ?', (mac,)).fetchone()
    timestamp = int(time.time())
    if pi:
        con.execute('UPDATE pis SET last_seen_ip=?, last_seen_timestamp=?, version=?, os=?, hardware=? WHERE mac=?', (ip, timestamp, version, os_param, hardware, mac))
        con.commit()
    else:
        con.execute('INSERT INTO pis (mac, last_seen_ip, last_seen_timestamp, version, os, hardware) VALUES (?, ?, ?, ?, ?, ?)', (mac, ip, timestamp, version, os_param, hardware))
        con.commit()

    cur = con.cursor()
    cur.execute('SELECT * FROM pis WHERE mac = ?', (mac,))

    pi = cursortodict(cur)[0]
    if pi["url"] == None:
        return '{"error": "No configuration for a pi with that MAC address"}', 404
    pi["status"] = 0
    return pi

@app.route('/update')
def update():
    con = get_db_connection()
    originalmac = request.args.get('originalmac')
    mac = request.args.get('mac')
    url = request.args.get('url')
    name = request.args.get('name')
    rotation = request.args.get('rotation')
    zoom = request.args.get('zoom')
    frequency = request.args.get('frequency')

    if mac == None or mac == "None" or mac == "":
        return '{"error": "No MAC address provided"}', 400

    
    if originalmac:
        cur = con.execute('UPDATE pis SET mac=?, name=?, url=?, rotation=?, zoom=?, frequency=? WHERE mac=?', (mac, name, url, rotation, zoom, frequency, originalmac))
        if cur.rowcount == 0:
            return '{"error": "No Pi with that original MAC address"}', 404
    else:
        con.execute('INSERT INTO pis (mac, name, url, rotation, zoom, frequency) VALUES (?, ?, ?, ?, ?, ?)', (mac, name, url, rotation, zoom, frequency))

    con.commit()
    cur = con.cursor()
    cur.execute('SELECT * FROM pis WHERE mac = ?', (mac,))
    pi = cursortodict(cur)
    return pi

@app.route('/delete')
def delete():
    con = get_db_connection()
    mac = request.args.get('mac')

    cur = con.cursor()
    pi = cur.execute('SELECT * FROM pis WHERE mac = ?', (mac,)).fetchone()

    if pi == None:
        return '{"error": "No Pi with that MAC address"}', 404

    con.execute('UPDATE pis SET name=null, url=null, rotation=null, zoom=null, frequency=null WHERE mac = ?', (mac,))
    con.commit()
    return '{"success": "Deleted"}'

@app.route('/forget')
def forget():
    con = get_db_connection()
    mac = request.args.get('mac')

    cur = con.cursor()
    pi = cur.execute('SELECT * FROM pis WHERE mac = ?', (mac,)).fetchone()

    if pi == None:
        return '{"error": "No Pi with that MAC address"}', 404

    con.execute('DELETE FROM pis WHERE mac = ?', (mac,))
    con.commit()
    return '{"success": "Removed"}'

@app.route('/refresh')
def refresh():
    mac = request.args.get('mac')
    if not mac:
        name = request.args.get('name')
        con = get_db_connection()
        cur = con.cursor()
        pi = cur.execute('SELECT * FROM pis WHERE name = ?', (name,)).fetchone()
        if pi:
            mac = pi['mac']
        else:
            return '{"error": "No Pi with that name"}', 404
    return performActionOnPi(mac, 'refresh')

@app.route('/reload')
def reload():
    mac = request.args.get('mac')
    if not mac:
        name = request.args.get('name')
        con = get_db_connection()
        cur = con.cursor()
        pi = cur.execute('SELECT * FROM pis WHERE name = ?', (name,)).fetchone()
        if pi:
            mac = pi['mac']
        else:
            return '{"error": "No Pi with that name"}', 404
    return performActionOnPi(mac, 'reload')

@app.route('/reboot')
def reboot():
    mac = request.args.get('mac')
    if not mac:
        name = request.args.get('name')
        con = get_db_connection()
        cur = con.cursor()
        pi = cur.execute('SELECT * FROM pis WHERE name = ?', (name,)).fetchone()
        if pi:
            mac = pi['mac']
        else:
            return '{"error": "No Pi with that name"}', 404
    return performActionOnPi(mac, 'reboot')

@app.route('/gitpull')
def gitpull():
    mac = request.args.get('mac')
    if not mac:
        name = request.args.get('name')
        con = get_db_connection()
        cur = con.cursor()
        pi = cur.execute('SELECT * FROM pis WHERE name = ?', (name,)).fetchone()
        if pi:
            mac = pi['mac']
        else:
            return '{"error": "No Pi with that name"}', 404
    return performActionOnPi(mac, 'gitpull')

@app.route('/shutdown')
def shutdown():
    mac = request.args.get('mac')
    if not mac:
        name = request.args.get('name')
        con = get_db_connection()
        cur = con.cursor()
        pi = cur.execute('SELECT * FROM pis WHERE name = ?', (name,)).fetchone()
        if pi:
            mac = pi['mac']
        else:
            return '{"error": "No Pi with that name"}', 404
    return performActionOnPi(mac, 'shutdown')

@app.route('/configure')
def configure():
    mac = request.args.get('mac')
    if not mac:
        name = request.args.get('name')
        con = get_db_connection()
        cur = con.cursor()
        pi = cur.execute('SELECT * FROM pis WHERE name = ?', (name,)).fetchone()
        if pi:
            mac = pi['mac']
        else:
            return '{"error": "No Pi with that name"}', 404
    return performActionOnPi(mac, 'configure')

@app.route('/override')
def override():
    """One-time URL override: the pi shows `url` until it next reloads/reboots.

    The configured URL is left untouched. The pi validates the URL itself."""
    mac = request.args.get('mac')
    url = (request.args.get('url') or '').strip()
    if not url:
        return '{"error": "No URL provided"}', 400
    if not mac:
        name = request.args.get('name')
        con = get_db_connection()
        cur = con.cursor()
        pi = cur.execute('SELECT * FROM pis WHERE name = ?', (name,)).fetchone()
        if pi:
            mac = pi['mac']
        else:
            return '{"error": "No Pi with that name"}', 404
    return performActionOnPi(mac, 'override', params={'url': url})

@app.route('/getallpis')
def getallpis():
    con = get_db_connection()
    cur = con.cursor()
    cur.execute('SELECT * FROM pis')
    data = cursortodict(cur)
    return data

def performActionOnPi(mac, action, params=None):
    if not mac or not MAC_PATTERN.match(mac):
        return '{"error": "Invalid MAC address"}', 400
    con = get_db_connection()
    cur = con.cursor()
    pi = cur.execute('SELECT * FROM pis WHERE mac = ?', (mac,)).fetchone()
    if pi is None:
        return '{"error": "No Pi with that MAC address"}', 404
    ip = pi['last_seen_ip']

    if ip == None or ip == "None" or ip == "":
        return '{"error": "No IP address provided"}', 400
    
    url = 'http://' + ip + '/' + action
    print(url, params or '')
    kwargs = {'params': params} if params else {}
    try:
        response = requests.get(url, timeout=(5, 10), **kwargs)
    except requests.exceptions.ReadTimeout:
        # Long-running actions (configure) and power actions may never reply.
        return '{"success": "Action sent, no response from Pi yet"}', 202
    except requests.exceptions.RequestException:
        return '{"error": "Could not reach Pi"}', 502
    if response.status_code == 404:
        return '{"error": "Pi does not support this action, try Update then Configure"}', 502
    if not response.ok:
        # e.g. the pi rejected an override URL; pass its message on.
        return response.text, response.status_code
    return '{"success": "Action performed"}'

if __name__ == "__main__":
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=True, host='0.0.0.0', port=port)