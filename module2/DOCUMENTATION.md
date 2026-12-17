# Module 2 — Clipboard Hijacking Sandbox: Technical Documentation

## 1. Project Overview & Objectives

Module 2 is an interactive cybersecurity sandbox that demonstrates **clipboard hijacking** (also called *pastejacking* or *clipper malware* attacks) and **active client-side paste-interception defenses**.

Clipboard hijacking targets a common user habit: copying sensitive strings—such as cryptocurrency wallet addresses or email addresses—and trusting that what gets pasted moments later is unchanged. Module 2 models both how attackers silently alter clipboard data and how defensive interception protects the user before tampered content reaches an application:

1. **Client-Side Browser Pastejacking & Active Shield (`templates/index.html`):** Works identically in local browsers and cloud deployments using the browser's `navigator.clipboard` API and `paste` event interception. Clicking a copy card writes legitimate text to the clipboard, then overwrites it after 1 second to simulate a stealth hijack. When **Protection** is `OFF`, pasting exposes the hijacked payload and triggers a simulated malicious file download; when **Protection** is `ON`, the paste listener blocks the tampered string, restores the original text to both the clipboard and textarea, and raises a warning toast.
2. **Optional Local OS-Level Clipper Daemon (`app.py` + `pyperclip`):** When run on a local desktop environment where `pyperclip` is installed and a GUI clipboard service exists, the Flask backend spawns a background daemon thread that polls the host OS clipboard every 5 seconds and swaps strings containing `"bitcoin"` or `"crypto"` with a fake Bitcoin address, while exposing `/get_clipboard` and `/check_safety` endpoints.

### Evolution Inside `module2/`
The repository preserves two iterations of Module 2:
- **Local-Only Prototype (`clipboard_jack/`):** `clipboard_jack/app.py` imported `pyperclip` unconditionally and always started the OS monitor thread, which crashes on headless Linux servers (no X11/Wayland display). Its UI (`clipboard_jack/templates/index.html`) featured a `Courier New` terminal aesthetic with animated CSS background elements, while `static/style.css` and an empty `js/main.js` served as structural placeholders.
- **Headless-Safe Production Version (`module2/` root):** `app.py` wraps `pyperclip` in a graceful-degradation `try/except`, omits `pyperclip` from `requirements.txt`, reads `PORT` (`5003`) from `.env`, simplifies `templates/index.html` into a responsive GitHub-dark UI with mobile-safe textarea insertion fallback, and packages the app in `Dockerfile` using standard multi-worker Gunicorn.

---

## 2. System Architecture & Component Responsibilities

Module 2 uses a **hybrid client-centric architecture**: in cloud deployments, the Flask backend acts as a lightweight HTTP host serving the interactive sandbox (`templates/index.html`) plus safe fallback APIs, while all attack and defense mechanics run inside the user's browser. Locally, the backend adds an OS-level `pyperclip` monitoring loop.

### Component Responsibilities

| Component | File(s) | Responsibility in the Overall System |
|---|---|---|
| **Flask Web Server & Fallback APIs** | `app.py` | Serves `templates/index.html` on `GET /`, detects whether `pyperclip` is usable (`pyperclip_available`), conditionally launches the local OS monitor daemon thread, and exposes `/get_clipboard` and `/check_safety` with cloud-safe fallbacks. |
| **Interactive Attack & Defense UI** | `templates/index.html` | Provides clickable copy cards (Bitcoin payment & email), the Protection `ON`/`OFF` toggle, a 1-second delayed clipboard overwrite simulation, `paste` event interception/restoration, toast alerts, and a simulated file download trigger. |
| **Local Prototype Archive** | `clipboard_jack/` | Preserves the original desktop-only `pyperclip` server and terminal-themed UI prototype. |
| **Container Runtime** | `Dockerfile`, `requirements.txt` | Builds a `python:3.11-slim` container running `gunicorn --workers 2 --bind 0.0.0.0:$PORT app:app` (default port `5003`), intentionally omitting `pyperclip`. |

