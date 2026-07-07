# Module 2 — Clipboard Safeguard Sandbox: Complete Analysis

---

## 1. Project Structure

### Folder & File Tree

```
modules/module2/
│
├── app.py                        ← Main Flask server (entry point, cloud-deployed version)
├── .env                          ← Environment variables (PORT, SECRET_KEY)
├── requirements.txt              ← Python dependencies
├── Dockerfile                    ← Container definition for cloud deployment
├── README.md                     ← Setup and usage guide
│
├── templates/
│   └── index.html                ← Full interactive UI (attack + protection + test area)
│
├── images/
│   └── clipboard.png             ← Static image asset
│
└── clipboard_jack/               ← Original local-only development version of the same demo
    ├── app.py                    ← Local-only version (uses pyperclip directly, no fallback)
    ├── templates/
    │   └── index.html            ← Slightly richer visual version of the same UI
    ├── static/
    │   └── style.css             ← Extracted CSS (for standalone local version)
    └── js/
        └── main.js               ← (Empty placeholder — JS is inline in template)
```

> **Note:** `clipboard_jack/` is the **original prototype** built for local desktop environments.
> The root `app.py` + `templates/index.html` is the **production version** refactored for headless cloud servers.
> The `clip/` folder inside `clipboard_jack/` is just a Python virtual environment — not source code.

---

### How Files Connect

```
Browser
  │
  ▼
app.py  GET /  ──────────────────▶  templates/index.html  (rendered and sent to browser)
                                         │
                                         │  User clicks a copy-card
                                         │    → JavaScript writes text to clipboard
                                         │    → setTimeout (1 sec) fires
                                         │    → JavaScript OVERWRITES clipboard with hijacked text
                                         │
                                         ├──(Protection OFF)──▶  simulateMaliciousDownload()
                                         │                         → triggers a file download
                                         │
                                         └──(Protection ON)───▶  showWarning() toast
                                                                   → on paste: intercepts paste event
                                                                   → restores original text

app.py  GET /get_clipboard  ─────▶  Reads system clipboard via pyperclip (local only)
                                    Returns JSON → consumed by index.html (optional)

app.py  POST /check_safety  ─────▶  Compares original text vs. current clipboard
                                    Returns { safe: bool, clipboard_content: str }
                                    → consumed by index.html
```

---

### Overall Execution Flow (Simple Terms)

1. User opens the app → `app.py` serves `templates/index.html`.
2. The page has two panels: **Hijacking Simulation** (attacker side) and **Protection System** (defender side).
3. User clicks a "copy card" (e.g., a Bitcoin address) → JavaScript copies it to the browser clipboard.
4. After **1 second**, JavaScript secretly **overwrites** the clipboard with hijacked text — simulating how malware works in the background.
5. **Scenario A — Protection OFF:** The user pastes into the test area → they get the hijacked text → a malicious file download is triggered → the user sees they were attacked.
6. **Scenario B — Protection ON:** The paste event is intercepted → hijacked text is detected → the original text is restored to both the clipboard and the paste area → a warning toast appears.
7. Optionally, `app.py`'s `/get_clipboard` and `/check_safety` endpoints can perform server-side clipboard comparison (only works locally where `pyperclip` can access the OS clipboard).

---

## 2. File-by-File Explanation

---

### File: `.env`

- **Purpose:** Stores environment-specific configuration outside source code.
- **Role:** Provides the Flask server's port and secret key.
- **Input:** Manually edited by the developer/deployer.
- **Processing:** Read by `python-dotenv`'s `load_dotenv()` call at the top of `app.py`.
- **Libraries Used:**
  - `python-dotenv` — parses `KEY=VALUE` pairs and injects them into `os.environ`.
- **Output:** `PORT=5003`, `SECRET_KEY=default_cybersec_secret_key_2` available in the process environment.
- **Output Sent To:** `app.py`.
- **Why It Is Sent There:** `app.py` reads `PORT` to determine which port to listen on at startup.

---

### File: `requirements.txt`

