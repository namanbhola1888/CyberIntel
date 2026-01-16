import threading
import time
from datetime import datetime
from collections import deque

class RequestLogger:
    def __init__(self):
        self.lock = threading.Lock()
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.response_times = deque(maxlen=1000)
        self.request_history = deque(maxlen=100)
        self.start_time = None
        self.status_codes = {}
        self.error_types = {}
        
    def log(self, message):
        """Simple log method (added to match RequestSender expectations)"""
        self.log_event(message)
        
    def log_request(self, success, response_code, response_time, target_url, error=None):
        """Log a single request"""
        with self.lock:
            if self.start_time is None:
                self.start_time = time.time()
            
            self.total_requests += 1
            
            if success:
                self.successful_requests += 1
            else:
                self.failed_requests += 1
                
                # Track error types
                if error:
                    self.error_types[error] = self.error_types.get(error, 0) + 1
            
            # Track response codes
            self.status_codes[response_code] = self.status_codes.get(response_code, 0) + 1
            
            # Track response times
            self.response_times.append(response_time)
            
            # Add to request history
            self.request_history.append({
                'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3],
                'success': success,
                'status_code': response_code,
                'response_time': round(response_time, 2),
                'target_url': target_url,
                'error': error
            })
    
    def log_event(self, message):
        """Log a general event"""
        with self.lock:
            self.request_history.append({
                'timestamp': datetime.now().strftime('%H:%M:%S.%f')[:-3],
                'event': message,
                'type': 'system'
            })
    
    def get_statistics(self):
        """Get current statistics"""
        with self.lock:
            current_time = time.time()
            duration = current_time - self.start_time if self.start_time else 0
            
            # Calculate requests per second
            requests_per_second = self.total_requests / duration if duration > 0 else 0
            
            # Calculate success rate
            success_rate = (self.successful_requests / self.total_requests * 100) if self.total_requests > 0 else 0
            
            # Calculate average response time
            avg_response_time = sum(self.response_times) / len(self.response_times) if self.response_times else 0
            
            # Calculate min/max response times
            min_response_time = min(self.response_times) if self.response_times else 0
            max_response_time = max(self.response_times) if self.response_times else 0
            
            return {
                'total_requests': self.total_requests,
                'successful_requests': self.successful_requests,
                'failed_requests': self.failed_requests,
                'success_rate': round(success_rate, 2),
                'requests_per_second': round(requests_per_second, 2),
                'duration': round(duration, 2),
                'avg_response_time': round(avg_response_time, 2),
                'min_response_time': round(min_response_time, 2),
                'max_response_time': round(max_response_time, 2),
                'status_codes': dict(self.status_codes),
                'error_types': dict(self.error_types),
                'recent_requests': list(self.request_history)[-20:]  # Last 20 requests
            }
    
    def reset_statistics(self):
        """Reset all statistics"""
        with self.lock:
            self.total_requests = 0
            self.successful_requests = 0
            self.failed_requests = 0
            self.response_times.clear()
            self.request_history.clear()
            self.start_time = None
            self.status_codes.clear()
            self.error_types.clear()
    
    def get_real_time_stats(self):
        """Get real-time statistics for WebSocket updates"""
        with self.lock:
            current_time = time.time()
            duration = current_time - self.start_time if self.start_time else 0
            requests_per_second = self.total_requests / duration if duration > 0 else 0
            success_rate = (self.successful_requests / self.total_requests * 100) if self.total_requests > 0 else 0
            
            return {
                'total_requests': self.total_requests,
                'successful_requests': self.successful_requests,
                'failed_requests': self.failed_requests,
                'success_rate': round(success_rate, 2),
                'requests_per_second': round(requests_per_second, 2),
                'duration': round(duration, 2)
            }
