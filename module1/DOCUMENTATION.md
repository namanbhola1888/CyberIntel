# Module 1 — Traffic Simulator & Heuristic Auditing Firewall: Technical Documentation

## 1. Project Overview & Objectives

Module 1 is a self-contained cybersecurity laboratory that demonstrates **how application-layer HTTP traffic floods work** and **how a server detects, audits, and mitigates automated bot traffic in real time**.

Instead of requiring separate attacker and victim deployments, Module 1 consolidates both roles inside a single Python Flask application (`app.py`, default port `5001`):

1. **Attacker / Traffic Generator Side (`/lab` + `RequestSender` + `RequestLogger`):** Lets a user configure a target URL, request rate (capped at 50 RPS), and concurrent connections (capped at 10 worker threads) to simulate concurrent HTTP traffic and watch live response latency and throughput charts.
2. **Victim / Auditing Firewall Side (`/tracker` + Heuristic Engine):** Receives incoming requests, distinguishes automated scripts from human browser visits, tracks per-IP behavior using rolling time windows, computes a heuristic bot-risk score (`Low`, `Medium`, `High`), and lets an analyst dynamically blacklist or unblacklist client IPs (`403 Forbidden`).

### Evolution Inside `module1/`
The repository preserves how Module 1 evolved from a two-server local prototype into a cloud-ready container:
- **Earlier Two-Server Prototype (`request_sender/` + `Sample_web/`):** Originally, `request_sender/app.py` (port `5001`) generated requests against a separate target server `Sample_web/app.py` (port `5008`). Earlier dependencies in `request_sender/requirements.txt` and `request_sender/README.md` referenced `aiohttp`/`eventlet`, while `request_sender/request_sender.py` used `requests.Session` + `threading` without SSRF checks or rate caps.
- **Unified Production Module (`module1/` root):** Combines both services into `module1/app.py`, fixes the per-thread delay formula so aggregate RPS matches user configuration, adds `is_ssrf_safe()` and cloud rate caps, introduces `calculate_ip_heuristics()` and IP blacklisting, and packages the app in `Dockerfile` using Gunicorn + `GeventWebSocketWorker`.

---

## 2. System Architecture & Component Responsibilities

Module 1 uses a **single-process, multithreaded (gevent-cooperative) monolith** architecture. A single Gunicorn worker is used intentionally because all generator controls, statistics buffers, IP logs, and firewall rules live in shared in-memory Python data structures.

### Component Responsibilities

| Component | File(s) | Responsibility in the Overall System |
|---|---|---|
| **Web & WebSocket Server** | `app.py` | Serves the three UI pages (`/`, `/lab`, `/tracker`), exposes REST control/analytics APIs, runs the dual-purpose `/tracker` target endpoint, evaluates bot heuristics, enforces the IP blacklist, and broadcasts Socket.IO events. |
| **Traffic Generation Engine** | `request_sender.py` (`RequestSender`, `is_ssrf_safe`) | Enforces SSRF/ethical destination checks and TCP reachability, maintains a pooled `requests.Session`, spawns daemon worker threads to send concurrent `GET` requests at controlled intervals, and auto-stops on repeated connection failures. |
| **Statistics Engine** | `logger.py` (`RequestLogger`) | Provides thread-safe (`threading.Lock`) rolling metrics (`deque` buffers) for the traffic generator: total/success/failure counts, status code distribution, error breakdown, min/avg/max latency, and recent request logs. |
| **Onboarding UI** | `templates/intro.html` | Introduces the lab workflow and routes users to `/lab`. *(Note: its text refers to `/tracker/endpoint`, while the actual route implemented in `app.py` and `index.html` is `/tracker`.)* |
| **Attack Control Panel** | `templates/index.html` | Collects simulation parameters, starts/stops/resets the generator, renders live Chart.js RPS graphs, and streams individual request results via Socket.IO. |
| **Firewall Analytics UI** | `templates/tracker.html` | Polls `/tracker/stats` every second to show global load, live `[ALLOWED]`/`[BLOCKED]` stream, per-IP heuristic risk assessments, and manual/one-click IP blocking controls. |
| **Container Runtime** | `Dockerfile`, `requirements.txt` | Builds a `python:3.11-slim` image running `gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker --workers 1` on `$PORT` (`5001`). |

### System Architecture Diagram