- **Purpose:** Declares all Python dependencies for the project.
- **Role:** Ensures anyone (or any Docker build) can reproduce the exact same runtime environment.
- **Input:** None — static list.
- **Processing:** Run via `pip install -r requirements.txt`.
- **Libraries Used (and why):**

  | Package | Why Used |
  |---|---|
  | `Flask==3.0.2` | Web framework — serves routes, renders HTML templates |
  | `gunicorn==21.2.0` | Production WSGI server — replaces Flask dev server for cloud |
  | `python-dotenv==1.0.1` | Loads `.env` variables into environment |

  > **Notably absent:** `pyperclip` is NOT in requirements.txt. This is intentional — cloud/headless servers cannot access the OS clipboard, so the production version handles `pyperclip` as an optional import with a fallback.

- **Output:** Installed Python packages.
- **Output Sent To:** `Dockerfile` (uses it during `pip install`) and any local developer.

---

### File: `Dockerfile`

- **Purpose:** Packages Module 2 into a deployable Docker container.
- **Role:** Defines the OS environment, installs dependencies, and specifies how to start the server.
- **Input:** `requirements.txt` and all project files.
- **Processing:**
  1. Base image: `python:3.11-slim` (minimal Python 3.11 Linux environment).
  2. Sets env vars: `PYTHONDONTWRITEBYTECODE=1` (no `.pyc` files), `PYTHONUNBUFFERED=1` (direct stdout), `PORT=5003`.
  3. Copies and installs `requirements.txt`.
  4. Copies all source files.
  5. Exposes port 5003.
  6. Runs: `gunicorn --workers 2 --bind 0.0.0.0:$PORT app:app`
- **Key Difference from Module 1:** Uses **standard Gunicorn** (not the GeventWebSocket variant), because Module 2 has **no WebSocket connections** — it's a simple HTTP + REST API app.
- **Libraries Used:**
  - `gunicorn` — production-grade multi-worker WSGI server.
- **Output:** A Docker image that can be deployed to any container platform.
- **Output Sent To:** Cloud deployment platform (e.g., Render).

---

### File: `app.py` (Root — Production Version)

- **Purpose:** The main Flask server for Module 2. Serves the UI and provides optional server-side clipboard API endpoints.
- **Role:** HTTP server with three routes. Also runs a background clipboard monitoring thread when running locally.

#### Startup Sequence

```python
load_dotenv()                  # Load .env
try:
    import pyperclip           # Try to import pyperclip
    pyperclip_available = True
except ImportError:
    pyperclip_available = False # Gracefully skip on cloud
```

This `try/except` is the **critical design decision** of this module. On cloud servers (Linux headless), `pyperclip` cannot access a clipboard and would crash. The flag `pyperclip_available` gates all clipboard access.

#### Background Thread: `simulate_hijacking()`

- **Runs only if `pyperclip_available` is True (local environment only).**
- Launched as a **daemon thread** so it stops automatically when the main server exits.
- Runs an infinite loop, checking the OS clipboard every **5 seconds** via `pyperclip.paste()`.
- **Hijacking Logic:**
  - If clipboard content has changed since last check **AND** contains the word `"bitcoin"` or `"crypto"` (case-insensitive) → replaces clipboard content with a fake Bitcoin address: `1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa`.
  - Otherwise, just updates `last_copied_text` to track the new content.
- **Why daemon thread?** Daemon threads don't block the program from exiting. If you stop Flask, the thread also stops automatically.

#### Route: `GET /`

- Renders and returns `templates/index.html` to the browser.

#### Route: `GET /get_clipboard`

- **Input:** None (no parameters).
- **Processing:**
  - If `pyperclip_available`: calls `pyperclip.paste()` and returns the clipboard contents.
  - If not available (cloud): returns `{'content': '', 'info': 'pyperclip not supported...'}`.
- **Output:** JSON `{ 'content': '<clipboard text>' }`.
- **Output Sent To:** `index.html` JavaScript (if it calls this endpoint).
- **Why:** Allows the UI to optionally read the server's OS clipboard for comparison.

#### Route: `POST /check_safety`

- **Input:** JSON body `{ 'original': '<text user originally copied>' }`.
- **Processing:**
  - If `pyperclip_available`: reads current clipboard via `pyperclip.paste()`, compares to `original`. Returns `{ 'safe': True/False, 'clipboard_content': '<current>' }`.
  - If not available (cloud): returns `{ 'safe': True, 'clipboard_content': original, 'info': '...' }` — safe fallback since the actual hijacking simulation runs entirely in the browser on cloud.
