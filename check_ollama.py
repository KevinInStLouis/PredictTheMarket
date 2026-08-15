"""
Check Ollama Connection

Run this script to diagnose Ollama connection issues.
"""
import socket
import sys
import os
import urllib.request
import json

def test_port(host, port, timeout=2):
    """Test if a port is open."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    except Exception as e:
        return False

def main():
    print("=" * 60)
    print("Ollama Connection Diagnostic")
    print("=" * 60)
    print()
    
    # Check config
    try:
        import config
        ollama_url = config.OLLAMA_URL
        ollama_model = config.OLLAMA_MODEL
        print("Config settings:")
        print(f"  OLLAMA_URL: {ollama_url}")
        print(f"  OLLAMA_MODEL: {ollama_model}")
        print()
    except ImportError:
        print("Could not import config.py")
        return
    except AttributeError as e:
        print(f"Config missing expected attribute: {e}")
        return
    
    # Parse host and port from URL
    try:
        from urllib.parse import urlparse
        parsed = urlparse(ollama_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 11434
        print(f"Parsed host: {host}, port: {port}")
        print()
    except Exception as e:
        print(f"Could not parse OLLAMA_URL: {e}")
        return
    
    # Test TCP connectivity
    print(f"Testing TCP connection to {host}:{port}...")
    if test_port(host, port):
        print(f"  [OK] Port {port} is reachable")
    else:
        print(f"  [X] Port {port} is NOT reachable")
        print()
        print("=" * 60)
        print("ERROR: Cannot reach Ollama server!")
        print("=" * 60)
        print()
        print("To fix:")
        print("  1. Verify Ollama is running on the remote host")
        print("  2. Check network connectivity (ping, firewall)")
        print("  3. Ensure Ollama is bound to 0.0.0.0 (not just localhost)")
        print()
        return
    
    print()
    
    # Test API endpoint
    base_url = ollama_url.replace('/api/generate', '')
    tags_url = f"{base_url}/api/tags"
    print(f"Testing Ollama API: {tags_url}")
    try:
        req = urllib.request.Request(tags_url, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8")
            data = json.loads(body)
            models = data.get("models", [])
            print(f"  [OK] API responded with {len(models)} model(s)")
            for m in models:
                name = m.get("name", "unknown")
                marker = " <-- configured" if name == ollama_model else ""
                print(f"       - {name}{marker}")
    except Exception as e:
        print(f"  [X] API request failed: {e}")
        print()
        print("Possible causes:")
        print("  - Ollama is running but API is blocked")
        print("  - Wrong URL path")
        print("  - Ollama CORS/settings issue")
        return
    
    print()
    print("=" * 60)
    print("RESULT: Ollama appears to be accessible!")
    print("=" * 60)
    print()

if __name__ == "__main__":
    main()
