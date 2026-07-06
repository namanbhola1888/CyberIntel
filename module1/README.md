# Module 1: Traffic Simulator & Auditing Firewall

This laboratory environment demonstrates multithreaded client traffic generation (load simulation) and client auditing firewall defenses.

## 🚀 Features

* **Multithreaded Generator**: Simulates high-concurrency connection loads with custom rates and worker threads.
* **Firewall Dashboard**: Features an interactive control panel showing real-time statistics and traffic charts.
* **Heuristic Risk Assessor**: Sniﬀs request time distributions and User-Agent headers to detect automated scripts using standard deviation math.
* **Dynamic Access Control**: Allows blacklisting/unblacklisting client IPs instantly to deny requests with a `403 Forbidden` response.
* **Ethical Outbound Safeguards**: Blocks outbound generation targeting public internet sites, restricting tests to loopbacks (`127.0.0.1`) or local subnets.

## ⚙️ Quick Start

### Local Setup
Ensure Python 3.8+ is installed:
```powershell
# Install dependencies
pip install -r requirements.txt

# Run the unified server
python app.py
```
Open **`http://localhost:5001`** in your browser.

### Docker Setup
Verify the container builds and executes locally:
```powershell
# Build image
docker build -t traffic-hub .

# Run container
docker run -p 5001:5001 traffic-hub
```
Open **`http://localhost:5001`** in your browser.
