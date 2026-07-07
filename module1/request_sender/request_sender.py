import requests
import threading
import time
from datetime import datetime
import socket
from typing import Optional
from urllib.parse import urlparse

class RequestSender:
    def __init__(self, target_url, requests_per_second=10, concurrent_connections=5, logger=None, socketio=None):
        self.target_url = target_url
        self.requests_per_second = requests_per_second
        self.concurrent_connections = concurrent_connections
        self.logger = logger
        self.socketio = socketio
        self.is_running = False
        self._connection_retry_count = 0
        self.max_retries = 3
        self.threads = []
        self.session = requests.Session()
        # Configure session for better performance
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=concurrent_connections,
            pool_maxsize=concurrent_connections,
            max_retries=0
        )
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
        
    def start_sending(self):
        """Start sending requests using threading"""
        # First check if the server is reachable
        if not self._is_server_reachable():
            if self.logger:
                self.logger.log_event(f"Server at {self.target_url} is not reachable. Please start the server first.")
            if self.socketio:
                self.socketio.emit('error', {
                    'message': f"Server at {self.target_url} is not reachable. Please start the server first.",
                    'timestamp': datetime.now().strftime('%H:%M:%S')
                })
            return False
        
        self.is_running = True
        
        # Calculate delay between requests
        delay = 1.0 / self.requests_per_second if self.requests_per_second > 0 else 0.1
        
        # Start worker threads
        for i in range(self.concurrent_connections):
            thread = threading.Thread(
                target=self._request_worker,
                args=(delay,),
                daemon=True,
                name=f"RequestWorker-{i}"
            )
            thread.start()
            self.threads.append(thread)
        
        return True
    
    def stop_sending(self):
        """Stop sending requests"""
        self.is_running = False
        # Wait for threads to finish
        current = threading.current_thread()
        for thread in self.threads:
            if thread is not current:
                thread.join(timeout=1.0)
        self.threads.clear()
        self.session.close()
    
    def _is_server_reachable(self) -> bool:
        """Check if the target server is reachable before starting"""
        try:
            # Parse the URL to get host and port
            parsed = urlparse(self.target_url)
            host = parsed.hostname
            port = parsed.port or (80 if parsed.scheme == 'http' else 443)
            
            # Create a socket and try to connect
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)  # 2 second timeout
            result = sock.connect_ex((host, port))
            sock.close()
            
            return result == 0
        except (ValueError, socket.gaierror, socket.timeout, Exception):
            return False
    
    def _request_worker(self, delay):
        """Worker thread for sending requests"""
        consecutive_errors = 0
        
        while self.is_running:
            try:
                start_time = time.time()
                
                # Send request with timeout
                response = self.session.get(
                    self.target_url, 
                    timeout=5,
                    headers={'User-Agent': 'RequestGenerator/1.0'}
                )
                
                response_time = (time.time() - start_time) * 1000
                consecutive_errors = 0  # Reset error counter on success
                
                # Log success
                self._log_success({
                    'success': True,
                    'status_code': response.status_code,
                    'response_time': response_time
                }, response_time)
                
            except requests.exceptions.RequestException as e:
                response_time = (time.time() - start_time) * 1000
                consecutive_errors += 1
                
                # Determine error type
                error_msg = str(e)
                if isinstance(e, requests.exceptions.Timeout):
                    error_msg = "Timeout"
                elif isinstance(e, requests.exceptions.ConnectionError):
                    error_msg = "Connection error"
                
                # Log error
                self._log_error({
                    'success': False,
                    'error': error_msg,
                    'response_time': response_time
                }, response_time, error_msg)
                
                # Check if we should stop due to consecutive errors
                if consecutive_errors >= self.max_retries * 2:
                    self._handle_server_unreachable()
                    break
            
            # Rate limiting
            time.sleep(delay)
    
    def _handle_server_unreachable(self):
        """Handle when server becomes unreachable during operation"""
        if self.logger:
            self.logger.log_event(f"Server at {self.target_url} became unreachable. Stopping requests.")
        if self.socketio:
            self.socketio.emit('error', {
                'message': f"Server at {self.target_url} became unreachable. Please check the server.",
                'timestamp': datetime.now().strftime('%H:%M:%S')
            })
        self.stop_sending()
    
    def _log_success(self, result, response_time):
        """Log successful request"""
        if self.logger:
            self.logger.log_request(
                success=True,
                response_code=result['status_code'],
                response_time=response_time,
                target_url=self.target_url
            )
        
        if self.socketio:
            self.socketio.emit('request_update', {
                'success': True,
                'status_code': result['status_code'],
                'response_time': round(response_time, 2),
                'timestamp': datetime.now().strftime('%H:%M:%S'),
                'target_url': self.target_url
            })
    
    def _log_error(self, result, response_time, error_msg):
        """Log failed request"""
        if self.logger:
            self.logger.log_request(
                success=False,
                response_code=0,
                response_time=response_time,
                target_url=self.target_url,
                error=error_msg
            )
        
        if self.socketio:
            self.socketio.emit('request_update', {
                'success': False,
                'status_code': 0,
                'response_time': round(response_time, 2),
                'timestamp': datetime.now().strftime('%H:%M:%S'),
                'target_url': self.target_url,
                'error': error_msg
            })