### System Architecture Diagram

```mermaid
flowchart TD
    User["End User Browser"]

    subgraph Browser["Client-Side Sandbox (templates/index.html)"]
        Cards["Copy Cards (Payment BTC / Email)"]
        Timer["1-Second Hijack Timer (setTimeout)"]
        Toggle["Protection Switch (protectionEnabled)"]
        PasteGuard["Paste Event Listener (#pasteArea)"]
        Feedback["Warning Toast + Status Banner + Simulated Download"]
        ClipAPI["Browser Clipboard (navigator.clipboard & e.clipboardData)"]
    end

    subgraph Container["Module 2 Server (:5003 - Gunicorn 2 Workers / Local Flask)"]
        Routes["HTTP Routes: GET /, GET /get_clipboard, POST /check_safety"]
        Guard{"pyperclip_available?"}
        Daemon["Background Daemon Thread (simulate_hijacking - 5s poll)"]
        Fallback["Headless Fallback JSON Responses"]
    end

    OSClip["Host OS Clipboard (Local Desktop Only)"]

    User -->|"HTTPS GET /"| Routes
    Routes -->|"Renders"| Browser

    User -->|"Click Copy Card"| Cards
    Cards -->|"Write original text"| ClipAPI
    Cards -->|"Schedule 1000ms swap"| Timer
    Timer -->|"Overwrite clipboard"| ClipAPI
    Timer -->|"If Protection OFF"| Feedback
    Timer -->|"If Protection ON"| Feedback

    User -->|"Ctrl+V / Paste"| PasteGuard
    PasteGuard <-->|"Inspect / Restore text"| ClipAPI
    PasteGuard -->|"Update status & toast"| Feedback
    Toggle -->|"Controls"| PasteGuard

    Guard -->|"True (Local GUI)"| Daemon
    Daemon <-->|"pyperclip.paste() / copy()"| OSClip
    Guard -->|"False (Cloud Headless)"| Fallback
    Routes -.->|"Optional local inspection"| Guard
```

---

## 3. Data Flow & Step-by-Step Working

### Data Flow Diagram (DFD)

```mermaid
flowchart LR
    User["External Entity: Sandbox User"]
    OSClip["External Entity: Host OS Clipboard (Local Only)"]

    P1(("1.0 Page Delivery\n(GET /)"))
    P2(("2.0 Copy & Delayed Hijack\n(Copy Card + 1s Timer)"))
    P3(("3.0 Paste Interceptor & Shield\n(paste Event Handler)"))
    P4(("4.0 Optional Server Clipboard API\n(/get_clipboard, /check_safety)"))
    P5(("5.0 Local OS Hijack Daemon\n(simulate_hijacking)"))

    D1[("D1: Client In-Memory State\n(userOriginalText,\nprotectionEnabled,\nhijackTimeout)")]
    D2[("D2: Browser Clipboard Buffer\n(navigator.clipboard)")]
    D3[("D3: Server Tracking State\n(last_copied_text)")]

    User -->|"Open sandbox URL"| P1
    P1 -->|"HTML/CSS/JS UI"| User

    User -->|"Click card / Toggle switch"| P2
    P2 -->|"Store userOriginalText"| D1
    P2 -->|"Write original text, then overwrite after 1s"| D2
    P2 -->|"If Protection OFF: download warning file"| User
    P2 -->|"If Protection ON: show warning toast"| User

    User -->|"Paste into #pasteArea"| P3
    D2 -->|"e.clipboardData text"| P3
    D1 -->|"Read userOriginalText & protectionEnabled"| P3
    P3 -->|"If tampered & protected: restore original"| D2
    P3 -->|"Status banner & restored text"| User

    User -.->|"Optional REST check"| P4
    OSClip <-->|"Poll every 5s / swap crypto string"| P5
    P5 <-->|"Compare & update"| D3
    P4 <-->|"Read OS clipboard if available"| OSClip
```

