import re

with open('modules/article_processor.py', 'r', encoding='utf-8') as f:
    content = f.read()

start = content.find('    def _fast_segment_by_separators(self, text: str) -> Optional[List[Dict[str, str]]]:')
end = content.find('    def segment_articles(self, text: str) -> List[Dict[str, str]]:')

old = content[start:end]

new_method = '''    def _fast_segment_by_separators(self, text: str) -> Optional[List[Dict[str, str]]]:
        """
        Fast non-LLM segmentation for pre-formatted articles with separator lines.
        Looks for '====' or '----' separator blocks.
        Merges metadata-only parts with their content-only neighbors.
        Returns articles list or None if no separators found.
        """
        if not re.search(r'\n[=-]{4,}\s*\n', text):
            logger.debug("No separator lines found; falling back to LLM segmentation")
            return None
        
        logger.info("Fast separator-based segmentation detected")
        parts = re.split(r'\n[=-]{4,}\s*\n', text)
        articles = []
        seen_titles: set[str] = set()
        pending_meta: Optional[Dict[str, str]] = None
        
        for part in parts:
            part = part.strip()
            if not part or len(part) < 10:
                continue
            
            lines = part.splitlines()
            
            # Join MIME continuation lines (e.g., TITLE: wrapped across lines)
            merged_lines: List[str] = []
            for line in lines:
                stripped = line.strip()
                if merged_lines and re.match(r'=\?[^?]+\?[BbQq]\?', stripped) and merged_lines[-1].strip().endswith('?='):
                    merged_lines[-1] = merged_lines[-1] + ' ' + stripped
                else:
                    merged_lines.append(line)
            lines = merged_lines
            
            has_title_header = False
            explicit_title = "Unknown"
            source = "Unknown"
            raw_lines: List[str] = []
            
            for line in lines:
                stripped = line.strip()
                if not stripped:
                    continue
                if self._is_cruft_line(stripped):
                    continue
                if stripped.upper().startswith("SOURCE:") or stripped.upper().startswith("URL:"):
                    source = stripped.split(":", 1)[1].strip() if ":" in stripped else source
                    continue
                if stripped.upper().startswith("TITLE:"):
                    has_title_header = True
                    explicit_title = self._decode_mime_header(stripped.split(":", 1)[1].strip())
                    continue
                raw_lines.append(self._decode_mime_header(stripped))
            
            # Determine title
            if has_title_header:
                title = explicit_title
            elif pending_meta and raw_lines:
                title = pending_meta.get("title", "Unknown")
                if source == "Unknown":
                    source = pending_meta.get("source", "Unknown")
                pending_meta = None
            else:
                title = "Unknown"
                for candidate in raw_lines:
                    if not self._is_weak_title(candidate):
                        title = candidate[:150]
                        break
                if title == "Unknown" and raw_lines:
                    title = raw_lines[0][:150]
            
            # Remove auto-detected title line from raw_lines
            if not has_title_header and title != "Unknown" and raw_lines:
                if raw_lines[0] == title or raw_lines[0].startswith(title):
                    raw_lines = raw_lines[1:]
            
            # Merge title continuations (e.g., "AI OF A" + "THOUSAND FACES")
            if title != "Unknown" and raw_lines:
                first = raw_lines[0].strip()
                if first.isupper() and len(first) <= 40 and not any(c in first for c in '.!?'):
                    title = f"{title} {first}"
                    raw_lines = raw_lines[1:]
            
            content = "\n".join(raw_lines).strip()
            content = self._clean_article_content(content)
            
            # If this part has a title but almost no content, treat it as metadata
            if title != "Unknown" and len(content) < 30:
                pending_meta = {"title": title, "source": source}
                continue
            
            if len(content) < 30:
                pending_meta = None
                continue
            
            if title in seen_titles:
                logger.debug(f"Skipping duplicate article: {title[:60]}")
                continue
            seen_titles.add(title)
            
            content = self._decode_mime_header(content)
            
            articles.append({
                "title": title,
                "source": source,
                "date": None,
                "content": content,
            })
            pending_meta = None
        
        logger.info(f"Fast segmentation extracted {len(articles)} unique articles")
        return articles if articles else None
    
'''

content = content.replace(old, new_method)
with open('modules/article_processor.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Replaced _fast_segment_by_separators')
