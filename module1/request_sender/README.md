# DoS Request Generator Tool

A web-based request generator tool for educational and testing purposes. This tool simulates DoS-like traffic in a controlled environment to help understand network behavior and test system resilience.

## ⚠️ Important Warning

**This tool is for educational and authorized testing purposes ONLY!**
- Only use on systems you own or have explicit written permission to test
- Do not use for malicious purposes or unauthorized testing
- Respect rate limits and server resources
- Use responsibly and ethically

## Features

- 🎯 **Target Configuration**: Specify any localhost or authorized target URL
- ⚡ **High Performance**: Asynchronous requests using aiohttp for maximum efficiency
- 🔧 **Configurable Parameters**: 
  - Requests per second (1-1000)
  - Concurrent connections (1-100)
- 📊 **Real-time Statistics**:
  - Total requests sent
  - Success/failure rates
  - Average response times
  - Requests per second metrics
- 📋 **Live Request Log**: Real-time table showing individual request details
- 🌐 **Web Interface**: Modern, responsive web UI
- 🔄 **WebSocket Updates**: Real-time updates without page refresh

## Installation

1. **Clone or download the project files**

2. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the application**:
   ```bash
   python app.py
   ```

4. **Access the web interface**:
   Open your browser and go to: `http://localhost:5000`

## Usage

### Starting the Request Generator

1. **Enter Target URL**: Input the target server URL (e.g., `http://192.168.1.50:8000/`)
2. **Configure Parameters**:
   - **Requests per Second**: How many requests to send per second (default: 10)
   - **Concurrent Connections**: Number of simultaneous connections (default: 5)
3. **Click "Start"**: Begin sending requests to the target
4. **Monitor Statistics**: Watch real-time metrics and request logs
5. **Click "Stop"**: Stop the request generator when done

### Understanding the Statistics

- **Total Requests**: Total number of requests sent since start
- **Success Rate**: Percentage of successful requests (HTTP 2xx responses)
- **Req/Sec**: Current requests per second rate
- **Avg Response**: Average response time in milliseconds

### Request Log

The request log shows:
- **Time**: When the request was sent
- **Status**: Success (✅) or Failed (❌)
- **Code**: HTTP response code
- **Response Time**: How long the request took
- **Target**: The target URL
- **Error**: Error message if the request failed

## Technical Architecture

### Backend Components

- **Flask Application** (`app.py`): Main web server with REST API endpoints
- **Request Sender** (`request_sender.py`): Asynchronous HTTP request engine
- **Logger** (`logger.py`): Thread-safe statistics tracking and logging
- **WebSocket Support**: Real-time updates via Flask-SocketIO

### Frontend Components

- **Modern Web UI**: Responsive HTML5/CSS3/JavaScript interface
- **Real-time Updates**: WebSocket connection for live statistics
- **Interactive Controls**: Start/stop/reset functionality

### Key Technologies

- **Backend**: Flask, Flask-SocketIO, aiohttp, asyncio
- **Frontend**: HTML5, CSS3, JavaScript, Socket.IO
- **Concurrency**: Async/await patterns with threading support

## API Endpoints

- `GET /`: Main web interface
- `POST /start`: Start the request generator
- `POST /stop`: Stop the request generator
- `GET /stats`: Get current statistics
- `POST /reset`: Reset all statistics

## Configuration Options

### Request Parameters

- **Requests per Second**: 1-1000 (recommended: 10-100 for testing)
- **Concurrent Connections**: 1-100 (recommended: 5-20 for most scenarios)

### Target URLs

- Local development servers: `http://localhost:8000/`
- Local network targets: `http://192.168.1.50:8000/`
- Any authorized HTTP/HTTPS endpoint

## Safety Features

- Input validation for all parameters
- Rate limiting controls
- Clear warning messages
- Responsible use guidelines
- Local network targeting recommendations

## Troubleshooting

### Common Issues

1. **"Target URL is required"**: Make sure to enter a valid URL with protocol (http:// or https://)

2. **Connection errors**: Ensure the target server is running and accessible

3. **High error rates**: The target server might be overwhelmed or have rate limiting

4. **WebSocket connection issues**: Try refreshing the page or check firewall settings

### Performance Tips

- Start with lower request rates (10-50 req/sec) and increase gradually
- Monitor the target server's resource usage
- Use appropriate concurrent connection limits
- Consider network bandwidth limitations

## Educational Use Cases

- **Load Testing**: Test how applications handle traffic spikes
- **Network Analysis**: Understand network behavior under load
- **Security Research**: Study DoS protection mechanisms
- **Performance Optimization**: Identify bottlenecks and optimization opportunities

## Legal and Ethical Considerations

- Always obtain proper authorization before testing
- Respect terms of service and usage policies
- Do not exceed reasonable resource limits
- Use for constructive purposes only
- Report vulnerabilities responsibly

## License

This tool is provided for educational purposes. Use responsibly and in accordance with applicable laws and regulations.

---

**Remember**: With great power comes great responsibility. Use this tool ethically and legally!