```mermaid
flowchart TD
    Operator["Lab Operator Browser"]
    Analyst["Security Analyst Browser"]

    subgraph Container["Module 1 Docker Container (:5001 - Gunicorn 1 GeventWebSocketWorker)"]
        subgraph FlaskApp["Flask + Flask-SocketIO (app.py)"]
            IntroRoute["GET / -> intro.html"]
            LabRoute["GET /lab -> index.html"]
            CtrlAPI["Control APIs (/start, /stop, /stats, /reset)"]
            TrackerRoute["Dual-Purpose /tracker Endpoint"]
            TrackerAPI["Firewall APIs (/tracker/stats, /blacklist, /unblacklist, /reset)"]
            HeurEngine["Heuristic Engine (calculate_ip_heuristics)"]
            WS["Socket.IO Event Broadcaster"]
        end

        subgraph Workers["Traffic Generator (request_sender.py)"]
            SSRF["is_ssrf_safe() + TCP Probe"]
            Pool["N Daemon Worker Threads + requests.Session"]
        end

        subgraph State["Thread-Safe In-Memory State"]
            Logger["RequestLogger (logger.py - Lock + deques)"]
            FWState["Tracker State (tracker_lock, blacklisted_ips, ip_request_logs)"]
        end
    end

    Operator -->|"Open Lab"| IntroRoute
    Operator -->|"Control Panel"| LabRoute
    LabRoute -->|"POST /start, /stop, /reset & GET /stats"| CtrlAPI
    LabRoute <-->|"Socket.IO (request_update, status_update, error)"| WS

    CtrlAPI --> SSRF
    SSRF -->|"Valid Local/Private/Self Target"| Pool
    Pool -->|"Record Latency & Status"| Logger
    Pool -->|"Emit request_update"| WS
    Pool -->|"HTTP GET (UA: SecurityDemo-RequestGenerator/1.0)"| TrackerRoute

    TrackerRoute -->|"Check / Update IP Logs & Blacklist"| FWState
    TrackerRoute -->|"Emit tracker_update"| WS
    TrackerAPI --> HeurEngine
    HeurEngine --> FWState

    Analyst -->|"GET /tracker (Browser)"| TrackerRoute
    Analyst -->|"Poll 1s GET /tracker/stats & POST /tracker/blacklist"| TrackerAPI
```

---

## 3. Data Flow & Step-by-Step Working

### Data Flow Diagram (DFD)

```mermaid
flowchart LR
    Operator["External Entity: Lab Operator"]
    Analyst["External Entity: Security Analyst"]

    P1(("1.0 Generator Controller\n(/start, /stop, /reset)"))
    P2(("2.0 Safety & Reachability Guard\n(is_ssrf_safe + TCP Check)"))
    P3(("3.0 Worker Thread Pool\n(RequestSender)"))
    P4(("4.0 Target & Firewall Gate\n(/tracker)"))
    P5(("5.0 Heuristic Analyzer\n(/tracker/stats)"))

    D1[("D1: RequestLogger\n(total/success/fail counts,\nresponse_times deque[1000],\nrequest_history deque[100])")]
    D2[("D2: Tracker & Firewall Store\n(blacklisted_ips set,\nip_request_logs deque[20],\ntracker_request_history deque[100])")]

    Operator -->|"target_url, RPS, connections"| P1
    P1 -->|"Validated parameters"| P2
    P2 -->|"Blocked / unreachable error"| Operator
    P2 -->|"Approved target"| P3

    P3 -->|"HTTP GET + SecurityDemo UA"| P4
    P3 -->|"Latency, status code, error"| D1
    P3 -->|"request_update WebSocket push"| Operator
    D1 -->|"Aggregated JSON (/stats)"| Operator

    P4 -->|"Check IP against blacklist"| D2
    P4 -->|"200 JSON or 403 Blocked"| P3
    P4 -->|"Append timestamp & request log"| D2

    D2 -->|"Timestamps & latest User-Agent"| P5
    P5 -->|"IP risk levels, RPS, stream"| Analyst
    Analyst -->|"POST /tracker/blacklist or /unblacklist"| P4
```

### Step-by-Step Execution Flow (With Practical Example)

Consider a concrete run where a user enters `target_url = "https://loadtest-00i2.onrender.com/tracker"`, `requests_per_second = 10`, and `concurrent_connections = 5`, then clicks **Start**.

