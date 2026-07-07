# Module 1 — Traffic Simulator Lab: Complete Analysis

---

## 1. Project Structure

### Folder & File Tree

```
modules/module1/
│
├── app.py                    ← Main Flask server (entry point)
├── request_sender.py         ← HTTP traffic generator engine
├── logger.py                 ← Request statistics & logging
│
├── templates/
│   ├── intro.html            ← Landing / welcome page
│   ├── index.html            ← Attack control panel + real-time graph
│   └── tracker.html          ← Firewall analytics & IP audit dashboard
│
├── .env                      ← Environment variables (PORT, SECRET_KEY)
├── requirements.txt          ← Python dependencies
├── Dockerfile                ← Container definition for deployment
│
└── Sample_web/               ← (Standalone demo, separate Flask app)
    ├── app.py
    └── base.html
```

### How Files Connect

```
Browser
  │
  ▼
intro.html  ──(click "Start Lab")──▶  index.html (Control Panel)
                                           │
                                           │  User clicks "Start"
                                           ▼
                                        app.py  /start  endpoint
                                           │
                                           ├──▶  request_sender.py  (spawns worker threads)
                                           │         │
                                           │         │  HTTP GET to /tracker
                                           │         ▼
                                           │       app.py  /tracker  endpoint
                                           │         │
                                           │         ├──▶  logger.py  (records stats)
                                           │         └──▶  SocketIO  (pushes to browser)
                                           │
                                           └──▶  tracker.html  (receives real-time updates via WebSocket + polling)
```

### Overall Execution Flow (simple terms)

1. User opens the site → sees `intro.html` (explanation page).
2. Clicks **Start Lab** → goes to `index.html` (the attack control panel).
3. User enters a target URL, requests-per-second, and concurrent connections, then clicks **Start**.
4. `index.html` calls `POST /start` on `app.py`.
5. `app.py` creates a `RequestSender` object and starts multiple worker threads.
6. Each worker thread fires HTTP GET requests at the target URL (the `/tracker` endpoint on the same server).
7. Every request that hits `/tracker` is logged by `logger.py` and heuristically analyzed.
8. Real-time updates are pushed back to the browser via **WebSocket (Socket.IO)**.
9. The user can open `tracker.html` to see live firewall analytics, IP behavior, and manually block IPs.

---

## 2. File-by-File Explanation

---

### File: `.env`

- **Purpose:** Stores sensitive/configurable values outside the source code.
- **Role:** Provides the Flask app's port number and secret key at startup.
- **Input:** Edited manually by the developer/deployer.
- **Processing:** Read by Python's `python-dotenv` library at import time using `load_dotenv()`.
- **Libraries Used:**
  - `python-dotenv` — reads `.env` files into `os.environ` so they are accessible via `os.environ.get(...)`.
- **Output:** Environment variables: `PORT=5001`, `SECRET_KEY=default_cybersec_secret_key_1`.
- **Output Sent To:** `app.py`.
- **Why It Is Sent There:** `app.py` reads `PORT` to decide which port to listen on, and `SECRET_KEY` to secure Flask sessions/WebSockets.

---

### File: `requirements.txt`

- **Purpose:** Declares all Python packages the project depends on.
- **Role:** Reproducible dependency installation.
- **Input:** None — it is a static list.
- **Processing:** Run with `pip install -r requirements.txt` during environment setup or Docker build.
- **Libraries Used (and why):**

  | Package | Why Used |
  |---|---|
  | `Flask` | Web framework — routes, templates, HTTP handling |
  | `Flask-SocketIO` | Adds WebSocket (real-time push) support to Flask |
  | `requests` | Used by `request_sender.py` to send HTTP requests |
  | `gevent` | Async concurrency model required by SocketIO in production |
  | `gevent-websocket` | WebSocket support under Gunicorn with Gevent workers |
  | `gunicorn` | Production WSGI/ASGI server |
  | `python-dotenv` | Load `.env` variables |

- **Output:** Installed Python packages in the environment.
- **Output Sent To:** `Dockerfile` (which runs `pip install`) and any developer setting up locally.

---

### File: `Dockerfile`

