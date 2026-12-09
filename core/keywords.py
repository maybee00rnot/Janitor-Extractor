# core/keywords.py
import re
import json
import requests

STOPWORDS = set("a an the and or but in on at to for of with by from as is are was were be been being have has had do does did will would can could should may might must this that these those it its".split())

def extract_nlp(text):
    names = set(re.findall(r'\b[A-Z][a-z]{2,}\b', text))
    words = re.findall(r'\b[a-z]{4,}\b', text.lower())
    nouns = set(w for w in words if w not in STOPWORDS)
    return list(names) + list(nouns)[:100]

def extract_llm(text, api_key, endpoint, model):
    """Первый запрос: генерим общие триггеры для выбивания лора (до 150 слов)."""
    prompt = f"""You are an expert NLP engineer. 
Your task is to extract EVERY possible specific key entity from the provided text. This text belongs to a massive lorebook. I need to activate ALL hidden lorebooks on the server, so quantity and coverage are critical.

Rules:
1. Extract up to 150 keywords. 
2. Focus on: Proper nouns (names, locations, factions), specific objects, unique traits, short adjective+noun phrases, unique terms.
3. DO NOT include: Generic words, verbs, common stop words.
4. Provide both English and Russian translations for the keys where applicable. For Russian, generate a JavaScript Regex with strict boundaries: (?<![а-яёА-ЯЁ]) at start, (?![а-яёА-ЯЁ]) at end. Group endings.

Output a valid JSON object with two arrays: "trigger_words" and "lorebook_keys".
- "trigger_words": Plain text words/phrases (English + Russian) for basic chat triggering. 
- "lorebook_keys": The actual keys for SillyTavern JSON. English = plain text. Russian = /regex/g.

Output ONLY JSON.

Example:
{{
  "trigger_words": ["Vulture", "Mountain Day", "Громкий звук", "Кэрол"],
  "lorebook_keys": ["Vulture", "Mountain Day", "/(?<![а-яёА-ЯЁ])[Гг]ромк(?:ий|ого|ому|им|ом|ая|ой|ую|ое|ые|ых|ими)?\\s+звук(?:а|у|ом|е|и|ов|ам|ами|ах)?(?![а-яёА-ЯЁ])/g", "/(?<![а-яёА-ЯЁ])[Кк]эрол(?:а|у|ом|е)?(?![а-яёА-ЯЁ])/g"]
}}

Text:
{text[:8000]}
"""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1}
    endpoint = endpoint.rstrip('/')
    try:
        # УВЕЛИЧИЛИ ТАЙМАУТ ДО 300 СЕКУНД (5 МИНУТ)
        r = requests.post(f"{endpoint}/chat/completions", headers=headers, json=payload, timeout=300)
        if r.status_code == 200:
            content = r.json()['choices'][0]['message']['content']
            m = re.search(r'\{.*\}', content, re.DOTALL)
            if m: return json.loads(m.group(0))
            return {}
        else:
            print(f"[!] LLM API error: {r.status_code} {r.text[:200]}")
            return {}
    except Exception as e:
        print(f"[!] LLM request failed: {e}")
        return {}

def split_and_generate_keys(raw_lore, api_key, endpoint, model):
    """Второй запрос: разбиваем сырой текст на записи и генерим ключи для каждой (EN + RU)."""
    if not raw_lore or not raw_lore.strip():
        return []
    
    chunks = [raw_lore[i:i+12000] for i in range(0, len(raw_lore), 12000)]
    all_entries = []
    
    for chunk_idx, chunk in enumerate(chunks):
        print(f"      ... обработка части {chunk_idx+1} из {len(chunks)} ({len(chunk)} символов)")
        prompt = f"""You are an expert NLP engineer and JavaScript Regex specialist.
Your task is to split the provided raw lore text into logical, distinct entries (e.g., one entry per character, location, faction, or item).
For EACH entry:
1. Create a short title.
2. Extract 3 to 5 highly specific keywords from the text (e.g., proper names, locations, specific items). No generic words.
   - For EACH keyword, you MUST provide TWO versions in the output "keys" array:
     - An ENGLISH version (plain text, e.g., "Heath", "Mountain Day").
     - A RUSSIAN version (as a JavaScript Regex). Translate the English keyword to Russian and build the regex.
       - Use strict boundaries: (?<![а-яёА-ЯЁ]) at start, (?![а-яёА-ЯЁ]) at end.
       - Group endings using (?:...): e.g., [Хх]ит(?:а|у|ом|е)? or [Гг]ор(?:ы|е|у|ой|ами|ах)?
   - The "keys" array should contain BOTH the English and Russian versions combined.
3. Preserve the original text block exactly for the content.

Output ONLY a valid JSON array. No markdown.
Format: [{{"title": "Entry Title", "keys": ["English Key", "Russian Regex"], "content": "exact original text"}}]

Raw text:
{chunk}
"""
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1}
        endpoint = endpoint.rstrip('/')
        try:
            # УВЕЛИЧИЛИ ТАЙМАУТ ДО 300 СЕКУНД (5 МИНУТ)
            r = requests.post(f"{endpoint}/chat/completions", headers=headers, json=payload, timeout=300)
            if r.status_code == 200:
                content = r.json()['choices'][0]['message']['content']
                m = re.search(r'\[.*\]', content, re.DOTALL)
                if m:
                    data = json.loads(m.group(0))
                    if isinstance(data, list):
                        all_entries.extend(data)
            else:
                print(f"[!] LLM split API error: {r.status_code} {r.text[:200]}")
        except Exception as e:
            print(f"[!] LLM split failed: {e}")
            
    return all_entries