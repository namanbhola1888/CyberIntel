import gevent.monkey
gevent.monkey.patch_all()
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import threading
import time
from datetime import datetime
from threading import Lock
from request_sender import RequestSender
from logger import RequestLogger

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dos_generator_secret_key'
socketio = SocketIO(app, cors_allowed_origins="*")

# Global variables with thread safety
request_sender = None
logger = RequestLogger()
is_running = False
is_running_lock = Lock()

@app.route('/')
def intro():
    return render_template('intro.html')

@app.route('/lab')
def index():
    return render_template('index.html')

@app.route('/start', methods=['POST'])
def start_requests():
    global request_sender, is_running
    
    data = request.get_json()
    if not data:
        return jsonify({'error': 'No JSON data provided'}), 400
        
    target_url = data.get('target_url')
    requests_per_second = int(data.get('requests_per_second', 10))
    concurrent_connections = int(data.get('concurrent_connections', 5))
    
    if not target_url:
        return jsonify({'error': 'Target URL is required'}), 400
    
    with is_running_lock:
        if is_running:
            return jsonify({'error': 'Request generator is already running'}), 400
        
        try:
            # Initialize request sender
            request_sender = RequestSender(
                target_url=target_url,
                requests_per_second=requests_per_second,
                concurrent_connections=concurrent_connections,
                logger=logger,
                socketio=socketio
            )
            
            # Start sending requests
            is_running = True
            success = request_sender.start_sending()
            
            if success:
                logger.log_event(f"Started request generator targeting {target_url}")
                socketio.emit('status_update', {'status': 'running', 'message': 'Request generator started'})
                return jsonify({
                    'message': 'Request generator started successfully',
                    'target_url': target_url,
                    'requests_per_second': requests_per_second,
                    'concurrent_connections': concurrent_connections
                })
            else:
                is_running = False
                return jsonify({'error': 'Failed to start request generator'}), 500
        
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
            logger.log_event("Stopped request generator")
            socketio.emit('status_update', {'status': 'stopped', 'message': 'Request generator stopped'})
            
            return jsonify({'message': 'Request generator stopped successfully'})
        
        except Exception as e:
            return jsonify({'error': str(e)}), 500

@app.route('/stats', methods=['GET'])
def get_stats():
    return jsonify(logger.get_statistics())

@app.route('/reset', methods=['POST'])
def reset_stats():
    logger.reset_statistics()
    return jsonify({'message': 'Statistics reset successfully'})

@socketio.on('connect')
def handle_connect():
    print('Client connected')
    emit('status', {'message': 'Connected to request generator'})

@socketio.on('disconnect')
def handle_disconnect():
    print('Client disconnected')

if __name__ == '__main__':
    print("Starting DoS Request Generator Tool...")
    print("Access the application at: http://localhost:5001")
    socketio.run(app, debug=True, host='0.0.0.0', port=5001)
