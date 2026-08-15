with open('modules/article_processor.py', 'r', encoding='utf-8') as f:
    content = f.read()

old_prompt = (
    "You are a financial fact extractor. Read the article and list the specific "
    "factual claims that could help evaluate NYSE companies. "
    "Include: hard numbers, sales data, consumer demand trends, product launches, "
    "market expansions, pricing changes, and shifts in consumer behavior. "
    "Ignore pure narrative fluff and author opinions, but DO include concrete "
    "trend data and product performance metrics even if they are not explicitly "
    "tied to a specific ticker symbol. "
    "Return a JSON array of strings. Each string is one fact. "
    "If no useful facts exist, return []."
)

new_prompt = (
    "Extract only factual claims that mention numbers, percentages, company names, "
    "product names, sales trends, or consumer demand data. "
    "Ignore narrative, opinions, and background stories. "
    "Return ONLY a JSON array of strings. Example: [\"Sales of X rose 20% in 2024\", \"Company Y launched product Z\"]. "
    "If nothing matches, return []."
)

if old_prompt not in content:
    print('OLD PROMPT NOT FOUND')
    # Try to find what the current prompt looks like
    import re
    m = re.search(r'system_prompt = \((.*?)\)', content, re.DOTALL)
    if m:
        print('Found:', repr(m.group(1)[:200]))
else:
    content = content.replace(old_prompt, new_prompt)
    with open('modules/article_processor.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Updated prompt')
