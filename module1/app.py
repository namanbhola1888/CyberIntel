import gevent.monkey
gevent.monkey.patch_all()
import os
import math
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
from threading import Lock
import time
from datetime import datetime
from collections import defaultdict, deque

from request_sender import RequestSender
from logger import RequestLogger

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'default_cybersec_secret_key')
socketio = SocketIO(app, cors_allowed_origins="*")

# Firewall & Heuristic states
blacklisted_ips = set()
ip_request_logs = defaultdict(lambda: deque(maxlen=20))

# Request Sender variables
request_sender = None
logger = RequestLogger()
is_running = False
is_running_lock = Lock()

# Request Tracker variables
tracker_lock = Lock()
tracker_total_requests = 0
tracker_request_counts = defaultdict(int)
tracker_request_timestamps = deque(maxlen=1000)
tracker_request_history = deque(maxlen=100)

@app.route('/')
def intro():
    # Return introduction page
    return render_template('intro.html')

@app.route('/lab')
def index():
    # Return unified dashboard
    return render_template('index.html')



@app.route('/start', methods=['POST'])
def start_requests():
    global request_sender, is_running
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No JSON parameters provided'}), 400
        
    target_url = data.get('target_url')
    requests_per_second = int(data.get('requests_per_second', 10))
    concurrent_connections = int(data.get('concurrent_connections', 5))
    
    if not target_url:
        return jsonify({'error': 'Target URL is required'}), 400
        
    # Check if we are running in local environment
    # Render deployments usually define PORT or other cloud env variables.
    is_local = os.environ.get('RENDER') is None
    
    with is_running_lock:
        if is_running:
            return jsonify({'error': 'Request generator is already running'}), 400
            
        try:
            request_sender = RequestSender(
                target_url=target_url,
                requests_per_second=requests_per_second,
                concurrent_connections=concurrent_connections,
                logger=logger,
                socketio=socketio,
                allow_loopback=is_local, # Allow local targets ONLY when running locally
                server_host=request.host # Pass host domain to allow self-targeting on the cloud
            )
            
            is_running = request_sender.start_sending()
            if is_running:
                logger.log_event(f"Started traffic generator targeting {target_url}")
                socketio.emit('status_update', {'status': 'running', 'message': 'Traffic generator started'})
                return jsonify({
                    'message': 'Traffic generator started successfully',
                    'target_url': target_url,
                    'requests_per_second': min(requests_per_second, 50),
                    'concurrent_connections': min(concurrent_connections, 10)
                })
            else:
                return jsonify({'error': 'Failed to start generator: check target host and SSRF safeguards.'}), 500
        except Exception as e:
            is_running = False
            return jsonify({'error': str(e)}), 500

@app.route('/stop', methods=['POST'])
def stop_requests():
    global request_sender, is_running
    with is_running_lock:
        if not is_running or not request_sender:
            return jsonify({'error': 'Request generator is not running'}), 400
        try:
            request_sender.stop_sending()
            is_running = False
            logger.log_event("Stopped traffic generator")
            socketio.emit('status_update', {'status': 'stopped', 'message': 'Traffic generator stopped'})
            return jsonify({'message': 'Traffic generator stopped successfully'})
        except Exception as e:
            return jsonify({'error': str(e)}), 500

@app.route('/stats', methods=['GET'])
def get_stats():
    return jsonify(logger.get_statistics())

@app.route('/reset', methods=['POST'])
def reset_stats():
    logger.reset_statistics()
    return jsonify({'message': 'Generator statistics reset successfully'})

# ----------------- TRACKER ENDPOINTS -----------------

def calculate_ip_heuristics(timestamps, user_agent):
    """
    Advanced Heuristic Firewall Engine:
    Detects bots using interval standard deviation and User-Agent signatures.
    """
    if not timestamps or len(timestamps) < 2:
        return "Low", "Awaiting larger traffic sample."
        
    # Calculate Requests per Second (RPS) over the last 3 seconds
    now = time.time()
    recent = [t for t in timestamps if now - t <= 3]
    rps = len(recent) / 3.0
    
    # Heuristic 1: Check User-Agent signatures for automation tools
    ua_lower = user_agent.lower()
    is_automated_ua = ('python-requests' in ua_lower or 
                       'securitydemo' in ua_lower or 
                       'urllib' in ua_lower or 
                       'curl' in ua_lower or 
                       'wget' in ua_lower)
                       
    if is_automated_ua:
        return "High", "Automated bot signature detected in User-Agent."
        
    # Heuristic 2: Analyze request time intervals for rhythm consistency (standard deviation check)
    if len(timestamps) >= 5:
        # Convert queue to ordered list of times
        times = list(timestamps)
        intervals = [times[i+1] - times[i] for i in range(len(times) - 1)]
        
        mean_int = sum(intervals) / len(intervals)
        variance = sum((x - mean_int) ** 2 for x in intervals) / len(intervals)
        std_dev = math.sqrt(variance)
        
        # Bots/Scripts usually hit the server at highly consistent time intervals
        if std_dev < 0.08 and mean_int < 0.8:
            return "High", f"Automated bot behavior: Consistent request intervals (std dev: {round(std_dev, 3)}s)."
            
    # Heuristic 3: Volume rate check
    if rps > 8.0:
        return "Medium", f"High request rate: {round(rps, 1)} Req/Sec."
        
    return "Low", "Normal client traffic behavior."

