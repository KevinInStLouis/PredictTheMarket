import re

with open('modules/article_processor.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Replace generate_question_dual_llm
old_gen = '''    # -----------------------------------------------------------------------
    # Dual-LLM question generation + databaser-ready output
    # -----------------------------------------------------------------------
    def generate_question_dual_llm(self, article: Dict[str, str]) -> Optional[str]:
        """
        Generate a stock-analysis question from an article using BOTH LLM endpoints
        simultaneously, then use an LLM judge to pick the better response.
        
        Respects cfg.question_gen_mode:
          - "off": skip entirely
          - "single_llm": use only one endpoint (primary)
          - "dual_llm": use both endpoints + judge (default)
          - "post_process": stub for future batch mode
        """
        if self.cfg.skip_question_gen or self.cfg.question_gen_mode == "off":
            logger.debug("Question generation disabled by config")
            return None
        
        title = article.get('title', 'Unknown')[:50]
        logger.info(f"Question generation ({self.cfg.question_gen_mode}) for: {title}")
        
        content = article.get('content', '')
        original_len = len(content)
        if len(content) > 4000:
            content = content[:4000] + "..."
            logger.warning(f"Question-gen content truncated: {original_len} -> 4000")
        
        self._size_debug(f"question_gen_content[{title}]", content, 4000)
        
        base_prompt = (
            'Include the date. Please create a question, which begins with "is" '
            "(assuming that the particular nyse company is already named), "
            "to ask based on the following facts and to determine for each "
            "company on the NYSE whether it is bullish, bearish, or neutral:\n\n"
        )
        full_prompt = base_prompt + content
        
        system_prompt = (
            "You are a financial analyst. Generate ONE stock-analysis question "
            "that begins with 'is' and can be answered bullish, bearish, or neutral "
            "for any NYSE company. Output ONLY the question text."
        )
        
        payload = {
            "system": system_prompt,
            "prompt": full_prompt,
            "num_predict": 256,
            "temperature": 0.3,
            "stream": False,
        }
        
        questions: List[str] = []
        
        if self.cfg.question_gen_mode == "single_llm":
            # Single endpoint path
            t0 = time.perf_counter()
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": full_prompt}
                    ],
                    max_tokens=256,
                    temperature=0.3
                )
                dt_ms = round((time.perf_counter() - t0) * 1000, 1)
                self._debug_stats["total_llm_time_ms"] += dt_ms
                text = response.strip('"').strip("'").strip()
                if text:
                    questions.append(text)
                    logger.info(f"Single-LLM generated in {dt_ms}ms: {text[:80]}...")
            except Exception as e:
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"Single-LLM question gen failed ({dt_ms}ms): {e}")
        else:
            # Dual-LLM path (default)
            t0 = time.perf_counter()
            try:
                router = get_router()
                results = router.query_all_endpoints(payload, timeout=(10, 120))
            except Exception as e:
                logger.error(f"Router parallel query failed: {e}")
                results = []
            
            router_dt_ms = round((time.perf_counter() - t0) * 1000, 1)
            logger.info(f"Parallel query round-trip: {router_dt_ms}ms")
            
            for idx, data, err in results:
                ep_url = router._endpoints[idx].url if idx < len(router._endpoints) else "unknown"
                if err or not data:
                    logger.warning(f"Endpoint {idx} ({ep_url}) failed: {err}")
                    continue
                text = (data.get("response") or "").strip()
                text = text.strip('"').strip("'").strip()
                if text:
                    questions.append(text)
                    logger.info(f"Endpoint {idx} ({ep_url}) generated: {text[:80]}...")
        
        if not questions:
            logger.warning("No questions generated from any endpoint")
            self._debug_stats["questions_failed"] += 1
            return None
        
        if len(questions) == 1:
            logger.info("Only one endpoint returned a question; using it")
            self._debug_stats["questions_generated"] += 1
            return questions[0]
        
        # Judge path
        winner = self._judge_questions(
            q1=questions[0],
            q2=questions[1],
            article_summary=article.get('summary') or article.get('title', ''),
        )
        if winner:
            self._debug_stats["questions_generated"] += 1
        else:
            self._debug_stats["questions_failed"] += 1
        return winner'''

new_gen = '''    # -----------------------------------------------------------------------
    # Fact extraction
    # -----------------------------------------------------------------------
    def extract_facts(self, article: Dict[str, str], max_retries: int = 1) -> List[str]:
        """
        Extract specific factual claims from an article that could affect stock ratings.
        Returns a list of fact strings. Ignores narrative fluff, opinions, and filler.
        """
        title = article.get('title', 'Unknown')[:60]
        content = article.get('content', '')
        
        if len(content) > 6000:
            content = content[:6000] + "..."
        
        system_prompt = (
            "You are a financial fact extractor. Read the article and list ONLY the specific "
            "factual claims that could help determine whether a stock is bullish, bearish, or neutral. "
            "Ignore narrative fluff, author opinions, and background context. "
            "Focus on: hard numbers, revenue/growth data, market trends, product launches, "
            "regulatory changes, and consumer behavior shifts. "
            "Return a JSON array of strings. Each string is one fact. "
            "If no stock-relevant facts exist, return []."
        )
        
        user_prompt = f"Article: {title}\\n\\n{content}\\n\\nExtract stock-relevant facts as JSON array."
        
        for attempt in range(max_retries + 1):
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    max_tokens=512,
                    temperature=0.1
                )
                
                json_match = re.search(r'```(?:json)?\\s*(\\[.*?\\])\\s*```', response, re.DOTALL)
                if json_match:
                    json_str = json_match.group(1)
                else:
                    json_str = response.strip()
                
                if not json_str.startswith('['):
                    array_match = re.search(r'(\\[.*\\])', json_str, re.DOTALL)
                    if array_match:
                        json_str = array_match.group(1)
                
                facts = json.loads(json_str)
                if isinstance(facts, list):
                    facts = [f.strip() for f in facts if isinstance(f, str) and f.strip()]
                    logger.info(f"Extracted {len(facts)} facts from '{title}'")
                    return facts
                else:
                    logger.warning(f"Fact extraction returned non-list: {type(facts)}")
                    return []
                    
            except json.JSONDecodeError as e:
                if attempt < max_retries:
                    logger.warning(f"JSON parse failed for facts, retrying...")
                    continue
                logger.error(f"Failed to parse facts JSON: {e}")
                return []
            except Exception as e:
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"Fact extraction failed for '{title}': {e}")
                return []
        
        return []

    # -----------------------------------------------------------------------
    # Dual-LLM question generation + databaser-ready output
    # -----------------------------------------------------------------------
    def generate_question_dual_llm(self, fact: str, context: str = "") -> Optional[str]:
        """
        Generate a stock-analysis question from a single factual claim.
        
        Respects cfg.question_gen_mode:
          - "off": skip entirely
          - "single_llm": use only one endpoint (primary)
          - "dual_llm": use both endpoints + judge (default)
          - "post_process": stub for future batch mode
        """
        if self.cfg.skip_question_gen or self.cfg.question_gen_mode == "off":
            logger.debug("Question generation disabled by config")
            return None
        
        label = context[:50] if context else fact[:50]
        logger.info(f"Question generation ({self.cfg.question_gen_mode}) for fact: {label}")
        
        self._size_debug(f"question_gen_fact[{label}]", fact, 4000)
        
        base_prompt = (
            'Please create a single question, which begins with "Is" '
            "(assuming that the particular NYSE company is already named), "
            "to ask based on the following fact and to determine for each "
            "company on the NYSE whether it is bullish, bearish, or neutral:\\n\\n"
        )
        full_prompt = base_prompt + fact
        
        system_prompt = (
            "You are a financial analyst. Generate ONE stock-analysis question "
            "that begins with 'Is' and can be answered bullish, bearish, or neutral "
            "for any NYSE company. Output ONLY the question text."
        )
        
        payload = {
            "system": system_prompt,
            "prompt": full_prompt,
            "num_predict": 256,
            "temperature": 0.3,
            "stream": False,
        }
        
        questions: List[str] = []
        dt_ms = 0.0
        
        if self.cfg.question_gen_mode == "single_llm":
            t0 = time.perf_counter()
            try:
                self._debug_stats["llm_calls_made"] += 1
                _post = self._get_llm_client()
                response = _post(
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": full_prompt}
                    ],
                    max_tokens=256,
                    temperature=0.3
                )
                dt_ms = round((time.perf_counter() - t0) * 1000, 1)
                self._debug_stats["total_llm_time_ms"] += dt_ms
                text = response.strip('"').strip("'").strip()
                # Extract only the question line if LLM prepended junk
                for line in text.splitlines():
                    line = line.strip()
                    if re.match(r'^(Is|Are|Does|Will|Can|Has|Have)\\b', line, re.IGNORECASE):
                        text = line
                        break
                if text:
                    questions.append(text)
                    logger.info(f"Single-LLM generated in {dt_ms}ms: {text[:80]}...")
            except Exception as e:
                self._debug_stats["llm_calls_failed"] += 1
                logger.error(f"Single-LLM question gen failed ({dt_ms}ms): {e}")
        else:
            t0 = time.perf_counter()
            try:
                router = get_router()
                results = router.query_all_endpoints(payload, timeout=(10, 120))
            except Exception as e:
                logger.error(f"Router parallel query failed: {e}")
                results = []
            
            router_dt_ms = round((time.perf_counter() - t0) * 1000, 1)
            logger.info(f"Parallel query round-trip: {router_dt_ms}ms")
            
            for idx, data, err in results:
                ep_url = router._endpoints[idx].url if idx < len(router._endpoints) else "unknown"
                if err or not data:
                    logger.warning(f"Endpoint {idx} ({ep_url}) failed: {err}")
                    continue
                text = (data.get("response") or "").strip()
                text = text.strip('"').strip("'").strip()
                for line in text.splitlines():
                    line = line.strip()
                    if re.match(r'^(Is|Are|Does|Will|Can|Has|Have)\\b', line, re.IGNORECASE):
                        text = line
                        break
                if text:
                    questions.append(text)
                    logger.info(f"Endpoint {idx} ({ep_url}) generated: {text[:80]}...")
        
        if not questions:
            logger.warning("No questions generated from any endpoint")
            self._debug_stats["questions_failed"] += 1
            return None
        
        if len(questions) == 1:
            logger.info("Only one endpoint returned a question; using it")
            self._debug_stats["questions_generated"] += 1
            return questions[0]
        
        # Judge path
        winner = self._judge_questions(
            q1=questions[0],
            q2=questions[1],
            article_summary=context or fact[:200],
        )
        if winner:
            self._debug_stats["questions_generated"] += 1
        else:
            self._debug_stats["questions_failed"] += 1
        return winner'''

content = content.replace(old_gen, new_gen)

# 2. Replace save_databaser_ready
old_save = '''    def save_databaser_ready(
        self,
        article: Dict[str, str],
        question: str,
        output_dir: Path,
    ) -> Path:
        """Save article with the winning question prepended for databaser ingestion."""
        output_dir.mkdir(parents=True, exist_ok=True)

        title = article.get('title', 'Untitled')
        safe_title = re.sub(r"[^\\w\\-]", "_", title)[:50]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = output_dir / f"databaser_ready_{timestamp}_{safe_title}.txt"

        lines = [
            f"GENERATED QUESTION: {question}",
            f"SOURCE: {article.get('source', 'Unknown')}",
            f"DATE: {article.get('date', 'Unknown')}",
            f"TITLE: {title}",
            "",
            "--- ARTICLE ---",
            "",
            article.get('content', ''),
        ]

        file_path.write_text("\\n".join(lines), encoding="utf-8")
        logger.info(f"Saved databaser-ready file: {file_path}")
        return file_path'''

new_save = '''    def save_databaser_ready(
        self,
        article: Dict[str, str],
        question: str,
        fact: str,
        output_dir: Path,
    ) -> Path:
        """Save fact + question pair for databaser ingestion."""
        output_dir.mkdir(parents=True, exist_ok=True)

        title = article.get('title', 'Untitled')
        safe_title = re.sub(r"[^\\w\\-]", "_", title)[:40]
        safe_fact = re.sub(r"[^\\w\\-]", "_", fact)[:40]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_path = output_dir / f"databaser_ready_{timestamp}_{safe_title}_{safe_fact}.txt"

        lines = [
            f"GENERATED QUESTION: {question}",
            f"SOURCE: {article.get('source', 'Unknown')}",
            f"DATE: {article.get('date', 'Unknown')}",
            f"TITLE: {title}",
            "",
            "--- FACT ---",
            "",
            fact,
        ]

        file_path.write_text("\\n".join(lines), encoding="utf-8")
        logger.info(f"Saved databaser-ready file: {file_path}")
        return file_path'''

content = content.replace(old_save, new_save)

with open('modules/article_processor.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Patched article_processor.py')