#### Phase 1: Onboarding & Configuration
1. The user opens `/` and sees `intro.html`, then clicks **Start Lab Session** to open `/lab` (`index.html`).
2. On page load, JavaScript automatically fills the **Target URL** field using `${window.location.origin}/tracker` so the lab points to itself regardless of whether it runs on `localhost:5001` or Render.
3. Clicking **Start** sends `POST /start` with JSON `{ target_url, requests_per_second: 10, concurrent_connections: 5 }`.

#### Phase 2: Guardrails & Thread Initialization
4. `app.py` checks `is_local = os.environ.get('RENDER') is None` (allowing `localhost`/`127.0.0.1` only locally, while passing `server_host=request.host` so cloud self-targeting is allowed) and acquires `is_running_lock` so two simulations cannot run simultaneously.
5. `RequestSender` caps the inputs (`min(rps, 50)`, `min(connections, 10)`) and mounts an `HTTPAdapter` connection pool sized to `5` connections.
6. Before spawning threads, `start_sending()` runs two pre-flight checks:
   - **SSRF & Ethical Check (`is_ssrf_safe`):** Confirms the hostname matches `server_host` or resolves via DNS (`socket.getaddrinfo`) to an RFC 1918 private IP (or loopback locally). Public targets such as `https://google.com` are rejected immediately with an `error` Socket.IO event and HTTP `500`.
   - **TCP Reachability Probe (`_is_server_reachable`):** Opens a 2-second TCP socket to the target host and port. If refused or timed out, startup aborts cleanly.
7. Once validated, `RequestSender` computes the per-worker delay:
   $$\text{delay} = \frac{1.0}{10 / 5} = 0.5\text{ seconds per thread}$$
   It spawns `5` daemon threads (`RequestWorker-0` through `RequestWorker-4`), each sending roughly `2` requests/sec for an aggregate of ~`10` requests/sec, and `app.py` emits `status_update` (`running`).

#### Phase 3: Concurrent Traffic Generation & Dual-Purpose `/tracker` Processing
8. Each worker calls `self.session.get(target_url, timeout=4, headers={'User-Agent': 'SecurityDemo-RequestGenerator/1.0'})`.
9. When `/tracker` receives a request, it extracts the real client IP (reading the first entry in `X-Forwarded-For` behind reverse proxies, or `request.remote_addr` locally) and inspects whether the caller is a **human browser** or **automated script**:
   - A browser opening `/tracker` in a new tab sends a standard `GET` without automation headers → Flask renders `tracker.html`.
   - `RequestSender`'s `GET` carries `SecurityDemo-RequestGenerator/1.0` (matching `is_track_event`) → Flask handles it as tracked traffic:
     - **If IP is not blacklisted:** Increments `tracker_total_requests` and per-IP counts, appends the Unix timestamp to `ip_request_logs[client_ip]` (last 20 timestamps) and `tracker_request_timestamps` (last 1000), logs an `ALLOWED` entry, emits `tracker_update` over Socket.IO, and returns `200 {"status": "tracked"}`.
10. Back in the worker thread, `RequestSender` measures elapsed milliseconds, updates `RequestLogger` under `self.lock`, and emits `request_update` to `index.html`.
11. If the target becomes unreachable (`Timeout` or `ConnectionError`) for `6` consecutive attempts (`max_retries * 2`), the worker triggers `_handle_server_unreachable()`, emits an `error` event, and stops the pool.

#### Phase 4: Real-Time Heuristic Auditing & Firewall Blocking
12. Meanwhile, `tracker.html` polls `GET /tracker/stats` every `1000ms`. For each IP, `calculate_ip_heuristics()` runs three ordered checks:
    - **Check 1 (User-Agent Signature):** If UA contains `python-requests`, `securitydemo`, `urllib`, `curl`, or `wget` → **`High` risk**.
    - **Check 2 (Timing Regularity):** Once $\ge 5$ timestamps exist for that IP, it computes inter-request intervals $\Delta t_i$, mean interval $\mu$, and standard deviation $\sigma$. Because bots sleep for fixed intervals (here ~`0.5s` per worker, or even tighter across threads), if $\sigma < 0.08\text{s}$ and $\mu < 0.8\text{s}$ → **`High` risk** even if the User-Agent is spoofed.
    - **Check 3 (Request Rate):** If the 3-second rolling rate exceeds `8.0` Req/Sec → **`Medium` risk**; otherwise **`Low` risk**.
