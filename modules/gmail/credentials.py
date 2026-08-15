"""
Gmail Credential Management

Handles saving and loading Gmail credentials between sessions.

SECURITY WARNING:
    Credentials are stored in plain text JSON. This is convenient but NOT secure.
    Only use this on trusted, private computers. Never commit credentials to git.
"""
from __future__ import annotations

import json
import getpass
from pathlib import Path
from typing import Optional, Dict, Tuple
from datetime import datetime
from core.logger import get_logger

logger = get_logger(__name__)

DEFAULT_CONFIG_PATH = Path("gmail_config.json")


class CredentialManager:
    """
    Manages Gmail credentials with optional persistence.
    
    Usage:
        mgr = CredentialManager()
        username, password = mgr.get_credentials()
        
        # Or with custom path
        mgr = CredentialManager(config_path=Path("my_config.json"))
    """
    
    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize credential manager.
        
        Args:
            config_path: Path to config file (default: gmail_config.json)
        """
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        logger.debug(f"CredentialManager initialized with config: {self.config_path}")
    
    def has_saved_credentials(self) -> bool:
        """Check if saved credentials exist."""
        return self.config_path.exists()
    
    def load(self) -> Optional[Dict[str, str]]:
        """
        Load saved credentials from config file.
        
        Returns:
            Dict with 'username' and 'password', or None if not found/invalid
        """
        if not self.config_path.exists():
            logger.debug("No saved credentials found")
            return None
        
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            if 'username' in config and 'password' in config:
                logger.info(f"Loaded saved credentials for: {config['username']}")
                return config
            else:
                logger.warning("Config file missing required fields")
                return None
                
        except json.JSONDecodeError as e:
            logger.error(f"Config file is invalid JSON: {e}")
            return None
        except Exception as e:
            logger.error(f"Error reading config file: {e}")
            return None
    
    def save(self, username: str, password: str) -> bool:
        """
        Save credentials to config file.
        
        Args:
            username: Gmail email address
            password: Gmail password or app password
        
        Returns:
            True if saved successfully
        """
        config = {
            'username': username,
            'password': password,
            'saved_at': datetime.now().isoformat()
        }
        
        try:
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2)
            logger.info(f"Credentials saved to: {self.config_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to save credentials: {e}")
            return False
    
    def delete(self) -> bool:
        """
        Delete saved credentials.
        
        Returns:
            True if deleted or didn't exist
        """
        if self.config_path.exists():
            try:
                self.config_path.unlink()
                logger.info("Saved credentials deleted")
                return True
            except Exception as e:
                logger.error(f"Failed to delete credentials: {e}")
                return False
        return True
    
    def prompt_for_credentials(self) -> Tuple[Optional[str], Optional[str]]:
        """
        Interactive prompt for credentials.
        
        Returns:
            Tuple of (username, password) or (None, None) if cancelled
        """
        print("\n" + "=" * 60)
        print("Enter your Gmail credentials:")
        print("(Use an App Password if you have 2FA enabled)")
        print("  → Google Account → Security → App passwords")
        print("=" * 60)
        
        username = input("  Email: ").strip()
        password = getpass.getpass("  Password: ")
        
        if not username or not password:
            logger.warning("Username or password was empty")
            print("\nError: Username and password are required.")
            return None, None
        
        logger.info(f"Credentials entered for user: {username}")
        return username, password
    
    def prompt_to_save(self, username: str, password: str) -> bool:
        """
        Ask user if they want to save credentials.
        
        Args:
            username: Email (for display)
            password: Password (for saving)
        
        Returns:
            True if saved, False otherwise
        """
        print("\n" + "-" * 60)
        print("SECURITY WARNING:")
        print("  Credentials will be saved in PLAIN TEXT to:")
        print(f"    {self.config_path.absolute()}")
        print("  Only save if this is YOUR PRIVATE COMPUTER!")
        print("  Delete this file if you no longer want saved credentials.")
        print("-" * 60)
        
        choice = input("\nSave credentials for next time? (yes/no): ").strip().lower()
        
        if choice in ('yes', 'y'):
            return self.save(username, password)
        
        logger.info("User chose not to save credentials")
        return False
    
    def get_credentials(self) -> Tuple[Optional[str], Optional[str]]:
        """
        Main entry point - gets credentials with full user interaction.
        
        Flow:
        1. Check for saved credentials
        2. If found, offer to use them
        3. Otherwise (or if declined), prompt for new credentials
        4. Ask if user wants to save new credentials
        
        Returns:
            Tuple of (username, password) or (None, None)
        """
        # Check for saved credentials
        saved = self.load()
        
        if saved:
            saved_user = saved['username']
            print(f"\nSaved credentials found for: {saved_user}")
            print("  [1] Use saved credentials")
            print("  [2] Enter new credentials")
            print("  [3] Delete saved credentials and enter new ones")
            
            choice = input("\nChoice (1-3): ").strip()
            logger.info(f"User credential choice: {choice}")
            
            if choice == '1':
                return saved['username'], saved['password']
            
            elif choice == '3':
                if self.delete():
                    print("Saved credentials deleted.")
                else:
                    print("Warning: Could not delete saved credentials.")
                # Fall through to prompt for new
        
        # Prompt for new credentials
        username, password = self.prompt_for_credentials()
        
        if username and password:
            # Ask to save
            self.prompt_to_save(username, password)
        
        return username, password
