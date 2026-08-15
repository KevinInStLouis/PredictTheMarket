# Gmail Module

Handles Gmail IMAP connection, credential management, and email processing.

## Components

### CredentialManager

Manages Gmail credentials with optional persistence.

```python
from modules.gmail import CredentialManager

mgr = CredentialManager()
username, password = mgr.get_credentials()

# Or with custom config path
mgr = CredentialManager(config_path=Path("my_config.json"))
```

Credentials can be saved to `gmail_config.json` for convenience (plain text - only use on trusted computers).

### ImapClient

High-level Gmail IMAP client with context manager support.

```python
from modules.gmail import ImapClient

# Context manager (recommended)
with ImapClient() as client:
    client.connect(username, password)
    emails = client.search_from(["@bloomberg.com"])
    for msg in client.fetch_emails(emails):
        print(msg['subject'])

# Or manual management
client = ImapClient()
client.connect(username, password)
# ... do work ...
client.disconnect()
```

### Link Extraction

Extract URLs from email content.

```python
from modules.gmail.link_extractor import extract_links_from_email, extract_links_from_text

# From email message object
links = extract_links_from_email(email_message)

# From plain text
text = "Check out https://example.com and www.test.org"
links = extract_links_from_text(text)
# Returns: ['https://example.com', 'www.test.org']
```

## Gmail Setup

### 1. Enable 2-Step Verification
- Google Account → Security → 2-Step Verification → ON

### 2. Generate App Password
- Google Account → Security → App passwords
- Select: Mail
- Select: Other → name it "LMAgent"
- Copy the 16-character password

### 3. Enable IMAP in Gmail
- Gmail Settings → Forwarding and POP/IMAP
- IMAP Access: Enable IMAP

## Domain-Level Search

Search for all emails from a domain:

```python
# These are equivalent:
client.search_from(["@bloomberg.com"])
client.search_from(["bloomberg.com"])
```

## Output

- `downloaded_emails/*.txt` - Saved email content
- `gmail_hyperlinks.csv` - Extracted URLs