- **Purpose:** Packages the entire Module 1 app into a portable Docker container for cloud deployment.
- **Role:** Defines the runtime environment, port exposure, and startup command.
- **Input:** `requirements.txt` and all project source files.
- **Processing:**
  1. Starts from `python:3.11-slim` base image.
  2. Sets working directory to `/app`.
  3. Sets environment variables `PYTHONDONTWRITEBYTECODE`, `PYTHONUNBUFFERED`, `PORT=5001`.
  4. Copies and installs `requirements.txt`.
  5. Copies all source files.
  6. Exposes port `5001`.
  7. Starts the app using **Gunicorn** with `GeventWebSocketWorker` (required for WebSocket support).
- **Libraries Used:**
  - `gunicorn` + `geventwebsocket.gunicorn.workers.GeventWebSocketWorker` — production server that handles WebSocket connections properly (unlike the built-in Flask dev server).
- **Output:** A runnable Docker image.
- **Output Sent To:** Cloud deployment platform (e.g., Render, Railway).
- **Why It Is Sent There:** To run the app in an isolated, reproducible, production-ready environment.

---

### File: `logger.py` — `class RequestLogger`

- **Purpose:** Acts as the **in-memory statistics engine** for the traffic generator.
- **Role:** Records every HTTP request made by `request_sender.py`, tracks success/failure counts, response times, and status codes. Provides statistics on demand.
- **Input:** Called by `request_sender.py` after every HTTP request — receives: `success` (bool), `response_code` (int), `response_time` (ms), `target_url`, and optional `error` string.
- **Processing:**
  - Uses a `threading.Lock` to prevent race conditions (since multiple worker threads write concurrently).
  - Maintains `deque` (double-ended queue) structures for capped history (last 1000 response times, last 100 request entries).
  - Calculates: RPS, success rate, avg/min/max response time dynamically.
- **Libraries Used:**
  - `threading.Lock` — prevents data corruption when multiple threads write simultaneously.
  - `collections.deque` — fixed-size rolling buffer that automatically discards old data.
  - `datetime` — timestamps each log entry.
- **Output:** Statistics dictionary via `get_statistics()` — includes total requests, success rate, avg response time, status code breakdown, error types, and recent request history.
- **Output Sent To:** `app.py` (via `GET /stats` endpoint) → consumed by `index.html`.
- **Why It Is Sent There:** `index.html` polls `/stats` every 2 seconds to update its live statistics dashboard and real-time traffic graph.

---

### File: `request_sender.py` — `class RequestSender` + `is_ssrf_safe()`

- **Purpose:** The **core traffic generation engine**. Simulates a DDoS-style HTTP attack by firing multiple concurrent requests at a target server.
- **Role:** Manages worker threads, enforces safety guardrails (SSRF check, reachability check), and sends HTTP requests in a controlled loop.

#### Function: `is_ssrf_safe(url, allow_loopback, server_host)`

- **Input:** Target URL, whether loopback is allowed, and the server's own hostname.
- **Processing:**
  - Parses the URL to extract the hostname.
  - Resolves hostname to IP address using `socket.getaddrinfo()`.
  - Checks: Is it the server's own host? → Allow. Is it a loopback IP? → Allow only locally. Is it a private network IP (RFC 1918: `192.168.x.x`, `10.x.x.x`)? → Allow. Is it a public internet IP? → **Block**.
- **Why:** Prevents the tool from attacking real public websites. It can only target itself or local networks — an **ethical safeguard**.

#### Class: `RequestSender`

- **Input:** `target_url`, `requests_per_second` (capped at 50), `concurrent_connections` (capped at 10), `logger` instance, `socketio` instance.
- **Processing (`start_sending`):**
  1. Calls `is_ssrf_safe()` — if it fails, emits an error to browser and returns `False`.
  2. Calls `_is_server_reachable()` — TCP socket check on the target host/port.
  3. Calculates per-thread delay: `delay = 1.0 / (rps / connections)`.
  4. Spawns `N` worker threads (where N = `concurrent_connections`), each running `_request_worker(delay)`.
- **Processing (`_request_worker`):**
  - Runs a `while self.is_running` loop.
  - Sends `GET` request via `requests.Session` with User-Agent `SecurityDemo-RequestGenerator/1.0`.
  - On success: calls `_log_success()` → updates `logger` and emits `request_update` via SocketIO.
  - On failure: calls `_log_error()`, increments `consecutive_errors`. After `max_retries * 2` consecutive failures, calls `_handle_server_unreachable()` to auto-stop.
  - Sleeps for `delay` seconds between requests.