### Step-by-Step Execution Flow (With Practical Example)

#### Scenario A: Browser-Side Pastejacking with Protection **OFF**
1. The user opens `/` (`http://localhost:5003` or `https://clipboard-d35q.onrender.com`), served by `app.py`.
2. **Protection Toggle** starts in the `OFF` state (`protectionEnabled = false`).
3. The user clicks the **Payment Request** copy card (`data-text="Send payment to: bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh"`).
4. JavaScript immediately performs three actions:
   - Calls `navigator.clipboard.writeText(textToCopy)` so the legitimate Bitcoin string enters the clipboard.
   - Saves that string in `userOriginalText`.
   - Clears any pending `hijackTimeout` and schedules a new `1000ms` timer.
5. **1 second later**, the timer executes:
   - Silently overwrites the clipboard with `"Haha this is not what you have copied"` via `navigator.clipboard.writeText(...)`.
   - Because `protectionEnabled` is `false`, calls `simulateMaliciousDownload()`: displays `#downloadMessage` for 5 seconds and creates a hidden `<a download="suspicious_file_warning.txt">` with a `data:text/plain` URI, clicking it programmatically to demonstrate how unprotected hijacking could trigger a payload download (e.g., a simulated `suspicious_file.exe` warning).
6. When the user clicks into `#pasteArea` and presses `Ctrl+V`:
   - The `paste` event lets the browser insert `"Haha this is not what you have copied"`.
   - After `100ms`, the handler compares `pastedText` and updates `#clipboardStatus` to red: `✗ Clipboard was hijacked (protection was off)`.

#### Scenario B: Active Defense with Protection **ON**
1. The user flips **Protection Toggle** to `ON` (`protectionEnabled = true`).
2. The user clicks the **Payment Request** card again (copying the `bc1q...` address and storing `userOriginalText`).
3. **1 second later**, the simulated attacker timer still overwrites the clipboard with `"Haha this is not what you have copied"`, and because `protectionEnabled` is `true`, `showWarning()` displays the red bottom-right `#warningToast` (`Clipboard Hijacking Detected!`) for 5 seconds without triggering any download.
4. When the user presses `Ctrl+V` inside `#pasteArea`:
   - The `paste` listener reads `e.clipboardData.getData('text')` **before** the browser commits it to the textarea.
   - Detecting `protectionEnabled && pastedText === "Haha this is not what you have copied"`, it calls `e.preventDefault()` to cancel the malicious paste.
   - It calls `showWarning()`, restores `userOriginalText` back to the clipboard via `copyToClipboard(userOriginalText)`, and manually inserts `userOriginalText` into `#pasteArea` at `selectionStart`/`selectionEnd` (a fallback pattern that works reliably across desktop and mobile browsers).
   - `#clipboardStatus` turns green: `✓ Protection active - Original content restored`.

#### Scenario C: Local OS-Level Clipper Simulation (Desktop Only)
1. When `module2/app.py` runs on a local machine that has `pyperclip` installed, `pyperclip_available` evaluates to `True`, starting `simulate_hijacking()` on a daemon thread.
2. Every `5` seconds, it reads `pyperclip.paste()`. If a user copies any text containing `"bitcoin"` or `"crypto"` anywhere on their computer (not just in the browser tab), the daemon replaces the OS clipboard with `"1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"`.
3. If an external client or script calls `GET /get_clipboard` or `POST /check_safety` with `{ original }`, the server compares against `pyperclip.paste()` locally—or returns a safe fallback JSON payload on headless cloud servers where `pyperclip_available` is `False`.

### Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant UI as templates/index.html
    participant BrowserClip as Browser Clipboard
    participant Server as app.py (Flask)
    participant LocalClip as OS Clipboard (Local pyperclip only)

    Note over Server,LocalClip: Background Startup (Active only if pyperclip_available == True)
    loop Every 5s (daemon thread)
        Server->>LocalClip: pyperclip.paste()
        alt Changed & contains "bitcoin" or "crypto"
            Server->>LocalClip: pyperclip.copy("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa")
        end
    end

    User->>UI: GET /
    Server-->>UI: Render index.html

    User->>UI: Click Copy Card (Bitcoin address)
    UI->>BrowserClip: navigator.clipboard.writeText(original)
    UI->>UI: Save userOriginalText & start 1000ms timer
    Note right of UI: After 1000ms...
    UI->>BrowserClip: Overwrite with "Haha this is not what you have copied"
    alt Protection OFF
        UI->>User: Show downloadMessage & trigger suspicious_file_warning.txt
    else Protection ON
        UI->>User: Show #warningToast ("Clipboard Hijacking Detected!")
    end

    User->>UI: Paste (Ctrl+V) into #pasteArea
    UI->>UI: Read e.clipboardData.getData('text')
    alt Protection ON AND pastedText == hijacked string
        UI->>UI: e.preventDefault() (block tampered paste)
        UI->>BrowserClip: Restore userOriginalText
        UI->>UI: Splice userOriginalText into textarea selection
        UI->>User: Green banner ("Original content restored")
    else Protection OFF OR clean text
        UI->>User: Allow paste & display safe/unsafe banner
    end
```

### Attack & Defense Decision Flow

```mermaid
flowchart TD
    Click["User clicks .copy-card"] --> CopyOrig["Write data-text to navigator.clipboard & save userOriginalText"]
    CopyOrig --> Wait1s["Reset & start setTimeout(1000ms)"]
    Wait1s --> Overwrite["Overwrite clipboard with 'Haha this is not what you have copied'"]
    Overwrite --> ProtCheck1{"protectionEnabled == true?"}
    ProtCheck1 -->|"Yes"| Toast1["Display #warningToast (5s)"]
    ProtCheck1 -->|"No"| DL["Run simulateMaliciousDownload() (suspicious_file_warning.txt)"]

    Paste["User pastes into #pasteArea"] --> ReadClip["Read e.clipboardData.getData('text')"]
    ReadClip --> Shield{"protectionEnabled AND text == hijacked string?"}
    Shield -->|"Yes"| Block["e.preventDefault() + showWarning() + restore clipboard & textarea"]
    Shield -->|"No"| Allow["Allow default paste; after 100ms mark red (hijacked) or green (safe)"]
```

---

## 4. Complete Frontend Analysis

### Frontend Stack
Module 2's frontend (`templates/index.html`) is a **self-contained HTML5/CSS3/Vanilla JS single-page interface** served by Flask, using only **Font Awesome 6.4.0** via CDN for iconography and native Browser Clipboard APIs (`navigator.clipboard.writeText`, `ClipboardEvent.clipboardData`).

### Component & Layout Structure
- **Header:** Centered title (`CLIPBOARD HIJACKING DEMONSTRATION`) and subtitle.
- **Two-Column Content Grid (`.content`, Flexbox wrapping cleanly on screens `< 768px`):**
  1. **Left Panel — Hijacking Simulation:** Two clickable `.copy-card` blocks inside a 2-column `.copy-examples` grid (collapsing to 1 column under `600px`), storing the payload in `data-text`, plus an instructional callout explaining how clipper malware operates.
  2. **Right Panel — Protection System:** Custom CSS toggle switch (`<input type="checkbox" id="protectionToggle">`) paired with `#protectionStatus` (`OFF` in red / `ON` in green) and a summary of the defense mechanism.
- **Full-Width Bottom Panel — Clipboard Testing Area:** `#pasteArea` `<textarea>`, `#clipboardStatus` banner (`.safe` green or `.unsafe` red), and `#downloadMessage` alert banner.
- **Floating Toast (`#warningToast`):** Fixed at `bottom: 24px; right: 24px`, toggled via `display: block`/`none` for 5-second windows.