- **Output:** JSON with `safe` boolean and current clipboard content.
- **Output Sent To:** `index.html` JavaScript.
- **Why:** Lets the frontend verify whether the clipboard was tampered with server-side (only meaningful locally).

- **Libraries Used in `app.py`:**

  | Library | Why Used |
  |---|---|
  | `Flask` | Web framework — routing, template rendering, JSON responses |
  | `python-dotenv` | Load `.env` config |
  | `pyperclip` (optional) | Read/write OS clipboard programmatically (local only) |
  | `threading.Thread` | Run clipboard monitor loop in background without blocking Flask |
  | `time.sleep` | Pause between clipboard polls (every 5 seconds) |
  | `os.environ` | Read `PORT` from environment |

---

### File: `templates/index.html` (Production UI)

- **Purpose:** The complete interactive cybersecurity demo. This is where the actual clipboard hijacking attack and its defense are simulated.
- **Role:** All attack and protection logic runs **entirely in client-side JavaScript** inside this file. The Flask backend is only needed to serve this file and optionally provide clipboard comparison endpoints.
- **Input:**
  - User interactions (clicking copy-cards, toggling protection switch, pasting).
  - No external API calls required for the core demo flow.

#### Key JavaScript Variables

| Variable | Purpose |
|---|---|
| `userOriginalText` | Stores what the user originally copied (before hijacking) |
| `protectionEnabled` | Boolean — tracks whether the protection toggle is ON |
| `hijackTimeout` | Reference to the `setTimeout` timer that performs the hijack |

#### Event 1: Protection Toggle (`protectionToggle.addEventListener('change')`)

- Flips `protectionEnabled` boolean.
- Updates status text to **ON** (green) or **OFF** (red).

#### Event 2: Copy Card Click (`document.querySelectorAll('.copy-card')`)

This is the **attacker simulation sequence**:

```
User clicks card
  → copyToClipboard(textToCopy)          // Write original text to clipboard
  → userOriginalText = textToCopy        // Remember what was copied
  → clearTimeout(hijackTimeout)          // Cancel any pending hijack
  → setTimeout(() => {                   // After 1000ms (1 second)...
       copyToClipboard(hijackedText)     // OVERWRITE clipboard with fake text
       if (protectionEnabled)
           showWarning()                 // Show red toast notification
       else
           simulateMaliciousDownload()   // Trigger fake .exe download
    }, 1000)
```

**Why 1 second delay?** In a real attack, malware runs in the background and silently overwrites the clipboard. The 1-second delay simulates that the replacement happens after the user thinks they've safely copied something.

#### Event 3: Paste Event (`pasteArea.addEventListener('paste')`)

This is the **protection/detection logic**:

```
User presses Ctrl+V
  → intercept the paste event
  → read pastedText from e.clipboardData.getData('text')
  
  IF protection ON AND pastedText === "Haha this is not what you have copied":
      → e.preventDefault()             // Block the malicious paste
      → showWarning()                  // Alert user
      → copyToClipboard(userOriginalText)  // Restore original to clipboard
      → manually insert userOriginalText into textarea
      → show green "Protection active - Original content restored"
      
  ELSE (protection OFF or text is clean):
      → allow normal paste
      → after 100ms, check what was pasted:
          - if hijacked text → show red warning
          - if original text → show green "safe"
```

#### Function: `copyToClipboard(text)`

```javascript
navigator.clipboard.writeText(text)
```

Uses the **modern Clipboard API** (`navigator.clipboard`) — this is a browser-native API, requires HTTPS or localhost. No libraries needed.

#### Function: `simulateMaliciousDownload()`

Demonstrates what an attacker could do after hijacking:
- Creates a hidden `<a>` element with `href = 'data:text/plain;...'` and `download = 'suspicious_file_warning.txt'`.
- Appends it to the DOM, calls `.click()`, then removes it.
- This triggers a browser file download — simulating how malware could execute a payload.

#### Function: `showWarning()`

- Makes the `#warningToast` div visible.
- Auto-hides after 5 seconds using `setTimeout`.