- **Libraries Used:**
  - `requests` + `requests.Session` — connection-pooled HTTP client; reusing a session is faster than creating new connections.
  - `requests.adapters.HTTPAdapter` — configures the connection pool size.
  - `threading.Thread` — each worker runs in its own thread for true concurrency.
  - `socket` / `ipaddress` — for SSRF safety validation and TCP reachability probe.
  - `urllib.parse.urlparse` — parses URL into host, port, scheme.
- **Output:** Continuous stream of HTTP GET requests to target; emits `request_update` SocketIO events; updates `logger` after each request.
- **Output Sent To:**
  - **Logger:** for stat tracking.
  - **SocketIO → `index.html`:** for real-time log table updates.
  - **`/tracker` endpoint on `app.py`:** the actual HTTP traffic hitting the target.

---

### File: `app.py` — Main Flask Application

- **Purpose:** The **central server** that ties everything together. It serves the UI, exposes control APIs, runs the traffic generator, and also acts as the target endpoint being attacked.
- **Role:** HTTP server, WebSocket server, traffic generator controller, firewall/tracker engine.

#### Key Setup (lines 1–31)

- `gevent.monkey.patch_all()` — patches Python's standard library to be async-compatible with gevent (required for SocketIO to work properly under Gunicorn).
- `load_dotenv()` — loads `.env` variables.
- `Flask(__name__)` + `SocketIO(app)` — creates the web + WebSocket server.
- Global state: `blacklisted_ips` (set), `ip_request_logs` (defaultdict of deques), `is_running` (bool), `logger` (RequestLogger instance).

#### Route: `GET /` → `intro.html`

- Renders the landing/welcome page explaining the lab.

#### Route: `GET /lab` → `index.html`

- Renders the main control panel + stats dashboard.

#### Route: `POST /start`

- **Input:** JSON body: `{ target_url, requests_per_second, concurrent_connections }`.
- **Processing:** Creates a `RequestSender` and calls `start_sending()`. Uses a `Lock` to prevent double-start. Detects if running locally (allows loopback) or on cloud (allows own domain only).
- **Output:** JSON response confirming start; SocketIO `status_update` event to browser.

#### Route: `POST /stop`

- Calls `request_sender.stop_sending()`. Sets `is_running = False`. Emits `status_update` stopped event.

#### Route: `GET /stats`

- Returns `logger.get_statistics()` as JSON to `index.html`.

#### Route: `GET /tracker` or `POST /tracker` — **Dual-Purpose Endpoint**

This is the most complex route. It serves two completely different purposes depending on who calls it:

| Caller | Method | What Happens |
|---|---|---|
| Regular browser (human) | GET | Returns `tracker.html` dashboard |
| Automated script / bot | GET or POST | Acts as the **target endpoint** being attacked |

**Bot detection logic:**
- Checks `User-Agent` header for signatures like `python-requests`, `curl`, `wget`, `securitydemo`.
- If automated or POST: logs the request, checks blacklist, records to tracker stats, broadcasts via SocketIO.

**Firewall (blacklist check):**
- If `client_ip` is in `blacklisted_ips` → returns `403 Access Denied` (BLOCKED).
- Still emits a SocketIO `tracker_update` with `status: 'BLOCKED'`.

**If allowed:**
- Increments `tracker_total_requests`, records timestamp to `ip_request_logs`.
- Calculates rolling RPS (requests in last 5 seconds).
- Emits `tracker_update` SocketIO event to all connected browsers.

#### Route: `GET /tracker/stats`

- **Input:** None.
- **Processing:** For each IP in `tracker_request_counts`, calls `calculate_ip_heuristics()` and compiles the analysis.
- **Output:** JSON with `total_requests`, `requests_per_second`, `ip_analysis` (per-IP risk + reason), `blacklisted_ips`, `recent_requests`.
- **Output Sent To:** `tracker.html` (polled every 1 second by `setInterval`).

#### Function: `calculate_ip_heuristics(timestamps, user_agent)`

- **Purpose:** Bot/DDoS detection engine.
- **Input:** List of request timestamps for an IP, and its User-Agent string.
- **Processing — 3 heuristics:**

  1. **User-Agent Check:** If UA contains `python-requests`, `curl`, `wget`, `securitydemo`, `urllib` → `High` risk.
  2. **Request Interval Standard Deviation:** If the IP has ≥5 requests, computes the time between consecutive requests. If `std_dev < 0.08` (very consistent, machine-like) AND `mean_interval < 0.8s` → `High` risk (bots hit at perfectly regular intervals).
  3. **Rate Check:** If RPS > 8 → `Medium` risk.