@app.route('/tracker', methods=['GET', 'POST'])
def tracker_page_and_endpoint():
    """
    Unified Tracker Page and Target Endpoint.
    GET from browser: renders tracker.html.
    GET/POST from script/api: acts as tracked endpoint.
    """
    global tracker_total_requests
    client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    if ',' in client_ip:
        client_ip = client_ip.split(',')[0].strip()
        
    user_agent = request.headers.get('User-Agent', 'Unknown')
    timestamp = time.time()
    
    # Check if this is an automated client or a POST request (simulated attack)
    ua_lower = user_agent.lower()
    is_automated = ('python-requests' in ua_lower or 
                    'securitydemo' in ua_lower or 
                    'curl' in ua_lower or 
                    'wget' in ua_lower or 
                    'http' in ua_lower)
    
    is_track_event = is_automated or request.method == 'POST' or 'bot' in request.args
    
    # If it is a GET request from a regular browser (i.e. not automated), just render the dashboard
    if request.method == 'GET' and not is_track_event:
        return render_template('tracker.html')
        
    # Otherwise, it's an automated request sender or a simulated bot attack request:
    
    # 1. Check Firewall Blacklist
    if client_ip in blacklisted_ips:
        with tracker_lock:
            request_detail = {
                'time': datetime.now().strftime('%H:%M:%S.%f')[:-3],
                'ip': client_ip,
                'path': request.path,
                'method': request.method,
                'user_agent': user_agent,
                'status': 'BLOCKED'
            }
            tracker_request_history.append(request_detail)
            
        socketio.emit('tracker_update', {
            'total_requests': tracker_total_requests,
            'requests_per_second': 0.0,
            'last_request': request_detail
        })
        return jsonify({'status': 'blocked', 'message': 'Access Denied: IP Blacklisted.'}), 403
        
    # 2. Record request stats
    with tracker_lock:
        tracker_total_requests += 1
        tracker_request_counts[client_ip] += 1
        tracker_request_timestamps.append(timestamp)
        ip_request_logs[client_ip].append(timestamp)
        
        request_detail = {
            'time': datetime.now().strftime('%H:%M:%S.%f')[:-3],
            'ip': client_ip,
            'path': request.path,
            'method': request.method,
            'user_agent': user_agent,
            'status': 'ALLOWED'
        }
        tracker_request_history.append(request_detail)
        
    # Calculate total tracker requests per second over last 5 seconds
    current_time = time.time()
    recent_requests = [ts for ts in tracker_request_timestamps if current_time - ts <= 5]
    rps = len(recent_requests) / 5.0 if recent_requests else 0.0
    
    # Broadcast updates to the tracker page
    socketio.emit('tracker_update', {
        'total_requests': tracker_total_requests,
        'requests_per_second': round(rps, 1),
        'last_request': request_detail
    })
    
    return jsonify({'status': 'tracked', 'code': 200, 'timestamp': datetime.now().isoformat()})

@app.route('/tracker/stats', methods=['GET'])
def get_tracker_stats():
    """Return tracker metrics along with active IP heuristic analysis and blacklist status"""
    current_time = time.time()
    
    # Compile heuristics analysis for each client IP
    ip_analysis = {}
    with tracker_lock:
        recent_requests = [ts for ts in tracker_request_timestamps if current_time - ts <= 5]
        total_rps = len(recent_requests) / 5.0 if recent_requests else 0.0
        
        for ip, count in tracker_request_counts.items():
            timestamps = ip_request_logs[ip]
            # Retrieve latest request user-agent for this IP
            latest_ua = 'Unknown'
            for h in reversed(tracker_request_history):
                if h['ip'] == ip:
                    latest_ua = h['user_agent']
                    break
                    
            risk, reason = calculate_ip_heuristics(timestamps, latest_ua)
            
            # Current IP rate
            recent_ip = [t for t in timestamps if current_time - t <= 3]
            ip_rps = round(len(recent_ip) / 3.0, 1)
            
            ip_analysis[ip] = {
                'requests': count,
                'rps': ip_rps,
                'risk': risk,
                'reason': reason,
                'is_blacklisted': ip in blacklisted_ips
            }
            
        return jsonify({
            "total_requests": tracker_total_requests,
            "requests_per_second": round(total_rps, 1),
            "ip_analysis": ip_analysis,
            "blacklisted_ips": list(blacklisted_ips),
            "recent_requests": list(tracker_request_history)[-20:]
        })

@app.route('/tracker/blacklist', methods=['POST'])
def blacklist_ip():
    data = request.get_json() or {}
    ip = data.get('ip')
    if not ip:
        return jsonify({'error': 'IP address parameter is required'}), 400
    with tracker_lock:
        blacklisted_ips.add(ip)
    socketio.emit('firewall_update', {'message': f'IP {ip} blacklisted.'})
    return jsonify({'message': f'IP {ip} successfully blacklisted.'})

@app.route('/tracker/unblacklist', methods=['POST'])
def unblacklist_ip():
    data = request.get_json() or {}
    ip = data.get('ip')
    if not ip:
        return jsonify({'error': 'IP address parameter is required'}), 400
    with tracker_lock:
        blacklisted_ips.discard(ip)
    socketio.emit('firewall_update', {'message': f'IP {ip} unblacklisted.'})
    return jsonify({'message': f'IP {ip} successfully unblacklisted.'})

@app.route('/tracker/reset', methods=['POST'])
def reset_tracker_stats():
    global tracker_total_requests
    with tracker_lock:
        tracker_total_requests = 0
        tracker_request_counts.clear()
        tracker_request_timestamps.clear()
        tracker_request_history.clear()
        ip_request_logs.clear()
        blacklisted_ips.clear()
    socketio.emit('tracker_reset', {'message': 'Tracker reset successfully'})
    return jsonify({'message': 'Tracker statistics reset successfully'})

# ----------------- SOCKET.IO EVENTS -----------------

@socketio.on('connect')
def handle_connect():
    emit('status', {'message': 'Connected to security laboratory network.'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5001))
    socketio.run(app, debug=True, host='0.0.0.0', port=port)