- **Libraries Used (CDN):**

  | Library | Why Used |
  |---|---|
  | Font Awesome 6 | Icons (bug, shield, copy, envelope, money-bill, etc.) |
  | `navigator.clipboard` (browser API) | Write text to clipboard without any library |
  | `e.clipboardData.getData('text')` (browser API) | Read clipboard during paste event |

- **Output:** Interactive web page demonstrating clipboard hijacking and protection.
- **Output Sent To:** The user's browser directly (no further backend processing needed for core demo).

---

### File: `clipboard_jack/app.py` (Local Prototype Version)

- **Purpose:** The **original, simpler version** of the same app, written for local desktop testing where pyperclip is guaranteed to work.
- **Role:** Identical to the root `app.py` but **without** the `pyperclip_available` safety guard — it imports `pyperclip` directly and would crash on a headless server.
- **Key Differences from Root `app.py`:**

  | Aspect | `clipboard_jack/app.py` | Root `app.py` |
  |---|---|---|
  | pyperclip import | `import pyperclip` (direct, crashes on cloud) | `try/except` with fallback |
  | Hijack thread | Always starts | Only starts if pyperclip is available |
  | Error handling | None | Catches exceptions in the monitor loop |
  | Deployment | Local only | Cloud-safe |

- **Processing:** Identical logic — background thread monitors clipboard every 5 seconds, replaces "bitcoin/crypto" text with a fake Bitcoin address.
- **Libraries Used:** `Flask`, `pyperclip`, `threading`, `time`.
- **Output:** Same as root `app.py` — serves UI and clipboard API endpoints.
- **Output Sent To:** `clipboard_jack/templates/index.html`.

---

### File: `clipboard_jack/templates/index.html` (Local UI — Visual Prototype)

- **Purpose:** The original, richer-styled version of the same demo UI.
- **Role:** Functionally **identical** to `templates/index.html` (root). Contains the same copy-card attack, protection toggle, paste intercept, and malicious download simulation.
- **Visual Differences:**
  - Uses a darker "hacker-aesthetic" theme with animated CSS decorations (`@keyframes spin`, `@keyframes pulse`).
  - Uses `Courier New` monospace font throughout for a terminal feel.
  - Uses CSS variables with names like `--hacker-green`, `--dark-bg`, `--darker-bg`.
  - Includes an animated `showNotification()` console log when copying.
  - Slightly more animated hover effects on copy cards (`transform: translateY(-2px)`).
- **JavaScript Logic:** Exactly the same attack/defense flow as the production version.
- **Libraries Used (CDN):** Font Awesome 6.
- **Output:** Interactive demo page — visual prototype used before the production version was simplified.

---

### File: `clipboard_jack/static/style.css`

- **Purpose:** Extracted CSS stylesheet for the local prototype.
- **Role:** Would be referenced by `clipboard_jack/templates/index.html` as a separate file. In practice, the final version inlined all CSS into the HTML template.
- **Note:** The file exists but appears to be a leftover/placeholder from the original design iteration.

---

### File: `clipboard_jack/js/main.js`

- **Purpose:** Placeholder for extracted JavaScript.
- **Role:** Was intended to hold the clipboard hijacking JS logic as a separate file. In the final version, all JavaScript was kept inline in the HTML template for simplicity.
- **Current State:** Empty file — JS lives inline in `index.html`.

---

## 3. Technical Questions & Answers

---

### Q1: What does Module 2 demonstrate?

**A:** Module 2 demonstrates a **Clipboard Hijacking attack** (also known as "pastejacking") and a **client-side defense against it**.

The demo shows:
1. How malware can silently overwrite clipboard contents after a user copies something.
2. A specific real-world attack vector: swapping a legitimate crypto wallet address with the attacker's address.
3. How a protection system can intercept the paste event, detect the tampering, and restore the original content before the user is harmed.

---

### Q2: Where does the actual hijacking happen — server or browser?

**A:** In the **production (cloud) version**, the hijacking happens **entirely in the browser** using JavaScript.

The flow:
1. User clicks a copy card → `navigator.clipboard.writeText(originalText)`.
2. After 1 second, `setTimeout` fires → `navigator.clipboard.writeText(hijackedText)`.

On a **local machine**, there is an additional **server-side component**: `app.py` runs a background thread that uses `pyperclip` to monitor and modify the actual OS clipboard every 5 seconds. This demonstrates how a real malware process would work — running silently in the background.