13. When the analyst clicks **Blacklist IP** next to the offending IP, `tracker.html` posts `{ ip }` to `POST /tracker/blacklist`, adding it to Python's `blacklisted_ips` set.
14. Every subsequent worker `GET /tracker` from that IP hits the blacklist check first, records a `BLOCKED` entry in `tracker_request_history`, and immediately returns HTTP `403 {"status": "blocked", "message": "Access Denied: IP Blacklisted."}`.
15. On `/lab`, the request log table begins showing status code `403` in the **Code** column, while `/tracker` shows `[BLOCKED]` entries in the Live Security Stream. *(Note: `RequestSender` marks any completed HTTP response—including `403`—with `success: True` in `RequestLogger` because no network exception occurred, while displaying the `403` status code visibly in the table.)*

### Sequence Diagram

```mermaid
sequenceDiagram
    actor User as Lab Operator (/lab)
    participant LabUI as index.html
    participant App as app.py
    participant Sender as RequestSender (5 Threads)
    participant Logger as RequestLogger
    participant TrackerUI as tracker.html (/tracker)

    User->>LabUI: Set 10 RPS, 5 Threads & click Start
    LabUI->>App: POST /start (JSON)
    App->>Sender: start_sending()
    Sender->>Sender: is_ssrf_safe() & TCP connect_ex()
    Sender->>Sender: Spawn 5 daemon threads (delay = 0.5s each)
    App-->>LabUI: 200 OK + Socket.IO status_update(running)

    loop Every ~0.5s per worker thread
        Sender->>App: GET /tracker (UA: SecurityDemo-RequestGenerator/1.0)
        alt Client IP not in blacklisted_ips
            App-->>Sender: 200 JSON (tracked)
            App-->>TrackerUI: Socket.IO tracker_update (ALLOWED)
        else Client IP in blacklisted_ips
            App-->>Sender: 403 JSON (blocked)
            App-->>TrackerUI: Socket.IO tracker_update (BLOCKED)
        end
        Sender->>Logger: log_request(success, status_code, latency_ms)
        Sender-->>LabUI: Socket.IO request_update
    end

    par Lab Stats & Graph Refresh
        LabUI->>App: GET /stats (on request_update & every 2s)
        App->>Logger: get_statistics()
        Logger-->>LabUI: JSON metrics -> update stat cards & Chart.js
    and Firewall Analytics Refresh
        TrackerUI->>App: GET /tracker/stats (every 1s)
        App->>App: calculate_ip_heuristics() per IP
        App-->>TrackerUI: ip_analysis, blacklisted_ips, recent_requests
    end

    User->>TrackerUI: Click "Blacklist IP"
    TrackerUI->>App: POST /tracker/blacklist { ip }
    App-->>TrackerUI: 200 OK (IP added to blacklisted_ips)
```

### Dual-Purpose `/tracker` & Heuristic Decision Flow

```mermaid
flowchart TD
    InReq["Request arrives at /tracker"] --> GetMeta["Read IP (X-Forwarded-For or remote_addr) & User-Agent"]
    GetMeta --> IsBot{"POST method OR ?bot param OR UA contains\npython-requests / securitydemo / curl / wget / http?"}

    IsBot -->|"No (Human Browser GET)"| ServeHTML["Render tracker.html Dashboard"]
    IsBot -->|"Yes (Simulated Attack Traffic)"| CheckBL{"IP in blacklisted_ips?"}

    CheckBL -->|"Yes"| LogBlk["Append BLOCKED to tracker_request_history"]
    LogBlk --> Resp403["Emit tracker_update & return HTTP 403"]

    CheckBL -->|"No"| LogOk["Increment counters, record timestamp in ip_request_logs"]
    LogOk --> Resp200["Compute 5s RPS, emit tracker_update & return HTTP 200"]

    subgraph Heur["Heuristic Assessment in GET /tracker/stats"]
        S1{"timestamps < 2?"} -->|"Yes"| RLow1["Low: Awaiting sample"]
        S1 -->|"No"| S2{"UA in python-requests, securitydemo, urllib, curl, wget?"}
        S2 -->|"Yes"| RHigh1["High: Automated UA signature"]
        S2 -->|"No"| S3{"timestamps >= 5 AND std_dev < 0.08 AND mean < 0.8s?"}
        S3 -->|"Yes"| RHigh2["High: Machine-regular intervals"]
        S3 -->|"No"| S4{"3s rolling RPS > 8.0?"}
        S4 -->|"Yes"| RMed["Medium: High request rate"]
        S4 -->|"No"| RLow2["Low: Normal behavior"]
    end
```

