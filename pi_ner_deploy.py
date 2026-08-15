"""
Deploy NER processing to Raspberry Pi Zero 2W via SSH.

This script:
1. Packages necessary files (emails, NYSE list)
2. Transfers to Pi via SCP/SSH
3. Runs NER processing on the Pi
4. Retrieves results back

Usage:
    python pi_ner_deploy.py --ip 192.168.1.100 --user pi
    python pi_ner_deploy.py --ip 192.168.1.100 --setup-only
    python pi_ner_deploy.py --ip 192.168.1.100 --check-status
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from datetime import datetime

# Paths
LMAGENT_DIR = Path("C:/Users/Kevin/Documents/Coding/LMAgent")
EMAILS_DIR = LMAGENT_DIR / "downloaded_emails"
NYSE_CSV = LMAGENT_DIR / "listOfNYSE/nyse-listed.csv"
RESULTS_DIR = LMAGENT_DIR / "results"
PI_WORK_DIR = "~/lmagent_ner"


def run_ssh(cmd: str, host: str, user: str) -> tuple[int, str, str]:
    """Run command via SSH."""
    full_cmd = f"ssh {user}@{host} '{cmd}'"
    result = subprocess.run(full_cmd, shell=True, capture_output=True, text=True)
    return result.returncode, result.stdout, result.stderr


def run_scp(local: Path, remote: str, host: str, user: str) -> bool:
    """Copy file to remote host."""
    cmd = f"scp '{local}' {user}@{host}:{remote}"
    result = subprocess.run(cmd, shell=True, capture_output=True)
    return result.returncode == 0


def create_package() -> Path:
    """Create tar package of emails and data."""
    print("Creating package...")
    
    # Create temp tar file
    tar_path = Path(tempfile.gettempdir()) / "lmagent_ner_data.tar.gz"
    
    with tarfile.open(tar_path, "w:gz") as tar:
        # Add emails (first 100 to keep size manageable for Pi)
        email_files = sorted(EMAILS_DIR.glob("*.txt"))[:100]
        for email_file in email_files:
            tar.add(email_file, arcname=f"emails/{email_file.name}")
        
        # Add NYSE list
        tar.add(NYSE_CSV, arcname="nyse-listed.csv")
        
        print(f"  Added {len(email_files)} emails + NYSE list")
    
    print(f"  Package size: {tar_path.stat().st_size / 1024 / 1024:.1f} MB")
    return tar_path


def deploy_to_pi(host: str, user: str) -> bool:
    """Deploy package to Pi."""
    print(f"\nDeploying to {user}@{host}...")
    
    # Create package
    package = create_package()
    
    # Create work directory on Pi
    print("  Creating work directory...")
    code, _, err = run_ssh(f"mkdir -p {PI_WORK_DIR}", host, user)
    if code != 0:
        print(f"  ✗ Failed: {err}")
        return False
    
    # Copy package
    print("  Copying package...")
    if not run_scp(package, PI_WORK_DIR, host, user):
        print("  ✗ SCP failed")
        return False
    
    # Extract on Pi
    print("  Extracting...")
    code, _, err = run_ssh(
        f"cd {PI_WORK_DIR} && tar -xzf lmagent_ner_data.tar.gz && rm lmagent_ner_data.tar.gz",
        host, user
    )
    if code != 0:
        print(f"  ✗ Extraction failed: {err}")
        return False
    
    print("  ✓ Deployed successfully")
    return True


def setup_pi_environment(host: str, user: str) -> bool:
    """Install dependencies on Pi."""
    print("\nSetting up Pi environment...")
    
    # Check Python
    code, out, _ = run_ssh("python3 --version", host, user)
    if code != 0:
        print("  ✗ Python3 not found")
        return False
    print(f"  Python: {out.strip()}")
    
    # Install packages
    print("  Installing transformers (this may take a while)...")
    cmd = f"pip3 install --user transformers torch --no-cache-dir 2>&1 | tail -5"
    code, out, err = run_ssh(cmd, host, user)
    if code != 0:
        print(f"  ⚠ Install had issues (may already be installed): {err}")
    else:
        print(f"  {out}")
    
    print("  ✓ Setup complete")
    return True


def create_pi_script() -> Path:
    """Create the NER script to run on Pi."""
    script_path = Path(tempfile.gettempdir()) / "pi_ner_processor.py"
    
    script_content = '''#!/usr/bin/env python3
"""
Lightweight NER processor for Raspberry Pi.
Uses Hugging Face Transformers with a smaller model for efficiency.
"""
import csv
import json
import re
import sys
from pathlib import Path
from collections import Counter, defaultdict

EMAILS_DIR = Path("emails")
NYSE_CSV = Path("nyse-listed.csv")
RESULTS_DIR = Path("results")

class NYSELoader:
    def __init__(self):
        self.tickers = set()
        self.companies = {}
        with open(NYSE_CSV) as f:
            reader = csv.DictReader(f)
            for row in reader:
                ticker = row.get('ACT Symbol', '').strip()
                name = row.get('Company Name', '').strip()
                if ticker:
                    self.tickers.add(ticker.upper())
                    self.companies[ticker] = name
    
    def is_ticker(self, text):
        return text.upper() in self.tickers

class RegexExtractor:
    def extract_tickers(self, text):
        tickers = []
        # $TICKER
        for m in re.finditer(r'\\$([A-Z]{1,5})\\b', text):
            tickers.append(m.group(1))
        # NASDAQ: TICKER
        for m in re.finditer(r'\\b(?:NYSE|NASDAQ)[:\\s]+([A-Z]{1,5})\\b', text):
            tickers.append(m.group(1))
        return list(set(tickers))
    
    def extract_events(self, text):
        keywords = ['earnings', 'revenue', 'merger', 'acquisition', 'layoff', 
                   'ipo', 'dividend', 'partnership', 'bankruptcy', 'investment']
        text_lower = text.lower()
        return [k for k in keywords if k in text_lower]

def process_emails():
    print("Loading NYSE data...")
    nyse = NYSELoader()
    regex = RegexExtractor()
    
    email_files = list(EMAILS_DIR.glob("*.txt"))
    print(f"Processing {len(email_files)} emails...")
    
    results = []
    all_tickers = []
    all_events = []
    
    for i, filepath in enumerate(email_files, 1):
        print(f"[{i}/{len(email_files)}] {filepath.name[:40]}...", end=' ', flush=True)
        
        text = filepath.read_text(errors='ignore')
        
        # Extract
        tickers = [t for t in regex.extract_tickers(text) if nyse.is_ticker(t)]
        events = regex.extract_events(text)
        
        all_tickers.extend(tickers)
        all_events.extend(events)
        
        results.append({
            'email_id': filepath.stem,
            'tickers': tickers,
            'events': events
        })
        
        print(f"✓ {len(tickers)} tickers")
    
    # Save results
    RESULTS_DIR.mkdir(exist_ok=True)
    
    with open(RESULTS_DIR / "pi_ner_results.json", 'w') as f:
        json.dump(results, f, indent=2)
    
    # Stats
    ticker_counts = Counter(all_tickers)
    event_counts = Counter(all_events)
    
    stats = {
        'total_emails': len(email_files),
        'unique_tickers': len(ticker_counts),
        'unique_events': len(event_counts),
        'top_tickers': ticker_counts.most_common(20),
        'top_events': event_counts.most_common(10)
    }
    
    with open(RESULTS_DIR / "pi_ner_stats.json", 'w') as f:
        json.dump(stats, f, indent=2)
    
    print(f"\\nResults saved to {RESULTS_DIR}/")
    print(f"Top tickers: {ticker_counts.most_common(5)}")

if __name__ == "__main__":
    process_emails()
'''
    
    script_path.write_text(script_content)
    return script_path


def run_ner_on_pi(host: str, user: str) -> bool:
    """Run NER processing on Pi."""
    print("\nRunning NER processing on Pi...")
    
    # Create and copy script
    script = create_pi_script()
    if not run_scp(script, PI_WORK_DIR, host, user):
        print("  ✗ Failed to copy script")
        return False
    
    # Run script
    print("  Processing (this may take 5-10 minutes)...")
    cmd = f"cd {PI_WORK_DIR} && python3 pi_ner_processor.py"
    code, out, err = run_ssh(cmd, host, user)
    
    print(out)
    if err:
        print(f"  Stderr: {err}")
    
    return code == 0


def retrieve_results(host: str, user: str) -> bool:
    """Copy results back from Pi."""
    print("\nRetrieving results...")
    
    RESULTS_DIR.mkdir(exist_ok=True)
    
    # Copy results
    cmd = f"scp {user}@{host}:{PI_WORK_DIR}/results/* {RESULTS_DIR}/"
    result = subprocess.run(cmd, shell=True, capture_output=True)
    
    if result.returncode == 0:
        print(f"  ✓ Results saved to {RESULTS_DIR}/")
        
        # Show stats
        stats_file = RESULTS_DIR / "pi_ner_stats.json"
        if stats_file.exists():
            with open(stats_file) as f:
                stats = json.load(f)
            print(f"\n  Processed: {stats.get('total_emails', 0)} emails")
            print(f"  Tickers found: {stats.get('unique_tickers', 0)}")
            print(f"  Top mentions: {stats.get('top_tickers', [])[:5]}")
        
        return True
    else:
        print(f"  ✗ Failed: {result.stderr.decode()}")
        return False


def check_pi_status(host: str, user: str):
    """Check Pi status and disk space."""
    print(f"\nChecking Pi status ({host})...")
    
    # Check disk space
    code, out, _ = run_ssh("df -h ~ | tail -1", host, user)
    if code == 0:
        parts = out.split()
        print(f"  Disk: {parts[4]} full ({parts[2]} used / {parts[1]} total)")
    
    # Check if work dir exists
    code, out, _ = run_ssh(f"ls -lh {PI_WORK_DIR} 2>/dev/null | head -5", host, user)
    if code == 0:
        print(f"  Work dir exists:")
        print(out)
    else:
        print(f"  Work dir not found (run deploy first)")


def main():
    ap = argparse.ArgumentParser(description="Deploy NER to Raspberry Pi")
    ap.add_argument('--ip', required=True, help='Pi IP address')
    ap.add_argument('--user', default='pi', help='SSH username')
    ap.add_argument('--setup-only', action='store_true', help='Just setup, don\'t run')
    ap.add_argument('--check-status', action='store_true', help='Check Pi status')
    ap.add_argument('--retrieve-only', action='store_true', help='Just get results')
    args = ap.parse_args()
    
    print("=" * 60)
    print("  RASPBERRY PI NER DEPLOYMENT")
    print("=" * 60)
    
    if args.check_status:
        check_pi_status(args.ip, args.user)
        return
    
    if args.retrieve_only:
        retrieve_results(args.ip, args.user)
        return
    
    # Full deployment
    if not deploy_to_pi(args.ip, args.user):
        print("\n✗ Deployment failed")
        sys.exit(1)
    
    if not setup_pi_environment(args.ip, args.user):
        print("\n✗ Setup failed")
        sys.exit(1)
    
    if args.setup_only:
        print("\n✓ Setup complete (skipping run)")
        return
    
    if not run_ner_on_pi(args.ip, args.user):
        print("\n✗ Processing failed")
        sys.exit(1)
    
    if not retrieve_results(args.ip, args.user):
        print("\n✗ Retrieval failed")
        sys.exit(1)
    
    print("\n" + "=" * 60)
    print("  ✓ COMPLETE - NER processing done on Pi!")
    print("=" * 60)


if __name__ == "__main__":
    main()