---

### Q3: What is `pyperclip` and why isn't it in `requirements.txt`?

**A:** `pyperclip` is a Python library that lets Python code **read and write the system clipboard** (`Ctrl+C`/`Ctrl+V` buffer) programmatically.

It is **not in requirements.txt** because:
- Cloud/Linux servers run **headlessly** (no GUI, no clipboard daemon).
- If pyperclip is imported on a headless server, it raises an exception because there is no display or clipboard service.
- The production `app.py` wraps the import in a `try/except` block — if the import fails, `pyperclip_available = False` and all clipboard-related code is skipped gracefully.
- The demo still works on cloud because the core attack/defense runs in JavaScript (browser clipboard), not server-side.

---

### Q4: What is the `try/except` pattern used for in `app.py` and why is it important?

**A:** 
```python
try:
    import pyperclip
    pyperclip_available = True
except (ImportError, Exception):
    pyperclip_available = False
```

This is a **graceful degradation pattern**. It allows the same codebase to run in two environments:
- **Local (GUI):** pyperclip loads → background hijack thread starts → server-side clipboard APIs are active.
- **Cloud (headless):** pyperclip fails → thread doesn't start → APIs return fallback JSON → the frontend demo still works via browser clipboard.

Without this, deploying to cloud would crash the server at startup.

---

### Q5: What is the role of the background daemon thread in `app.py`?

**A:** The `simulate_hijacking()` function runs in a **daemon thread** started at application startup:

```python
hijack_thread = threading.Thread(target=simulate_hijacking)
hijack_thread.daemon = True
hijack_thread.start()
```

It polls the OS clipboard every 5 seconds. If the clipboard content contains `"bitcoin"` or `"crypto"`, it replaces it with a fake Bitcoin address: `1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa`.

**Why daemon=True?** A daemon thread is automatically killed when the main program exits. Without it, the thread would keep the process alive even after Flask shuts down.

**Why 5-second polling?** It mimics how real malware typically runs — checking periodically rather than hooking every clipboard event, to avoid being detected.

---

### Q6: How does the protection system detect clipboard tampering?

**A:** The protection works by **remembering the original text** at the time of copying, then comparing it to what is being pasted.

Step-by-step:
1. When the user clicks a copy card, `userOriginalText` is stored in a JavaScript variable.
2. After 1 second, the hijack overwrites the clipboard with `"Haha this is not what you have copied"`.
3. When the user presses Ctrl+V, the `paste` event fires.
4. The handler reads `e.clipboardData.getData('text')` — the current clipboard content.
5. If `protectionEnabled === true` AND pasted text matches the known hijacked string → `e.preventDefault()` blocks the paste → original text is restored.

---

### Q7: What is `e.preventDefault()` and why is it used in the paste handler?

**A:** `e.preventDefault()` is a JavaScript method that **cancels the default browser behavior** for an event.

In this context:
- The default behavior of a `paste` event is to insert the clipboard content into the textarea.
- By calling `e.preventDefault()`, the malicious clipboard content is **blocked** from being inserted.
- The code then **manually inserts** `userOriginalText` into the textarea instead.

This is the core of the protection: intercept before the content touches the UI.

---

### Q8: What is `navigator.clipboard.writeText()` and how does it differ from `pyperclip`?

**A:** 

| Aspect | `navigator.clipboard.writeText()` | `pyperclip.copy()` |
|---|---|---|
| Environment | Browser (JavaScript) | Python script on desktop |
| Access | Only within the browser tab's scope | Accesses the actual OS clipboard |
| Permissions | Requires HTTPS or localhost | Requires a display/GUI environment |
| Cross-tab | Only affects the browser's clipboard | Affects the whole OS |

In this demo, `navigator.clipboard` is used for the browser-side simulation (always works), while `pyperclip` is used for the server-side OS-level simulation (local only).

---

### Q9: How does `simulateMaliciousDownload()` work?

**A:** It programmatically creates a hidden download link and clicks it:

```javascript
const textLink = document.createElement('a');
textLink.href = 'data:text/plain;charset=utf-8,' + encodeURIComponent(warningMsg);
textLink.download = 'suspicious_file_warning.txt';
textLink.style.display = 'none';
document.body.appendChild(textLink);
textLink.click();
document.body.removeChild(textLink);
```