---

## 4. Complete Frontend Analysis

### Frontend Stack
Module 1 uses **server-rendered Jinja2 HTML templates with inline CSS3 and Vanilla JavaScript**—no bundler, Node runtime, or SPA framework:
- **Pages:** `templates/intro.html`, `templates/index.html`, and `templates/tracker.html`.
- **CDN Libraries (`index.html` only):** `Socket.IO v4.0.1` (`socket.io.js`), `Chart.js`, `chartjs-adapter-date-fns`, `chartjs-plugin-zoom`, and Google Fonts `Inter`.
- **Design System:** GitHub-dark palette (`#0d1117` canvas, `#161b22` cards, `#30363d` borders, `#58a6ff` blue accents, `#238636`/`#3fb950` green active/success states, `#da3633`/`#f85149` red stop/blocked states) with responsive `@media` breakpoints at `1024px` and `480px`.

### Page-by-Page Breakdown & Interactions

1. **`intro.html` (`GET /`)**
   - Displays a centered onboarding card explaining the lab objectives and steps, with a full-width **Start Lab Session** link to `/lab`.

2. **`index.html` (`GET /lab`) — Attack Control Panel**
   - **Navigation & Controls:** Header link opens `/tracker` in a new tab (`target="_blank"`). Form inputs bind `#target-url` (auto-filled to `${window.location.origin}/tracker` on `DOMContentLoaded`), `#requests-per-second` (default `10`), and `#concurrent-connections` (default `5`), alongside **Start**, **Stop**, and **Reset** buttons and a `#status` banner (`Running`/`Stopped`).
   - **Live Metrics & Charting:** Four stat cards (`Total Requests`, `Success Rate`, `Req/Sec`, `Avg Response`) and a Chart.js line chart (`#trafficChart`) retaining up to `20` rolling RPS points with `trafficChart.update("none")` for flicker-free updates.
   - **Request Log Table:** Prepends each incoming `request_update` row (`Time`, `Status`, `Code`, `Response Time`, `Target`, `Error`) and caps the DOM table at `50` rows.
   - **Hybrid Sync Model (WebSocket + Polling):** Uses `socket.on("request_update")` for instant row insertion and immediately triggers `updateStats()` and `updateTrafficGraph()` (`GET /stats`), backed by a `2000ms` `setInterval` fallback while `isRunning` is true.
   - **Observed Frontend Detail:** `index.html` imports `chartjs-plugin-zoom` and `chartjs-adapter-date-fns` and includes `Reset Zoom`, `Zoom In`, and `Zoom Out` buttons (`onclick="resetZoom()"`, `zoomIn()`, `zoomOut()`), though those three helper functions and Chart.js zoom configuration are not defined in the `<script>` block.

3. **`tracker.html` (`GET /tracker`) — Firewall Analytics Dashboard**
   - **Zero-Dependency Vanilla JS:** Uses only the browser `fetch` API—no Chart.js or Socket.IO client script.
   - **Dashboard Sections:**
     - Summary cards for `Total Logged Requests` and `Incoming Traffic Speed`.
     - **Access Control (Firewall Rules):** Manual IP input (`#manual-ip-input`) + **Block IP** button, plus `#blocked-ips-tbody` showing active blocks and **Unblock** buttons.
     - **Live Security Stream:** Displays up to 20 recent requests in reverse chronological order with `[ALLOWED]` / `[BLOCKED]` indicators.
     - **Connection Behavior Auditing:** Table populated from `data.ip_analysis` showing IP, total requests, 3-second RPS, risk badge (`Low`/`Medium`/`High`), heuristic explanation string, and dynamic **Blacklist IP** / **Allow Access** buttons.
   - **Event Delegation Pattern:** Because `fetchStats()` polls `GET /tracker/stats` every `1000ms` and replaces `innerHTML` on both tables, attaching listeners directly to row buttons would cause clicks to drop during DOM swaps. `tracker.html` binds one click listener on `document` that inspects `e.target.classList.contains('btn-block')` / `'btn-unblock'` and reads `data-ip`.

---

