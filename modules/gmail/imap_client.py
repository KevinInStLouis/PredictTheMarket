"""
Gmail IMAP Client

Handles connection to Gmail's IMAP server and email fetching.
"""
from __future__ import annotations

import imaplib
import email
from email.message import EmailMessage
from pathlib import Path
from typing import List, Optional, Tuple, Callable
from datetime import datetime
from core.logger import get_logger

logger = get_logger(__name__)

IMAP_SERVER = "imap.gmail.com"
IMAP_PORT = 993


class ImapClient:
    """
    Gmail IMAP client with high-level operations.
    
    Usage:
        client = ImapClient()
        if client.connect(username, password):
            emails = client.search_from(["@bloomberg.com"])
            for msg in client.fetch_emails(emails):
                print(msg['subject'])
            client.disconnect()
    """
    
    def __init__(self, server: str = IMAP_SERVER, port: int = IMAP_PORT):
        """
        Initialize IMAP client.
        
        Args:
            server: IMAP server hostname
            port: IMAP server port
        """
        self.server = server
        self.port = port
        self.connection: Optional[imaplib.IMAP4_SSL] = None
        self.connected = False
        logger.debug(f"ImapClient initialized for {server}:{port}")
    
    def connect(self, username: str, password: str) -> bool:
        """
        Connect and login to Gmail IMAP.
        
        Args:
            username: Gmail email address
            password: Gmail password or app password
        
        Returns:
            True if connected successfully
        
        Raises:
            imaplib.IMAP4.error: If authentication fails
        """
        logger.info(f"Connecting to IMAP server: {self.server}:{self.port}")
        
        try:
            self.connection = imaplib.IMAP4_SSL(self.server, self.port)
            logger.debug("SSL connection established")
            
            self.connection.login(username, password)
            logger.info(f"Login successful for: {username}")
            
            self.connected = True
            return True
            
        except imaplib.IMAP4.error as e:
            logger.error(f"IMAP authentication failed: {e}")
            self.connected = False
            raise
        except Exception as e:
            logger.error(f"Connection error: {e}")
            self.connected = False
            raise
    
    def disconnect(self) -> None:
        """Logout and close connection."""
        if self.connection:
            try:
                self.connection.logout()
                logger.info("Disconnected from IMAP server")
            except Exception as e:
                logger.warning(f"Error during disconnect: {e}")
            finally:
                self.connection = None
                self.connected = False
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - ensures disconnect."""
        self.disconnect()
    
    def search_from(self, senders: List[str], folder: str = "inbox") -> List[str]:
        """
        Search for emails from specified senders.
        
        Args:
            senders: List of email addresses or domains
            folder: IMAP folder to search (default: inbox)
        
        Returns:
            List of email ID strings
        """
        if not self.connected:
            raise RuntimeError("Not connected to IMAP server")
        
        logger.info(f"Searching folder '{folder}' for emails from {len(senders)} sender(s)")
        
        # Select folder
        status, _ = self.connection.select(folder)
        if status != "OK":
            logger.error(f"Failed to select folder: {folder}")
            raise RuntimeError(f"Could not select folder: {folder}")
        
        all_ids = []
        
        for sender in senders:
            sender = sender.strip()
            if not sender:
                continue
            
            # Check if domain search
            is_domain = sender.startswith('@') or '@' not in sender
            search_term = sender[1:] if sender.startswith('@') else sender
            
            if is_domain:
                criteria = f'FROM "@{search_term}"'
                logger.debug(f"Domain search for: {search_term}")
            else:
                criteria = f'FROM "{search_term}"'
                logger.debug(f"Email search for: {sender}")
            
            try:
                status, messages = self.connection.search(None, criteria)
                if status == "OK":
                    ids = messages[0].split()
                    logger.info(f"  Found {len(ids)} emails for '{sender}'")
                    all_ids.extend(ids)
                else:
                    logger.warning(f"Search failed for '{sender}': {status}")
            except Exception as e:
                logger.error(f"Error searching for '{sender}': {e}")
        
        # Remove duplicates and sort
        unique_ids = sorted(set(all_ids), key=lambda x: int(x))
        logger.info(f"Total unique emails found: {len(unique_ids)}")
        
        return unique_ids
    
    def fetch_email(self, email_id: str) -> Optional[dict]:
        """
        Fetch a single email by ID.
        
        Args:
            email_id: IMAP email ID
        
        Returns:
            Dict with email data or None if failed
        """
        if not self.connected:
            raise RuntimeError("Not connected to IMAP server")
        
        try:
            status, msg_data = self.connection.fetch(email_id, "(RFC822)")
            
            if status != "OK":
                logger.warning(f"Failed to fetch email {email_id}")
                return None
            
            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)
            
            return {
                'id': email_id,
                'subject': msg.get("Subject", "No Subject"),
                'from': msg.get("From", "Unknown"),
                'date': msg.get("Date", datetime.now().isoformat()),
                'message': msg,
            }
            
        except Exception as e:
            logger.error(f"Error fetching email {email_id}: {e}")
            return None
    
    def fetch_emails(self, email_ids: List[str], 
                     progress_callback: Optional[Callable[[int, int], None]] = None) -> List[dict]:
        """
        Fetch multiple emails.
        
        Args:
            email_ids: List of email IDs
            progress_callback: Optional callback(current, total)
        
        Returns:
            List of email data dicts
        """
        results = []
        total = len(email_ids)
        
        for i, email_id in enumerate(email_ids, 1):
            if progress_callback:
                progress_callback(i, total)
            
            email_data = self.fetch_email(email_id)
            if email_data:
                results.append(email_data)
        
        return results
    
    def get_all_email_ids(self, folder: str = "inbox") -> List[str]:
        """
        Get all email IDs in a folder.
        
        Args:
            folder: IMAP folder name
        
        Returns:
            List of email ID strings
        """
        if not self.connected:
            raise RuntimeError("Not connected to IMAP server")
        
        logger.info(f"Getting all email IDs from folder: {folder}")
        
        status, _ = self.connection.select(folder)
        if status != "OK":
            raise RuntimeError(f"Could not select folder: {folder}")
        
        status, messages = self.connection.search(None, "ALL")
        if status == "OK":
            ids = messages[0].split()
            logger.info(f"Found {len(ids)} total emails")
            return ids
        else:
            logger.error("Failed to search for emails")
            return []
