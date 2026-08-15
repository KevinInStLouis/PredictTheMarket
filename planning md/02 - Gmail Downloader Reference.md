# Gmail Downloader Reference

## Program: `gmail_downloader.py`

## Purpose
Connects to Gmail via IMAP to download emails from specified senders/domains, extracts hyperlinks from those emails, and saves both the emails and links for downstream processing.

---

## Location
```
C:\Users\Kevin\Documents\Coding\LMAgent\gmail_downloader.py
```

---

## Key Features

### 1. Credential Management
- **First run**: Prompts for Gmail username and App Password
- **Subsequent runs**: Offers to use saved credentials from `gmail_config.json`
- **Security warning**: Credentials stored in plain text - only for trusted computers
- **Delete option**: User can delete saved credentials and enter new ones

### 2. Domain-Level Search
Supports searching by:
- Full email: `newsletter@bloomberg.com`
- Domain with @: `@bloomberg.com`
- Domain without @: `bloomberg.com` (automatically converted)

### 3. Hyperlink Extraction
- Extracts all URLs from email content (both plain text and HTML)
- Saves to `gmail_hyperlinks.csv`
- Deduplicates URLs from same sender
- Appends new links on subsequent runs

### 4. Debug Logging
- Logs all operations to `debugging/gmail_downloader.log`
- Log levels: DEBUG, INFO, WARNING, ERROR
- Includes timestamps and session markers

---

## Configuration Files

### `gmail_config.json`
Stores saved credentials (created if user chooses to save):
```json
{
  "username": "user@gmail.com",
  "password": "xxxx xxxx xxxx xxxx",
  "saved_at": "2026-03-25T23:36:48"
}
```

### `gmail_hyperlinks.csv`
Output file with extracted links:
| Column | Description |
|--------|-------------|
| URL | The hyperlink found in email |
| Sender | Email From field |
| Subject | Email subject line |
| Date | Email date |
| Source File | Filename of saved email text |
| Extracted At | When the link was extracted |

---

## Usage Flow

```
1. Run: python gmail_downloader.py

2. Credential check:
   If gmail_config.json exists:
     [1] Use saved credentials
     [2] Enter new credentials  
     [3] Delete saved credentials
   Else:
     Prompt for email and password

3. Search method:
     [1] Search by specific senders/domains
     [2] Download ALL recent emails

4. If option 1 (senders):
     Enter Sender/Domain 1: @bloomberg.com
     Enter Sender/Domain 2: newsletter@ft.com
     Enter Sender/Domain 3: (blank to finish)

5. Download limit:
     Maximum emails (default: 100, 0=unlimited): 50

6. Processing:
     - Connects to imap.gmail.com:993
     - Searches inbox
     - Downloads matching emails
     - Extracts hyperlinks
     - Saves everything

7. Summary output:
     Emails downloaded: X
     Hyperlinks saved: Y
```

---

## Output Files

### `downloaded_emails/`
Contains saved email text files:
```
0001_2025-03-25_Bloomberg_Newsletter_Fed-Raises-Rates.txt
0002_2025-03-25_Financial_Times_Market-Update.txt
...
```

### `gmail_hyperlinks.csv`
Append-only CSV of all extracted URLs.

---

## Dependencies

Standard library only:
- `imaplib` - IMAP protocol
- `email` - Email parsing
- `csv` - CSV writing
- `json` - Config file
- `logging` - Debug logs
- `pathlib` - Path operations

---

## Gmail Setup Required

### 1. Enable 2-Step Verification
- Google Account → Security → 2-Step Verification → ON

### 2. Generate App Password
- Google Account → Security → App passwords
- Select: Mail
- Select: Other (custom name: "Gmail Downloader")
- Copy 16-character password

### 3. Enable IMAP in Gmail
- Gmail Settings → Forwarding and POP/IMAP
- IMAP Access: Enable IMAP

---

## Integration with Link Processor

The `gmail_downloader.py` feeds into `link_processor.py`:

```
gmail_downloader.py
         ↓
gmail_hyperlinks.csv
         ↓
link_processor.py
         ↓
processed_articles/*.txt
```

The link processor reads the CSV and fetches the actual article content from each URL.

---

## Common Issues

| Issue | Solution |
|-------|----------|
| "Invalid credentials" | Use App Password, not regular password |
| "IMAP not enabled" | Enable IMAP in Gmail settings |
| No emails found | Check sender spelling, try domain search |
| SSL errors | Ensure using imap.gmail.com:993 |

---

## Debug Log Location
```
debugging/gmail_downloader.log
```

Check this file for detailed operation logs and error traces.