## 5. Backend, APIs & State Management

### Exposed Endpoints & Socket.IO Events

| Interface | Method / Type | Purpose |
|---|---|---|
| `/` | `GET` | Serves `intro.html` |
| `/lab` | `GET` | Serves `index.html` |
| `/start` | `POST` | Validates JSON, enforces `is_running_lock`, initializes `RequestSender`, spawns threads |
| `/stop` | `POST` | Stops `RequestSender` threads, clears `is_running`, emits `status_update` |
| `/stats` | `GET` | Returns aggregated `RequestLogger.get_statistics()` JSON |
| `/reset` | `POST` | Clears `RequestLogger` counters and history |
| `/tracker` | `GET` / `POST` | Browser `GET` -> `tracker.html`; Bot/`POST`/`?bot` -> blacklist check, logging, `200`/`403` JSON |
| `/tracker/stats` | `GET` | Runs `calculate_ip_heuristics()` per IP and returns full analytics snapshot |
| `/tracker/blacklist` | `POST` | Adds `{ ip }` to `blacklisted_ips` set |
| `/tracker/unblacklist` | `POST` | Removes `{ ip }` from `blacklisted_ips` set |
| `/tracker/reset` | `POST` | Clears all tracker counts, logs, timestamps, and blacklist *(backend-only; no UI button on `tracker.html`)* |
| Socket.IO Events | Server -> Client | `status`, `status_update`, `request_update`, `error`, `tracker_update`, `firewall_update`, `tracker_reset` |

### Concurrency & Bounded Memory Model
- **Gevent Monkey-Patching:** `gevent.monkey.patch_all()` is executed on lines 1–2 of `app.py` so `threading`, `socket`, and `requests` yield cooperatively inside the Gevent event loop alongside Socket.IO WebSockets.
- **Locking & Fixed-Size Deques:** `RequestLogger` uses `self.lock` with `deque(maxlen=1000)` (response times) and `deque(maxlen=100)` (request log). `app.py` uses `tracker_lock` with `deque(maxlen=20)` per IP (`ip_request_logs`), `deque(maxlen=1000)` for global RPS timestamps, and `deque(maxlen=100)` for `tracker_request_history`. This prevents memory leaks during sustained runs without needing a database.

---

## 6. Technical Decisions, Alternatives & Trade-offs

| Decision | Chosen Implementation | Why Selected | Alternatives Available | Trade-offs & Limitations |
|---|---|---|---|---|
| **Web + Real-Time Stack** | Flask + Flask-SocketIO + Gevent (`GeventWebSocketWorker`) | Lightweight Python routing with instant WebSocket push for live log streaming | FastAPI + native `websockets`; Server-Sent Events (SSE); pure HTTP polling | Requires `gevent.monkey.patch_all()` at process top; cannot scale beyond `--workers 1` without an external Redis message broker |
| **Gunicorn `--workers 1`** | Single worker process in `Dockerfile` | Keeps `RequestLogger`, `is_running`, `ip_request_logs`, and `blacklisted_ips` consistent in one memory space | Multiple workers backed by Redis / SQLite | Throughput is bounded by one OS process, and all analytics/blacklist state resets on container restart |
| **HTTP Client Engine** | `requests.Session` + `HTTPAdapter` + `threading.Thread` | Connection pooling reuses TCP sockets; integrates cleanly with Gevent monkey-patching | `aiohttp` (present in legacy `request_sender/requirements.txt`), `httpx`, `Locust` | Thread sleep timing is slightly jittered under load; `RequestSender` treats `403` responses as completed HTTP requests (`success=True`) rather than failures |
| **SSRF & Rate Guardrails** | `is_ssrf_safe()` + `min(rps, 50)` + `min(connections, 10)` + `RENDER` check | Prevents public cloud instances from being abused as a DDoS proxy against third-party websites while allowing self-audits | Authentication/API keys, static target allowlist | Relies on pre-request DNS resolution (`getaddrinfo`); if `_handle_server_unreachable()` auto-stops threads, `app.py`'s global `is_running` remains `True` until `/stop` is called |
| **Heuristic Bot Detection** | UA matching + inter-arrival $\sigma < 0.08\text{s}$ ($\mu < 0.8\text{s}$) + 3s RPS $> 8.0$ | Deterministic, zero external ML libraries, and yields human-readable security explanations in the dashboard | ML anomaly models (`scikit-learn`), token-bucket rate limiter, CAPTCHA challenges | Easily evaded if a bot randomizes sleep jitter $> 0.08\text{s}$ and spoofs a browser UA; `X-Forwarded-For` can be spoofed unless sanitized by a trusted reverse proxy |
| **UI Polling vs WebSockets** | `index.html` uses Socket.IO + `/stats` polling; `tracker.html` polls `/tracker/stats` every 1s | `/lab` gets instant per-request logs; `/tracker` gets server-computed per-IP heuristic snapshots without complex client-side windowing | Pure Socket.IO push to `tracker.html` (backend already emits `tracker_update`) | `tracker.html` has up to 1s UI refresh latency and leaves `tracker_update` Socket.IO broadcasts unused; `index.html` fires `/stats` on every request update in addition to its 2s interval |