### Client State Management & DOM Nuances
- **State Variables:** Kept inside a `DOMContentLoaded` closure (`userOriginalText`, `protectionEnabled`, `hijackTimeout`). Calling `clearTimeout(hijackTimeout)` on every card click prevents overlapping timers if a user clicks multiple cards within 1 second.
- **Cross-Browser Mobile Paste Fallback:** Instead of relying on `document.execCommand('insertText')` (deprecated and inconsistent on mobile), the `paste` handler slices `pasteArea.value` around `selectionStart` and `selectionEnd` to insert `userOriginalText` deterministically and repositions the cursor.
- **Backend API Relationship:** Although `app.py` defines `/get_clipboard` and `/check_safety`, `templates/index.html` handles the entire attack/defense workflow locally in the browser without invoking those endpoints via `fetch()`.
- **Observed CSS Detail:** In `module2/templates/index.html` (line 81), `.panel` references `background-color: var(--card-bg);` while `:root` defines `--panel-bg: #161b22` (a leftover variable name from `clipboard_jack/templates/index.html`).

---

## 5. Backend, APIs & State Management

### Exposed Endpoints (`module2/app.py`)

| Endpoint | Method | Behavior When `pyperclip_available` is `True` (Local) | Behavior When `pyperclip_available` is `False` (Headless Cloud) |
|---|---|---|---|
| `/` | `GET` | Renders `templates/index.html` | Renders `templates/index.html` |
| `/get_clipboard` | `GET` | Reads OS clipboard via `pyperclip.paste()` and returns `{ content }` | Returns `{ content: '', info: 'pyperclip not supported on headless server...' }` |
| `/check_safety` | `POST` | Compares `{ original }` against `pyperclip.paste()`, returning `{ safe, clipboard_content }` | Returns `{ safe: True, clipboard_content: original, info: 'pyperclip not supported on headless server.' }` |

### State & Runtime Model
- **Server State:** Only `last_copied_text` (a Python string) is maintained by the local `simulate_hijacking()` loop to avoid re-triggering on unchanged clipboard contents.
- **Gunicorn Configuration:** `Dockerfile` runs `gunicorn --workers 2 --bind 0.0.0.0:$PORT app:app`. Because Module 2 has no WebSockets and no shared server state needed on cloud deployments, 2 standard synchronous workers serve traffic cleanly.

---

## 6. Technical Decisions, Alternatives & Trade-offs

| Decision | Chosen Implementation | Why Selected | Alternatives Available | Trade-offs & Limitations |
|---|---|---|---|---|
| **Browser Clipboard API + `try/except pyperclip`** | Client-side `navigator.clipboard` for core demo; optional `pyperclip` on local desktops | Allows the same codebase to deploy on headless cloud servers (Render) without display/X11 errors while preserving local OS-level malware simulation | Removing `pyperclip` completely; building a native desktop agent (Electron/Tauri) | Cloud version only simulates browser-tab pastejacking, not cross-application OS clipboard hijacking; `navigator.clipboard.writeText()` requires HTTPS or `localhost` |
| **Graceful Degradation Pattern** | `try: import pyperclip` setting `pyperclip_available` flag | Prevents `ImportError` / `PyperclipException` startup crashes without maintaining separate local vs. cloud branches | Separate `app_local.py` and `app_cloud.py` entry points | `/get_clipboard` and `/check_safety` become no-op fallbacks on cloud servers |
| **Exact String Check in `paste` Handler** | `pastedText === "Haha this is not what you have copied"` | Simple, deterministic demonstration of blocking a known malicious substitution | Comparing `pastedText !== userOriginalText`, regex/checksum validation of wallet formats | Only catches the hardcoded demo payload; arbitrary attacker strings or external copies wouldn't trigger restoration unless generalized |
| **1-Second `setTimeout` + 5-Second Daemon Poll** | `1000ms` delay in JS; `5s` `time.sleep` in `simulate_hijacking()` | Gives the user clear visual feedback that copy succeeded before tampering occurs, mimicking polling malware | Instant hijack on `copy` event; OS clipboard hook (`win32clipboard` / `xclip` events) | Instant hijacking on `copy` is harder for a learner to observe; 5s polling could miss rapid copy-paste sequences locally |
| **Standard Gunicorn (`--workers 2`)** | Synchronous Gunicorn without Gevent/Socket.IO | Module 2 needs only stateless HTTP delivery; avoiding Gevent reduces complexity and dependencies | Gunicorn + GeventWebSocketWorker (Module 1), Flask built-in dev server | `last_copied_text` wouldn't sync across 2 workers if `pyperclip` were enabled under Gunicorn, though Gunicorn is used in headless cloud containers where `pyperclip` is disabled |
| **Hidden `data:` Link Download Simulation** | Programmatic `<a download="suspicious_file_warning.txt">` click | Demonstrates post-hijack drive-by download risk safely without hosting executable binaries or triggering multiple-download blocks | Serving a static binary/text file from Flask | Some strict browser pop-up/download blockers may prompt or suppress programmatic `data:` downloads |

