# CyberIntel Toolkit

This repository contains two main modules used to demonstrate cybersecurity concepts: a web traffic simulator and a clipboard hijacking sandbox.

## Project Structure

### Module 1: Traffic Simulator & Tracker
A Python Flask application that generates and monitors HTTP requests.
- **Request Sender:** An interface to set target URLs and send concurrent requests.
- **Tracker Dashboard:** A real-time dashboard using Socket.IO and Chart.js to track incoming requests, response times, and success rates.
- **To run locally:** `cd module1`, `pip install -r requirements.txt`, and run `python app.py`. The dashboard runs on port 5001.

### Module 2: Clipboard Hijacker Sandbox
A client-side demonstration showing how copied text can be intercepted.
- **Hijacking Demo:** Automatically replaces copied text with a different string to simulate a malicious script.
- **Protection Toggle:** Demonstrates a defensive mechanism that checks the clipboard before a paste event and restores the original text if tampering is detected.
- **To run locally:** `cd module2` and open `templates/index.html` in a web browser, or use `python -m http.server 5003`.

## Disclaimer
This project is built strictly for educational purposes. Do not use this tool against unauthorized systems.
