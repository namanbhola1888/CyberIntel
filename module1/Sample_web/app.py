from flask import Flask, request, render_template_string, jsonify
import time
from collections import defaultdict, deque
from datetime import datetime
from flask_socketio import SocketIO

app = Flask(__name__)
socketio = SocketIO(app)

# Enhanced tracking
request_counts = defaultdict(int)
total_requests = 0
request_timestamps = deque(maxlen=1000)  # Track last 1000 requests timestamps
request_history = deque(maxlen=100)  

# Simple dark-mode HTML template
base_template = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Requests Tracker</title>
    <style>
        body {
            background-color: #121212;
            color: #e0e0e0;
            font-family: Arial, sans-serif;
            margin: 0;
            padding: 20px;
        }
        h1, h2 {
            color: #00adb5;
        }
        .container {
            max-width: 800px;
            margin: auto;
            padding: 20px;
            background: #1e1e1e;
            border-radius: 10px;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
        }
        table, th, td {
            border: 1px solid #333;
        }
        th, td {
            padding: 8px;
            text-align: center;
        }
        th {
            background: #222;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Requests Tracker</h1>
        <p>This is a demo site to test request generation and protection tools.</p>
        <h2>Live Server Stats</h2>
        <div id="stats"></div>
    </div>

    <script>
        async function fetchStats() {
            const res = await fetch("/stats");
            const data = await res.json();
            let html = `
                <p><b>Requests per second:</b> ${data.requests_per_second}</p>
                <p><b>Total requests:</b> ${data.total_requests}</p>
                <h3>Requests by IP</h3>
                <div style="overflow-x: auto;">
                <table>
                    <tr><th>IP Address</th><th>Count</th></tr>`;
            for (let ip in data.requests_by_ip) {
                html += `<tr><td>${ip}</td><td>${data.requests_by_ip[ip]}</td></tr>`;
            }
            html += "</table></div>";
            document.getElementById("stats").innerHTML = html;
        }

        setInterval(fetchStats, 1000); // update every 1s
        fetchStats();
    </script>
</body>
</html>
"""

@app.before_request
def track_requests():
    global total_requests
    client_ip = request.remote_addr
    timestamp = time.time()
    
    request_counts[client_ip] += 1
    total_requests += 1
    request_timestamps.append(timestamp)
    
    # Log request details
    request_history.append({
        'time': datetime.now().strftime('%H:%M:%S'),
        'ip': client_ip,
        'path': request.path,
        'method': request.method
    })

@app.route("/")
def home():
    return render_template_string(base_template)

@app.route("/stats")
def stats():
    # Calculate requests per second (last 5 seconds average)
    current_time = time.time()
    recent_requests = [ts for ts in request_timestamps if current_time - ts <= 5]
    rps = len(recent_requests) / 5 if recent_requests else 0
    
    return jsonify({
        "requests_per_second": round(rps, 1),
        "total_requests": total_requests,
        "requests_by_ip": dict(request_counts),
        "recent_requests": list(request_history)
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5008, debug=True)
