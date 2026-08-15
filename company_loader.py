"""
Company loading utilities.
"""
from __future__ import annotations
import csv
from pathlib import Path
from typing import List

from models import Company


def find_companies_csv(path: Path) -> Path:
    """
    Find the companies CSV file.
    If path is a file, return it.
    If path is a directory, look for 'nyse-listed.csv' or any .csv file.
    """
    if path.is_file():
        return path
    
    if not path.is_dir():
        raise FileNotFoundError(f"Companies path not found: {path}")
    
    # Prefer nyse-listed.csv
    preferred = path / "nyse-listed.csv"
    if preferred.exists():
        return preferred
    
    # Fall back to first CSV found
    csvs = sorted(path.glob("*.csv"))
    if not csvs:
        raise FileNotFoundError(f"No .csv files found in: {path}")
    
    return csvs[0]


def load_companies(path: Path) -> List[Company]:
    """
    Load companies from CSV file.
    
    Handles various CSV formats with headers like:
    - "ACT Symbol", "Company Name"
    - "Symbol", "Security Name"  
    - "Ticker", "Name"
    
    Filters out symbols ending in .U, .W, .R (units, warrants, rights)
    """
    csv_path = find_companies_csv(path)
    
    companies: List[Company] = []
    
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        
        if not reader.fieldnames:
            raise ValueError("CSV has no header row")
        
        headers = [h.strip() for h in reader.fieldnames if h]
        
        # Detect symbol column
        sym_col = None
        for candidate in ["ACT Symbol", "Symbol", "Ticker", "ticker", "symbol"]:
            if candidate in headers:
                sym_col = candidate
                break
        
        # Detect name column
        name_col = None
        for candidate in ["Company Name", "Security Name", "Name", "Company", "name", "company"]:
            if candidate in headers:
                name_col = candidate
                break
        
        if not sym_col:
            raise ValueError(f"Could not find symbol/ticker column. Headers: {headers}")
        
        for row in reader:
            ticker = (row.get(sym_col) or "").strip()
            name = (row.get(name_col) or "").strip() if name_col else ""
            
            if not ticker:
                continue
            
            # Filter out special securities
            if ticker.endswith(".U") or ticker.endswith(".W") or ticker.endswith(".R"):
                continue
            
            companies.append(Company(ticker=ticker, name=name))
    
    return companies