---

## 7. Potential Questions and Answers (Module 1)

### Architecture & Overall Working

**Q1: Walk me through what happens from the moment a user opens Module 1 to when an IP gets blocked.**
- **A:** The user lands on `/` (`intro.html`) and navigates to `/lab` (`index.html`), where JavaScript auto-fills the Target URL as `${origin}/tracker`. Clicking **Start** sends `POST /start` to `app.py`, which instantiates `RequestSender`, verifies SSRF safety and TCP reachability, and spawns up to 10 daemon worker threads. Each thread sends `GET /tracker` requests with `User-Agent: SecurityDemo-RequestGenerator/1.0`, logs metrics to `RequestLogger`, and pushes `request_update` events via Socket.IO. Meanwhile, `/tracker` renders `tracker.html` for browser visitors, which polls `GET /tracker/stats` every 1s. `calculate_ip_heuristics()` flags the traffic as `High` risk, and when the analyst clicks **Blacklist IP** (`POST /tracker/blacklist`), the IP enters `blacklisted_ips` and subsequent worker requests immediately receive `403 Forbidden`.

**Q2: Why did you combine the traffic generator and the target tracker into a single Flask app instead of keeping `request_sender/` and `Sample_web/` separate?**
- **A:** Keeping them separate required running two servers on two ports (`5001` and `5008`), configuring CORS, and deploying two separate cloud services. Unifying both into `module1/app.py` lets a single Docker container on Render host the entire interactive lab out of the box, with `/lab` acting as the client simulator and `/tracker` acting as the audited target endpoint.

**Q3: Why does Module 1's `Dockerfile` strictly configure `--workers 1` in Gunicorn?**
- **A:** All runtime state—`RequestLogger`, `is_running`, `blacklisted_ips`, `ip_request_logs`, and `tracker_request_history`—is stored in process memory, and Socket.IO broadcasts directly from the application process without a Redis message queue. Running multiple Gunicorn workers would isolate memory across processes, causing `/start`, `/stats`, and `/tracker` requests to hit inconsistent states.

### Backend, Security & Concurrency

**Q4: What is SSRF, and how does `is_ssrf_safe()` protect the deployed server?**
- **A:** Server-Side Request Forgery (SSRF) occurs when an attacker tricks a server into sending requests to unintended internal or external destinations. Before starting worker threads, `is_ssrf_safe()` parses the URL, resolves the hostname to IP addresses via `socket.getaddrinfo()`, and blocks all public internet IPs. It allows RFC 1918 private networks (`ip.is_private`), allows loopback (`127.0.0.1`) only when running locally (`RENDER` env var absent), and allows `server_host` so the cloud app can safely test its own `/tracker` endpoint.

**Q5: How does `/tracker` serve a dashboard to humans and act as a target API for bots on the exact same route?**
- **A:** `tracker_page_and_endpoint()` inspects `request.method`, query parameters (`?bot`), and the `User-Agent` header. Standard `GET` requests from regular web browsers do not match automation signatures, so Flask renders `tracker.html`. Any `POST` request, `?bot` query, or automated User-Agent (`python-requests`, `securitydemo`, `curl`, `wget`, `http`) enters the firewall pipeline, logs the hit, and returns JSON (`200` or `403`).