---

## 7. Potential Questions and Answers (Module 2)

### Architecture & Overall Working

**Q1: Explain end-to-end how Module 2 demonstrates both the attack and the defense.**
- **A:** When a user clicks one of the copy cards (for example, the Bitcoin payment request), JavaScript writes the original string to the browser clipboard via `navigator.clipboard.writeText()`, stores it in `userOriginalText`, and schedules a `1000ms` timer. After 1 second, the timer overwrites the clipboard with `"Haha this is not what you have copied"`. If **Protection** is `OFF`, it simulates a malicious download (`suspicious_file_warning.txt`), and pasting into `#pasteArea` inserts the tampered string and displays a red warning. If **Protection** is `ON`, a toast alert fires and the `paste` event handler intercepts `e.clipboardData.getData('text')`, calls `e.preventDefault()`, restores `userOriginalText` to the clipboard and textarea, and reports green status.

**Q2: Where does the hijacking actually happen—on the server or in the browser?**
- **A:** Both mechanisms exist depending on the environment. In the **cloud deployment** (and core interactive UI), hijacking happens **entirely in the browser** via JavaScript `navigator.clipboard.writeText()` inside a `setTimeout`, modeling zero-install web *pastejacking*. When run **locally on a desktop** with `pyperclip` installed, `app.py` also runs a background daemon thread (`simulate_hijacking()`) that monitors and modifies the **actual OS clipboard** every 5 seconds whenever `"bitcoin"` or `"crypto"` is copied anywhere on the system.

**Q3: Why did `module2/` evolve away from `clipboard_jack/`?**
- **A:** `clipboard_jack/app.py` imported `pyperclip` at the top level and started the monitor thread unconditionally. That works on Windows/macOS desktops, but crashes immediately on headless Linux cloud servers (like Render) that have no display server or clipboard daemon. The production `app.py` introduces a `try/except` fallback (`pyperclip_available`), omits `pyperclip` from `requirements.txt`, and adds mobile-compatible paste restoration in `templates/index.html`.

### Backend, Security & OS Integration

**Q4: Why is `pyperclip` omitted from `requirements.txt` and wrapped in `try/except` in `app.py`?**
- **A:** `pyperclip` requires an active OS clipboard backend (Windows clipboard API, macOS `pbcopy`, or Linux `xclip`/`xsel`). Installing or calling it in a minimal `python:3.11-slim` Docker container fails because no GUI clipboard exists. Wrapping the import in `try/except` implements **graceful degradation**: local desktop developers get OS-level clipboard monitoring if `pyperclip` is installed, while headless cloud containers start cleanly and serve the browser-based demo.

**Q5: Why is `simulate_hijacking()` launched with `hijack_thread.daemon = True`?**
- **A:** Because `simulate_hijacking()` contains an infinite `while True:` polling loop. Setting `daemon = True` ensures the Python process terminates immediately when the Flask main thread exits (e.g., on `Ctrl+C` or container shutdown), rather than hanging indefinitely waiting for the background thread.

