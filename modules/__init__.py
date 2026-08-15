"""
LMAgent Modules

Each module is a self-contained unit with a specific responsibility:
- gmail: Gmail IMAP connection and email downloading
- browser: Web browser automation with popup handling
- extractors: Content extraction from HTML
- link_processor: Main workflow orchestration

Modules communicate through the core.ProcessingContext, not direct calls.
"""