- **Output:** Tuple `(risk_level, reason_string)` — e.g., `("High", "Automated bot behavior: Consistent request intervals (std dev: 0.021s).")`

#### Routes: `/tracker/blacklist`, `/tracker/unblacklist`, `/tracker/reset`

- **Blacklist:** Adds IP to `blacklisted_ips` set. Emits `firewall_update` via SocketIO.
- **Unblacklist:** Removes IP from `blacklisted_ips`.
- **Reset:** Clears all tracker state (counts, timestamps, history, blacklist).

#### SocketIO Event: `connect`

- When any browser connects via WebSocket, emits a welcome message.

- **Libraries Used in `app.py`:**

  | Library | Why Used |
  |---|---|
  | `gevent.monkey` | Async patch so SocketIO works under Gunicorn |
  | `Flask` | Web framework — routes, render templates |
  | `flask_socketio.SocketIO` | Real-time WebSocket communication to browser |
  | `threading.Lock` | Thread-safe writes to shared global state |
  | `collections.defaultdict` | Auto-initializes dicts for per-IP tracking |
  | `collections.deque` | Fixed-size rolling buffer for timestamps/history |
  | `math.sqrt` | Used in standard deviation calculation for heuristics |
  | `dotenv.load_dotenv` | Loads `.env` config |

---

### File: `templates/intro.html`

- **Purpose:** Landing page — explains what Module 1 does before the user enters the lab.
- **Role:** Onboarding. Shows lab objective and step-by-step instructions.
- **Input:** None — static HTML rendered by Flask's `render_template('intro.html')`.
- **Processing:** None — pure HTML/CSS display.
- **Output:** Web page with a single **"Start Lab Session"** button linking to `/lab`.
- **Output Sent To:** User's browser; when clicked, navigates to `index.html`.

---

### File: `templates/index.html` — Attack Control Panel

- **Purpose:** The main interactive dashboard where the user controls the traffic generator.
- **Role:** UI for setting parameters (target URL, RPS, connections), starting/stopping traffic, and viewing real-time stats and graph.
- **Input:**
  - User input (target URL, RPS, concurrent connections).
  - SocketIO `request_update` events pushed from server.
  - Polling `GET /stats` every 2 seconds.
- **Processing (JavaScript):**
  - `startGenerator()`: Collects form values, calls `POST /start`, updates status indicator.
  - `stopGenerator()`: Calls `POST /stop`.
  - `resetStats()`: Calls `POST /reset`, clears table and counters.
  - `socket.on('request_update')`: Adds a new row to the request log table and updates stats.
  - `updateTrafficGraph()`: Fetches `/stats` and appends a new data point to Chart.js line graph.
  - Auto-fills target URL to `window.location.origin + /tracker` on page load.
- **Libraries Used (CDN):**
  - `Socket.IO (v4)` — connects to backend WebSocket to receive real-time request events.
  - `Chart.js` — renders the animated real-time traffic graph (line chart, Req/Sec over time).
  - `chartjs-adapter-date-fns` — date/time axis formatting for Chart.js.
  - `chartjs-plugin-zoom` — allows zooming in/out on the traffic graph.
- **Output:** Displays live request log table, stat cards (total requests, success rate, RPS, avg response time), and an animated line chart.
- **Output Sent To:** The user (visual feedback) and back to `app.py` via fetch() calls.

---

### File: `templates/tracker.html` — Firewall Analytics Dashboard

- **Purpose:** Shows the server's perspective — what traffic is hitting `/tracker`, per-IP analysis, and firewall controls.
- **Role:** Security monitoring interface + manual firewall panel.
- **Input:**
  - Polls `GET /tracker/stats` every 1 second via `setInterval(fetchStats, 1000)`.
  - SocketIO events (implied via backend emit, though tracker uses polling as primary method).
- **Processing (JavaScript):**
  - `fetchStats()`: Fetches `/tracker/stats`, renders:
    1. Total request count + current RPS.
    2. Per-IP behavior table: source IP, request count, RPS, risk badge (Low/Medium/High), heuristic reason, Block/Allow button.
    3. Blacklisted IPs table with Unblock buttons.
    4. Live security log stream (last 20 requests with ALLOWED/BLOCKED status).
  - `blacklistIp(ip)`: Calls `POST /tracker/blacklist` with IP.
  - `unblacklistIp(ip)`: Calls `POST /tracker/unblacklist` with IP.
  - Manual block: Text input + "Block IP" button for manually entering an IP.
  - Event delegation on `document` for dynamically generated Block/Allow buttons.
