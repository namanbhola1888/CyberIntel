# app.py
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from flask import Flask, render_template, request, jsonify
import time
import threading

app = Flask(__name__)

# Safely handle pyperclip imports to support both local GUI environments and headless cloud servers
try:
    import pyperclip
    pyperclip_available = True
except (ImportError, Exception):
    pyperclip_available = False

# Global variable to store the last copied text
last_copied_text = ""

# Simulate clipboard hijacking locally if pyperclip is active
def simulate_hijacking():
    global last_copied_text
    if not pyperclip_available:
        print("[System Info] pyperclip not available (headless cloud environment). Server-side simulation disabled.")
        return
        
    while True:
        try:
            time.sleep(5)  # Check every 5 seconds
            current_clipboard = pyperclip.paste()
            
            # If clipboard content changed and it's not empty
            if current_clipboard and current_clipboard != last_copied_text:
                # Simulate hijacking by changing the content
                if "bitcoin" in current_clipboard.lower() or "crypto" in current_clipboard.lower():
                    hijacked_text = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"  # Fake Bitcoin address
                    pyperclip.copy(hijacked_text)
                    last_copied_text = hijacked_text
                    print("[Server-Side] Clipboard hijacked!")
                else:
                    last_copied_text = current_clipboard
        except Exception as e:
            print(f"[Server-Side] Clipboard monitoring encountered an error: {e}")
            break

# Start the hijacking simulation in a background thread if pyperclip is available
if pyperclip_available:
    hijack_thread = threading.Thread(target=simulate_hijacking)
    hijack_thread.daemon = True
    hijack_thread.start()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/get_clipboard', methods=['GET'])
def get_clipboard():
    if pyperclip_available:
        try:
            clipboard_content = pyperclip.paste()
            return jsonify({'content': clipboard_content})
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    return jsonify({
        'content': '', 
        'info': 'pyperclip not supported on headless server. Interacting with client browser clipboard instead.'
    })

@app.route('/check_safety', methods=['POST'])
def check_safety():
    data = request.json or {}
    original_text = data.get('original', '')
    
    if pyperclip_available:
        try:
            clipboard_text = pyperclip.paste()
            is_safe = (original_text == clipboard_text)
            return jsonify({
                'safe': is_safe,
                'clipboard_content': clipboard_text
            })
        except Exception as e:
            return jsonify({'error': str(e)}), 500
            
    # Fallback response for headless deployment
    return jsonify({
        'safe': True,
        'clipboard_content': original_text,
        'info': 'pyperclip not supported on headless server.'
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5003))
    app.run(debug=True, host='0.0.0.0', port=port)