**Q6: How does the heuristic bot detection engine identify automated traffic even if a bot hides its User-Agent?**
- **A:** `calculate_ip_heuristics()` uses three layered checks: first, User-Agent signature matching (`High` risk); second, **inter-arrival timing variance**—once an IP has $\ge 5$ timestamps, it computes the standard deviation $\sigma$ of consecutive request intervals. Because scripts loop on fixed sleeps, if $\sigma < 0.08\text{s}$ and mean interval $\mu < 0.8\text{s}$, it flags `High` risk regardless of User-Agent; third, a 3-second rolling rate check ($> 8.0$ RPS flags `Medium` risk).

**Q7: Why is `gevent.monkey.patch_all()` placed at the very top of `app.py`?**
- **A:** `gevent` provides cooperative multitasking for `GeventWebSocketWorker` and `Flask-SocketIO`, but standard-library modules like `socket`, `threading`, and `time` block the event loop unless monkey-patched before any other module (`Flask`, `SocketIO`, `requests`) imports and caches references to them.

**Q8: How do you prevent race conditions and unbounded memory growth during high-frequency request loops?**
- **A:** Shared mutations in `RequestLogger` and `app.py` are guarded by `threading.Lock` (`self.lock`, `is_running_lock`, `tracker_lock`) so concurrent worker threads and HTTP handlers cannot corrupt counters. Memory is bounded using `collections.deque(maxlen=...)` (`1000` for latencies/global timestamps, `100` for request histories, `20` per IP for heuristic windows), which automatically evicts the oldest entries in $O(1)$ time.

### Frontend, Decisions & Alternatives

**Q9: Why does `tracker.html` use `document`-level event delegation for its Block/Unblock buttons?**
- **A:** `tracker.html` polls `/tracker/stats` every `1000ms` and regenerates the table bodies with `innerHTML`. If event listeners were bound directly to each button, they would be destroyed every second and user clicks occurring mid-refresh could fail. Delegating a single listener to `document` (`e.target.classList.contains('btn-block')`) survives full DOM replacements reliably.

**Q10: Why did you choose `requests.Session` + threads instead of `aiohttp` (which was mentioned in the earlier `request_sender/README.md`)?**
- **A:** Under Gevent monkey-patching, `requests.Session` with `HTTPAdapter` connection pooling already yields cooperatively during network I/O without requiring an `asyncio` event loop bridged across Flask-SocketIO threads. It also simplifies synchronous per-request latency measurement and error counting, which is well within the 50 RPS / 10 connection educational cap. *Alternative:* `aiohttp` or `httpx` AsyncClient would scale better to thousands of RPS in a dedicated load-testing tool.

**Q11: What alternatives exist to in-memory `deque` + `set` storage, and when would you switch?**
- **A:** Replacing Python globals with **Redis** (using sorted sets for sliding-window rate limiting and sets for `blacklisted_ips`) or **PostgreSQL/TimescaleDB** would allow multi-worker Gunicorn scaling (`--workers 4`), persistent firewall rules across restarts, and multi-tenant lab sessions. In-memory structures were chosen here for zero external infrastructure and instant Docker startup.

### Practical Scenarios & Follow-Ups

**Q12: What happens if you run `RequestSender` against an external website like `https://example.com` or a stopped local port?**
- **A:** Targeting `https://example.com` fails `is_ssrf_safe()` because DNS resolves to a public IP, emitting a Socket.IO `error` and returning `500` without spawning threads. Targeting a stopped local port passes `is_ssrf_safe()` (locally) and fails `_is_server_reachable()` during the 2-second TCP socket probe. If the server crashes mid-run, 6 consecutive errors trigger `_handle_server_unreachable()` to terminate the worker pool.

**Q13: If multiple users open the live Render deployment at the same time, what happens?**
- **A:** Because `is_running`, `RequestLogger`, and `blacklisted_ips` are global singletons, all users share the same generator state and Socket.IO broadcast stream—a second user clicking Start receives `400 Request generator is already running` until stopped. Supporting isolated concurrent users would require scoping `RequestSender` and tracker state by a session ID and Socket.IO room.

**Q14: How would an attacker bypass the current heuristic engine, and how would you harden it?**
- **A:** An attacker could spoof a browser `User-Agent` (like Chrome) and add random jitter $> 0.08\text{s}$ between requests at $< 8$ RPS, or forge `X-Forwarded-For` headers to rotate apparent IPs. Hardening it would involve ignoring untrusted `X-Forwarded-For` hops outside the load balancer, tracking TLS/HTTP2 fingerprints or session cookies, and enforcing automatic temporary bans rather than manual-only blacklisting.
