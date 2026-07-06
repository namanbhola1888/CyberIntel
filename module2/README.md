# Module 2: Clipboard Safeguard Sandbox

This sandbox models browser clipboard vulnerabilities (pastejacking and address swapping) and demonstrates client-side active shield defenses.

## 🚀 Features

* **Tampering Simulation**: Replicates background clipboard tampering attacks where copy strings are swapped after a short delay.
* **Active Clipboard Shield**: Detects when copied text has been tampered with and automatically restores the original destination text.
* **Malicious File Warning**: Triggers browser warnings to simulate security shields blocking unauthorized script executions.
* **Headless-Safe Server**: The backend is configured to safely bypass Pyperclip requirements on cloud servers (like Render) while remaining fully active for local tests.

## ⚙️ Quick Start

### Local Setup
Ensure Python 3.8+ is installed:
```powershell
# Install dependencies
pip install -r requirements.txt

# Run the sandbox server
python app.py
```
Open **`http://localhost:5003`** in your browser.

### Docker Setup
Verify the container builds and executes locally:
```powershell
# Build image
docker build -t clipboard-safe .

# Run container
docker run -p 5003:5003 clipboard-safe
```
Open **`http://localhost:5003`** in your browser.