- **Libraries Used:** None (pure vanilla JS + fetch API). No external JS libraries needed.
- **Output:** Live-updating table of active IPs, risk assessment badges, firewall rules, and request stream.
- **Output Sent To:** The security analyst/user viewing the page.

---

## 3. Technical Questions & Answers

---

### Q1: What does Module 1 demonstrate at a high level?

**A:** Module 1 is a **Traffic Simulator Lab** that demonstrates:
1. Multithreaded HTTP traffic generation (simulating a DDoS-like attack).
2. Real-time request tracking on the server side.
3. Bot detection using heuristics (User-Agent + statistical analysis).
4. A manual firewall — operators can blacklist IPs that are detected as bots.

All of this happens on a single Flask server that simultaneously acts as the attacker (traffic generator) and the target (tracker endpoint).

---

### Q2: What is the role of `request_sender.py`?

**A:** It is the **traffic generation engine**. It creates multiple worker threads — each thread sends HTTP GET requests in a loop to the target URL at a controlled rate. It enforces:
- SSRF safety (only allows local/private targets).
- Rate caps (max 50 RPS, max 10 concurrent connections).
- Auto-stop if the target becomes unreachable after repeated failures.

---

### Q3: What is SSRF and how does this project prevent it?

**A:** **SSRF (Server-Side Request Forgery)** is when an attacker tricks a server into making HTTP requests to unintended internal or external systems.

This project prevents it via the `is_ssrf_safe()` function:
- It resolves the target URL to an IP address.
- It **blocks all public internet IPs**.
- It **only allows** loopback (localhost), private RFC 1918 subnets (e.g., `192.168.x.x`), or the server's own deployed hostname.
- If the check fails, `start_sending()` returns `False` and no threads are spawned.

---

### Q4: How does the `/tracker` route work as both a web page and an API endpoint?

**A:** The route detects the type of client:
- If it receives a `GET` from a regular browser (no automated User-Agent), it returns `tracker.html`.
- If it receives a `POST`, or if the User-Agent contains keywords like `python-requests`, `curl`, `securitydemo`, it treats it as an automated request — logs it, checks the blacklist, updates stats, and returns a JSON response.

This dual behavior is controlled by the `is_track_event` flag derived from the User-Agent and request method.

---

### Q5: How does the heuristic bot detection work?

**A:** The `calculate_ip_heuristics()` function applies three checks in order:

1. **User-Agent signature** — If the UA string contains `python-requests`, `curl`, `wget`, `urllib`, etc. → immediately flags as `High` risk.
2. **Request interval standard deviation** — Takes the list of request timestamps for an IP, computes the time difference between consecutive requests (intervals), then calculates the standard deviation. If `std_dev < 0.08s` (very consistent, machine-like pattern) AND `mean_interval < 0.8s` → flags as `High` risk. Bots tend to send requests at perfectly regular intervals unlike humans.
3. **Rate check** — If the IP is sending more than 8 requests per second → flags as `Medium` risk.

---

### Q6: Why is `gevent.monkey.patch_all()` called at the very top of `app.py`?

**A:** Flask-SocketIO requires an async-compatible concurrency model to handle multiple WebSocket connections simultaneously. `gevent` provides cooperative multitasking, but it only works if Python's blocking I/O functions (sockets, threads, etc.) are replaced with gevent-compatible versions.

`monkey.patch_all()` does exactly this — it patches the standard library at runtime. It **must** be the very first import, before Flask or SocketIO, so the patching applies everywhere.

---

### Q7: How does real-time data flow from server to browser?

**A:** Via **WebSocket (Socket.IO)**:

1. When a request completes (in `request_sender.py`), `_log_success()` or `_log_error()` calls `socketio.emit('request_update', {...})`.
2. This broadcasts the event to all connected browsers instantly.
3. In `index.html`, `socket.on('request_update', function(data) {...})` receives the event and updates the log table and stats in real time.

The tracker dashboard (`tracker.html`) uses **polling** instead — `setInterval(fetchStats, 1000)` fetches `/tracker/stats` every 1 second.

---

### Q8: Why does the project use `threading.Lock` in both `logger.py` and `app.py`?

**A:** Multiple worker threads (spawned by `RequestSender`) run concurrently and all try to update shared data structures (like `total_requests`, `request_history`, `ip_request_logs`) at the same time.

Without a lock, two threads could read and write the same value simultaneously, causing **race conditions** — corrupted counters or lost data.