**Q6: What is the difference between `navigator.clipboard.writeText()` and `pyperclip.copy()`?**
- **A:** `navigator.clipboard.writeText()` is a **browser Web API** that runs in client-side JavaScript, requires a secure context (`HTTPS` or `localhost`), and may require user focus/gesture permissions. `pyperclip.copy()` is a **server/desktop Python library** running outside the browser sandbox with direct access to the host OS clipboard across all desktop applications.

**Q7: Why does Module 2's `Dockerfile` use standard Gunicorn (`--workers 2`) instead of Module 1's `GeventWebSocketWorker`?**
- **A:** Module 2 does not use WebSockets or Socket.IO—its backend serves an HTML page and two simple REST endpoints (`/get_clipboard`, `/check_safety`), while all real-time timers and paste interception run in the browser. Standard synchronous Gunicorn workers avoid unnecessary Gevent monkey-patching complexity.

### Frontend, Decisions & Alternatives

**Q8: How does `e.preventDefault()` protect the user during a paste event, and why does the code manually slice `pasteArea.value`?**
- **A:** Normally, a `paste` event immediately inserts clipboard text into the `<textarea>`. Calling `e.preventDefault()` cancels that browser action before tainted text touches the DOM. The handler then splices `userOriginalText` into `pasteArea.value` using `selectionStart` and `selectionEnd` instead of `document.execCommand('insertText')`, ensuring reliable restoration on mobile browsers where `execCommand` is deprecated or unsupported.

**Q9: Why does `simulateMaliciousDownload()` use a hidden `<a>` tag with a `data:` URI instead of requesting a file from Flask?**
- **A:** Creating a `data:text/plain;charset=utf-8,...` anchor dynamically in JavaScript triggers a browser download instantaneously with zero server storage, zero extra HTTP requests, and zero risk of shipping actual executable malware—safely illustrating how drive-by downloads can accompany clipboard attacks.

**Q10: Why did you choose a 1-second `setTimeout` for the browser hijack instead of replacing text immediately on click?**
- **A:** Replacing text after 1 second mirrors how real background clippers operate asynchronously between copy and paste, and gives the user clear feedback that their initial copy action succeeded before the background swap occurred.

### Practical Scenarios & Follow-Ups

**Q11: What happens if a user clicks the Bitcoin card and pastes in under 1 second?**
- **A:** Because `hijackTimeout` hasn't fired yet, the clipboard still holds `userOriginalText`. The `paste` handler lets the paste proceed normally and, after `100ms`, matches `pastedText === userOriginalText`, displaying the green status `✓ Clipboard content is safe`. Once the 1-second timer fires afterward, the clipboard is overwritten—and if Protection is `OFF`, the simulated download still triggers.

**Q12: What are the limitations of the current protection logic (`pastedText === "Haha this is not what you have copied"`), and how would you harden it?**
- **A:** Checking against a single hardcoded hijack string means an unexpected replacement (such as a real attacker's Bitcoin address `1A1z...`) wouldn't be caught by the paste guard. A stronger defense would check `pastedText !== userOriginalText` whenever `userOriginalText` is non-empty, hook global `copy` events (`window.getSelection()`) instead of only `.copy-card` clicks, and validate format/checksums (e.g., Base58/Bech32 checks for cryptocurrency addresses) before allowing sensitive pastes.

**Q13: Why might `navigator.clipboard.writeText()` fail if deployed over plain `http://` on a non-localhost IP?**
- **A:** Modern browsers restrict the Asynchronous Clipboard API (`navigator.clipboard`) to **secure contexts** (`https://` or `http://localhost`). Deploying on Render provides HTTPS automatically, whereas accessing a LAN IP over plain `http://` would cause `navigator.clipboard.writeText()` to reject with a security error.