This triggers the browser's download dialog, simulating how malware could automatically download a malicious file (e.g., `suspicious_file.exe`) when a user pastes hijacked content.

The actual content is harmless text — only the mechanism (auto-download without user intention) is being demonstrated.

---

### Q10: What is the difference between the root `app.py` and `clipboard_jack/app.py`?

**A:**

| Aspect | Root `app.py` | `clipboard_jack/app.py` |
|---|---|---|
| pyperclip import | `try/except` — safe fallback | Direct import — crashes on cloud |
| Thread start | Conditional (`if pyperclip_available`) | Always starts |
| Error handling | `try/except` in monitor loop | None |
| Target environment | Cloud deployment (Render, etc.) | Local desktop only |
| Port | Read from `.env` | Hardcoded 5003 |

`clipboard_jack/app.py` is the **original prototype** written when the app only needed to run locally. The root `app.py` is the **hardened production version** that handles the cloud constraint.

---

### Q11: Why does Module 2 use standard Gunicorn while Module 1 uses GeventWebSocketWorker?

**A:** Because Module 2 has **no WebSockets**.

- Module 1 uses **Socket.IO** for real-time push events (live request logs, tracker updates) → requires Gunicorn + Gevent WebSocket worker.
- Module 2 only has **HTTP REST endpoints** (`/`, `/get_clipboard`, `/check_safety`) and the real-time behavior is handled entirely by browser-side JavaScript → standard Gunicorn with 2 workers is sufficient.

Using `GeventWebSocketWorker` when you don't need it would add unnecessary complexity.

---

### Q12: Why is the `setTimeout` delay set to 1000ms (1 second) for the hijack?

**A:** The 1-second delay serves two purposes:

1. **Realism:** In a real attack, malware doesn't hijack at the exact millisecond you copy. It runs in a background polling loop (like the server-side 5-second poll in `simulate_hijacking()`). The delay simulates a brief window between "copied safely" and "content replaced."

2. **User experience:** It gives the user time to see the copy action succeed before the hijack visually takes effect, making the before/after contrast clear for the demo.

---

### Q13: What are the two attack vectors demonstrated in this module?

**A:**

1. **Browser-level pastejacking (via JavaScript):** A malicious webpage uses `navigator.clipboard.writeText()` inside a `setTimeout` to replace clipboard content after the user copies something. This is a **zero-installation attack** — it requires no malware on the device, just visiting a malicious page.

2. **OS-level clipboard hijacking (via Python/pyperclip):** A background process (`simulate_hijacking()` thread) silently monitors the OS clipboard and replaces crypto-related content. This represents actual **malware** installed on the device (keyloggers, clipboard stealers, crypto hijackers).

---

### Q14: What is the `/check_safety` endpoint used for?

**A:** It provides a **server-side clipboard comparison** API:

- The frontend sends `{ 'original': '<text user copied>' }` to this endpoint.
- The server reads the current system clipboard via `pyperclip.paste()`.
- Compares original vs. current: returns `{ 'safe': True/False, 'clipboard_content': '<current>' }`.

This is useful **locally** to verify if the background thread has already modified the clipboard. On cloud, it always returns `safe: True` because pyperclip is unavailable and the server cannot read the browser's clipboard.

---

### Q15: What happens end-to-end when a user copies a Bitcoin address with protection ON?

**A:**

```
1. User clicks "Payment Request" copy-card
     → navigator.clipboard.writeText("Send payment to: bc1qxy...wlh")
     → userOriginalText = "Send payment to: bc1qxy...wlh"
     → hijackTimeout = setTimeout(..., 1000)

2. After 1 second:
     → navigator.clipboard.writeText("Haha this is not what you have copied")
     → protectionEnabled === true → showWarning() toast appears

3. User presses Ctrl+V in the paste area:
     → paste event fires
     → e.clipboardData.getData('text') === "Haha this is not what you have copied"
     → protectionEnabled === true → e.preventDefault()
     → showWarning() (toast again)
     → navigator.clipboard.writeText(userOriginalText) — restore original
     → manually insert original text into textarea
     → status display: "✓ Protection active - Original content restored" (green)
```

The user gets the **correct original text** despite the hijack attempt.