`threading.Lock` ensures that only one thread can modify a shared resource at a time. This is called **thread-safe access**.

---

### Q9: What is `collections.deque` and why is it used here?

**A:** `deque` (double-ended queue) is a list-like structure with a `maxlen` parameter. When the buffer is full and a new item is added, the oldest item is **automatically discarded**.

In this project, it is used to maintain:
- Last 1000 response times (for avg/min/max calculations).
- Last 100 request history entries (for the log display).
- Last 20 timestamps per IP (for heuristic interval analysis).
- Last 1000 global tracker timestamps (for RPS calculation).

This prevents unbounded memory growth during long-running attack simulations.

---

### Q10: What limits does the project impose on the traffic generator, and why?

**A:**
- **Max 50 requests per second** (enforced in `RequestSender.__init__` with `min(rps, 50)`).
- **Max 10 concurrent connections** (`min(connections, 10)`).
- **SSRF check** — only local/private targets allowed.
- **Reachability check** — target must be reachable before threads are spawned.
- **Auto-stop** — if consecutive errors exceed `max_retries * 2` (6 errors), the sender stops.

These limits exist because the tool is deployed on a shared cloud platform (e.g., Render). Unrestricted traffic generation could harm third-party systems or violate the platform's terms of service.

---

### Q11: Why is Gunicorn used instead of Flask's built-in dev server?

**A:** Flask's development server is single-threaded and not designed for production. It cannot handle:
- Multiple concurrent WebSocket connections.
- Proper async I/O under gevent.

Gunicorn with `GeventWebSocketWorker` provides:
- Production-grade stability.
- Full WebSocket support.
- Proper async concurrency via gevent.

The Dockerfile command: `gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker --workers 1 --bind 0.0.0.0:$PORT app:app`

---

### Q12: How does the firewall (blacklisting) work end-to-end?

**A:**

1. On `tracker.html`, user clicks **Blacklist IP** next to a suspicious IP.
2. JavaScript calls `POST /tracker/blacklist` with `{ "ip": "x.x.x.x" }`.
3. `app.py` adds the IP to the `blacklisted_ips` Python `set`.
4. The next time a request arrives at `/tracker` from that IP:
   - The code checks `if client_ip in blacklisted_ips`.
   - Returns `403 {"status": "blocked"}` immediately.
   - Emits a SocketIO event so the log shows `BLOCKED`.
5. The dashboard's 1-second poll reflects the blocked status in the live stream.

---

### Q13: What design pattern makes `/tracker` dual-purpose?

**A:** It is a **content negotiation + User-Agent sniffing** pattern.

The route inspects:
- `request.method` — POST always = automated.
- `User-Agent` header — known bot signatures = automated.
- `request.args` — presence of `?bot` query param = automated.

If none of these are true → the request came from a human browser → return HTML page.
Otherwise → treat as an API request, track it, return JSON.

This eliminates the need for a separate `/tracker/endpoint` URL, making the demo cleaner and more realistic.

---

### Q14: What happens if you point the traffic generator at `google.com`?

**A:** It will be blocked. The `is_ssrf_safe()` function resolves `google.com` to a public IP. Public IPs are not loopback and not private (RFC 1918), so the function returns `False`. The `start_sending()` method returns `False`, emits an error event to the browser, and no worker threads are created.

---

### Q15: What is the execution order when a user clicks "Start"?

**A:**

```
User clicks "Start" on index.html
  → JS calls POST /start with JSON params
  → app.py /start handler:
      → is_running check (Lock)
      → creates RequestSender(target_url, rps, connections, logger, socketio)
      → calls request_sender.start_sending()
          → is_ssrf_safe() check → passes
          → _is_server_reachable() check → passes
          → spawns N threads running _request_worker(delay)
              → loop: session.get(target_url, headers={'User-Agent': 'SecurityDemo...'})
                  → app.py /tracker receives it
                      → checks blacklist
                      → records stats to tracker globals
                      → calls socketio.emit('tracker_update')
                  → _log_success() called
                      → logger.log_request(success=True, ...)
                      → socketio.emit('request_update', {...})
                          → index.html receives it via socket.on
                          → addLogEntry(data) → adds row to table
                          → updateStats() → fetches /stats
                          → updateTrafficGraph() → updates Chart.js
              → time.sleep(delay)
              → repeat
  → app.py returns JSON success response
  → JS sets isRunning=True, updates status indicator
```
