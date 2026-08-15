"""
Blocklist Manager

View and manage blocked URLs for the text capture workflow.

Usage:
    python manage_blocklist.py              # Interactive menu
    python manage_blocklist.py --stats      # Show statistics
    python manage_blocklist.py --add URL --category ad      # Add URL
    python manage_blocklist.py --remove URL                 # Remove URL
    python manage_blocklist.py --list ad                    # List by category
    python manage_blocklist.py --search keyword             # Search URLs
    python manage_blocklist.py --clear --category ad        # Clear category
"""
from __future__ import annotations

import json
import argparse
import sys
from pathlib import Path
from collections import Counter
from urllib.parse import urlparse

BLOCKLIST_JSON = Path("debugging/blocklist.json")
BLOCK_CATEGORIES = ['ad', 'not_useful', 'broken', 'paywall', 'video', 'other']


def load_blocklist() -> dict:
    """Load blocklist from JSON file."""
    if not BLOCKLIST_JSON.exists():
        return {cat: set() for cat in BLOCK_CATEGORIES}
    
    try:
        with open(BLOCKLIST_JSON, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return {cat: set(urls) for cat, urls in data.items()}
    except:
        return {cat: set() for cat in BLOCK_CATEGORIES}


def save_blocklist(blocklist: dict):
    """Save blocklist to JSON file."""
    BLOCKLIST_JSON.parent.mkdir(parents=True, exist_ok=True)
    data = {cat: sorted(list(urls)) for cat, urls in blocklist.items()}
    with open(BLOCKLIST_JSON, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)


def get_all_blocked_urls(blocklist: dict) -> set:
    """Get all blocked URLs across all categories."""
    all_urls = set()
    for urls in blocklist.values():
        all_urls.update(urls)
    return all_urls


def show_stats(blocklist: dict):
    """Display blocklist statistics."""
    print()
    print("=" * 60)
    print("  BLOCKLIST STATISTICS")
    print("=" * 60)
    
    total = 0
    for category in BLOCK_CATEGORIES:
        count = len(blocklist.get(category, set()))
        total += count
        percentage = (count / total * 100) if total > 0 else 0
        print(f"  {category:15s}: {count:4d} ({percentage:5.1f}%)")
    
    print("-" * 60)
    print(f"  {'TOTAL':15s}: {total:4d}")
    print("=" * 60)
    print(f"\nFile location: {BLOCKLIST_JSON}")


def list_by_category(blocklist: dict, category: str = None):
    """List blocked URLs by category."""
    if category and category not in BLOCK_CATEGORIES:
        print(f"Invalid category. Valid: {', '.join(BLOCK_CATEGORIES)}")
        return
    
    categories = [category] if category else BLOCK_CATEGORIES
    
    for cat in categories:
        urls = sorted(blocklist.get(cat, set()))
        print()
        print(f"  {cat.upper()} ({len(urls)} URLs)")
        print("  " + "-" * 56)
        
        for i, url in enumerate(urls[:20], 1):
            domain = urlparse(url).netloc[:40]
            print(f"  {i:3d}. [{domain}] {url[:50]}...")
        
        if len(urls) > 20:
            print(f"      ... and {len(urls) - 20} more")


def add_url(blocklist: dict, url: str, category: str) -> bool:
    """Add URL to blocklist."""
    if category not in BLOCK_CATEGORIES:
        print(f"Invalid category: {category}")
        print(f"Valid categories: {', '.join(BLOCK_CATEGORIES)}")
        return False
    
    blocklist[category].add(url)
    save_blocklist(blocklist)
    print(f"✓ Added to '{category}': {url[:60]}...")
    return True


def remove_url(blocklist: dict, url: str) -> bool:
    """Remove URL from all categories."""
    found = False
    for category in BLOCK_CATEGORIES:
        if url in blocklist[category]:
            blocklist[category].remove(url)
            found = True
            print(f"✓ Removed from '{category}': {url[:60]}...")
    
    if found:
        save_blocklist(blocklist)
        return True
    else:
        print(f"URL not found in blocklist: {url[:60]}...")
        return False


def search_urls(blocklist: dict, keyword: str):
    """Search for URLs containing keyword."""
    keyword_lower = keyword.lower()
    matches = []
    
    for category, urls in blocklist.items():
        for url in urls:
            if keyword_lower in url.lower():
                matches.append((category, url))
    
    if not matches:
        print(f"No URLs found containing '{keyword}'")
        return
    
    print(f"\nFound {len(matches)} URLs containing '{keyword}':")
    print()
    
    for category, url in matches[:30]:
        print(f"  [{category:12s}] {url[:60]}...")
    
    if len(matches) > 30:
        print(f"  ... and {len(matches) - 30} more")


def clear_category(blocklist: dict, category: str) -> bool:
    """Clear all URLs from a category."""
    if category not in BLOCK_CATEGORIES:
        print(f"Invalid category: {category}")
        return False
    
    count = len(blocklist[category])
    confirm = input(f"Clear all {count} URLs from '{category}'? (yes/no): ").strip().lower()
    
    if confirm == 'yes':
        blocklist[category] = set()
        save_blocklist(blocklist)
        print(f"✓ Cleared {count} URLs from '{category}'")
        return True
    else:
        print("Cancelled.")
        return False


def show_domain_breakdown(blocklist: dict):
    """Show breakdown by domain."""
    domains = Counter()
    for urls in blocklist.values():
        for url in urls:
            domain = urlparse(url).netloc
            domains[domain] += 1
    
    print()
    print("=" * 60)
    print("  BLOCKLIST BY DOMAIN")
    print("=" * 60)
    
    for domain, count in domains.most_common(20):
        print(f"  {domain:45s}: {count:4d}")
    
    if len(domains) > 20:
        print(f"  ... and {len(domains) - 20} more domains")
    
    print("=" * 60)
    print(f"  Total unique domains: {len(domains)}")


def interactive_menu():
    """Interactive menu for managing blocklist."""
    blocklist = load_blocklist()
    
    while True:
        print()
        print("=" * 60)
        print("  BLOCKLIST MANAGER")
        print("=" * 60)
        total = sum(len(v) for v in blocklist.values())
        print(f"  Total blocked URLs: {total}")
        print()
        print("  [1] View statistics")
        print("  [2] List by category")
        print("  [3] Add URL to blocklist")
        print("  [4] Remove URL from blocklist")
        print("  [5] Search URLs")
        print("  [6] Domain breakdown")
        print("  [7] Clear category")
        print("  [8] Exit")
        print("=" * 60)
        
        choice = input("\nSelect option (1-8): ").strip()
        
        if choice == "1":
            show_stats(blocklist)
        
        elif choice == "2":
            print()
            print("Categories:")
            for i, cat in enumerate(BLOCK_CATEGORIES, 1):
                print(f"  [{i}] {cat}")
            print("  [a] All categories")
            
            cat_choice = input("\nSelect (1-6 or 'a'): ").strip().lower()
            
            if cat_choice == 'a':
                list_by_category(blocklist)
            else:
                try:
                    idx = int(cat_choice) - 1
                    if 0 <= idx < len(BLOCK_CATEGORIES):
                        list_by_category(blocklist, BLOCK_CATEGORIES[idx])
                except ValueError:
                    print("Invalid choice.")
        
        elif choice == "3":
            url = input("Enter URL to block: ").strip()
            if not url:
                print("No URL entered.")
                continue
            
            print()
            print("Categories:")
            for i, cat in enumerate(BLOCK_CATEGORIES, 1):
                print(f"  [{i}] {cat}")
            
            cat_choice = input("\nSelect category (1-6): ").strip()
            try:
                idx = int(cat_choice) - 1
                if 0 <= idx < len(BLOCK_CATEGORIES):
                    add_url(blocklist, url, BLOCK_CATEGORIES[idx])
                else:
                    print("Invalid category.")
            except ValueError:
                print("Invalid input.")
        
        elif choice == "4":
            url = input("Enter URL to unblock (or part of URL): ").strip()
            if not url:
                print("No URL entered.")
                continue
            
            # Search for matching URLs
            all_urls = get_all_blocked_urls(blocklist)
            matches = [u for u in all_urls if url.lower() in u.lower()]
            
            if not matches:
                print(f"No URLs found matching '{url}'")
                continue
            
            print(f"\nFound {len(matches)} matching URLs:")
            for i, u in enumerate(matches[:10], 1):
                print(f"  [{i}] {u[:70]}...")
            
            if len(matches) == 1:
                confirm = input("\nRemove this URL? (yes/no): ").strip().lower()
                if confirm == 'yes':
                    remove_url(blocklist, matches[0])
            else:
                idx = input("\nEnter number to remove (or 'all' to remove all, 'c' to cancel): ").strip()
                if idx == 'all':
                    for u in matches:
                        remove_url(blocklist, u)
                elif idx == 'c':
                    print("Cancelled.")
                else:
                    try:
                        remove_url(blocklist, matches[int(idx) - 1])
                    except (ValueError, IndexError):
                        print("Invalid selection.")
        
        elif choice == "5":
            keyword = input("Enter search keyword: ").strip()
            if keyword:
                search_urls(blocklist, keyword)
        
        elif choice == "6":
            show_domain_breakdown(blocklist)
        
        elif choice == "7":
            print()
            print("Categories:")
            for i, cat in enumerate(BLOCK_CATEGORIES, 1):
                print(f"  [{i}] {cat}")
            
            cat_choice = input("\nSelect category to clear (1-6): ").strip()
            try:
                idx = int(cat_choice) - 1
                if 0 <= idx < len(BLOCK_CATEGORIES):
                    clear_category(blocklist, BLOCK_CATEGORIES[idx])
                else:
                    print("Invalid category.")
            except ValueError:
                print("Invalid input.")
        
        elif choice == "8":
            print("Goodbye!")
            break
        
        else:
            print("Invalid choice.")
        
        input("\nPress Enter to continue...")


def main():
    parser = argparse.ArgumentParser(
        description='Manage blocklist for text capture workflow'
    )
    parser.add_argument('--stats', action='store_true',
                        help='Show statistics')
    parser.add_argument('--list', metavar='CATEGORY',
                        help=f'List URLs in category ({", ".join(BLOCK_CATEGORIES)})')
    parser.add_argument('--add', metavar='URL',
                        help='Add URL to blocklist')
    parser.add_argument('--category', metavar='CAT',
                        choices=BLOCK_CATEGORIES,
                        help=f'Category for --add ({", ".join(BLOCK_CATEGORIES)})')
    parser.add_argument('--remove', metavar='URL',
                        help='Remove URL from blocklist')
    parser.add_argument('--search', metavar='KEYWORD',
                        help='Search for URLs containing keyword')
    parser.add_argument('--domains', action='store_true',
                        help='Show domain breakdown')
    parser.add_argument('--clear', action='store_true',
                        help='Clear category (use with --category)')
    
    args = parser.parse_args()
    
    # If no args, run interactive menu
    if len(sys.argv) == 1:
        interactive_menu()
        return
    
    blocklist = load_blocklist()
    
    if args.stats:
        show_stats(blocklist)
    
    elif args.list:
        list_by_category(blocklist, args.list)
    
    elif args.add:
        if not args.category:
            print("Error: --add requires --category")
            sys.exit(1)
        add_url(blocklist, args.add, args.category)
    
    elif args.remove:
        remove_url(blocklist, args.remove)
    
    elif args.search:
        search_urls(blocklist, args.search)
    
    elif args.domains:
        show_domain_breakdown(blocklist)
    
    elif args.clear:
        if not args.category:
            print("Error: --clear requires --category")
            sys.exit(1)
        clear_category(blocklist, args.category)
    
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
