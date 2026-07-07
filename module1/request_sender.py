import requests
import threading
import time
import socket
import ipaddress
from datetime import datetime
from urllib.parse import urlparse

def is_ssrf_safe(url: str, allow_loopback: bool = False, server_host: str = None) -> bool:
    """
    Validates target URL to prevent Server-Side Request Forgery (SSRF)
    and enforces ethical safeguards by blocking traffic to public websites.
    Allows only loopback (localhost), local private network subnets (RFC 1918),
    or the server's own deployed hostname.
    """
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        if not hostname:
            return False
            
        # Allow targeting our own server domain (for cloud deployment target auditing)
        if server_host:
            clean_server_host = server_host.split(':')[0]
            if hostname.lower() == clean_server_host.lower():
                return True
                
        # Resolve hostname to IP addresses
        addr_info = socket.getaddrinfo(hostname, None)
        for info in addr_info:
            ip_str = info[4][0]
            ip = ipaddress.ip_address(ip_str)
            
            # Allow loopback if permitted (for local testing)
            if ip.is_loopback:
                return allow_loopback
                
            # Allow private network testing (like 192.168.x.x)
            if ip.is_private:
                return True
                
        # Block all public web destinations
        return False
    except Exception:
        return False

class RequestSender:
    def __init__(self, target_url, requests_per_second=10, concurrent_connections=5, logger=None, socketio=None, allow_loopback=False, server_host=None):
        self.target_url = target_url
        # Enforce rate capping for cloud deployment safety
        self.requests_per_second = min(requests_per_second, 50)
        self.concurrent_connections = min(concurrent_connections, 10)
        self.logger = logger
        self.socketio = socketio
        self.is_running = False
        self.allow_loopback = allow_loopback
        self.server_host = server_host
        self.max_retries = 3
        self.threads = []
        self.session = requests.Session()
        
        # Configure session connection pool
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=self.concurrent_connections,
            pool_maxsize=self.concurrent_connections,
            max_retries=0
        )
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
        
    def start_sending(self):
        """Start sending requests using worker threads"""
        # 1. Check SSRF / Ethical Safety
        if not is_ssrf_safe(self.target_url, self.allow_loopback, self.server_host):
            msg = f"Ethical Safeguard Active: Outbound traffic to public internet targets is disabled ({self.target_url}). You can only target local simulation interfaces (localhost, 127.0.0.1) or internal RFC 1918 subnets."
            if self.logger:
                self.logger.log_event(msg)
            if self.socketio:
                self.socketio.emit('error', {
                    'message': msg,
                    'timestamp': datetime.now().strftime('%H:%M:%S')
                })
            return False

        # 2. Check Reachability
        if not self._is_server_reachable():
            msg = f"Target server at {self.target_url} is not reachable or timed out."
            if self.logger:
                self.logger.log_event(msg)
            if self.socketio:
                self.socketio.emit('error', {
                    'message': msg,
                    'timestamp': datetime.now().strftime('%H:%M:%S')
                })
            return False
        
        self.is_running = True
        
        # Calculate delay between requests per worker thread
        delay = 1.0 / (self.requests_per_second / self.concurrent_connections) if self.requests_per_second > 0 else 0.5
        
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
        current = threading.current_thread()
        for thread in self.threads:
            if thread is not current:
                thread.join(timeout=0.5)
        self.threads.clear()
        self.session.close()
    
    def _is_server_reachable(self) -> bool:
        """Check if target server is reachable"""
        try:
            parsed = urlparse(self.target_url)
            host = parsed.hostname
            port = parsed.port or (80 if parsed.scheme == 'http' else 443)
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            result = sock.connect_ex((host, port))
            sock.close()
            return result == 0
        except Exception:
            return False
    
    def _request_worker(self, delay):
        """Worker thread loop"""
        consecutive_errors = 0
        while self.is_running:
            try:
                start_time = time.time()
                response = self.session.get(
                    self.target_url, 
                    timeout=4,
                    headers={'User-Agent': 'SecurityDemo-RequestGenerator/1.0'}
                )
                response_time = (time.time() - start_time) * 1000
                consecutive_errors = 0
                
                self._log_success({
                    'success': True,
                    'status_code': response.status_code,
                    'response_time': response_time
                }, response_time)
                
            except requests.exceptions.RequestException as e:
                response_time = (time.time() - start_time) * 1000
                consecutive_errors += 1
                
                error_msg = "Request error"
                if isinstance(e, requests.exceptions.Timeout):
                    error_msg = "Timeout"
                elif isinstance(e, requests.exceptions.ConnectionError):
                    error_msg = "Connection error"
                
                self._log_error({
                    'success': False,
                    'error': error_msg,
                    'response_time': response_time
                }, response_time, error_msg)
                
                if consecutive_errors >= self.max_retries * 2:
                    self._handle_server_unreachable()
                    break
            
            time.sleep(delay)
    
    def _handle_server_unreachable(self):
        msg = f"Target server {self.target_url} became unreachable. Terminating generation sequence."
        if self.logger:
            self.logger.log_event(msg)
        if self.socketio:
            self.socketio.emit('error', {
                'message': msg,
                'timestamp': datetime.now().strftime('%H:%M:%S')
            })
        self.stop_sending()
    
    def _log_success(self, result, response_time):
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
