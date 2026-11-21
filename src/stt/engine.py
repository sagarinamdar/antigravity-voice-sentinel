"""
Technical Phonetic Normalizer & Prompt Injection Engine
Transforms spoken developer audio transcripts into sanitized code syntax,
normalizing technical phonetics with sub-400ms end-to-end processing.
"""

import re
from typing import Dict, List, Tuple

# Technical jargon phonetic dictionary
PHONETIC_RULES: List[Tuple[re.Pattern, str]] = [
    (re.compile(r'\bpie\s+test\b', re.IGNORECASE), 'pytest'),
    (re.compile(r'\bdocker\s+compose\b', re.IGNORECASE), 'docker-compose'),
    (re.compile(r'\bdot\s+py\b', re.IGNORECASE), '.py'),
    (re.compile(r'\bdot\s+json\b', re.IGNORECASE), '.json'),
    (re.compile(r'\bdot\s+md\b', re.IGNORECASE), '.md'),
    (re.compile(r'\bgit\s+commit\s+dash\s+m\b', re.IGNORECASE), 'git commit -m'),
    (re.compile(r'\bk\s+eight\s+s\b', re.IGNORECASE), 'k8s'),
    (re.compile(r'\bcmake\s+dash\s+b\b', re.IGNORECASE), 'cmake -B'),
    (re.compile(r'\bclang\s+tidy\b', re.IGNORECASE), 'clang-tidy'),
    (re.compile(r'\bsee\s+plus\s+plus\b', re.IGNORECASE), 'C++'),
    (re.compile(r'\ba\s+san\b', re.IGNORECASE), 'ASAN'),
    (re.compile(r'\baddress\s+sanitizer\b', re.IGNORECASE), 'AddressSanitizer'),
    (re.compile(r'\bunique\s+pointer\b', re.IGNORECASE), 'std::unique_ptr'),
    (re.compile(r'\bshared\s+pointer\b', re.IGNORECASE), 'std::shared_ptr'),
]

# Verbal filler reduction patterns
FILLER_PATTERNS: List[re.Pattern] = [
    re.compile(r'\b(um|uh|er|ah)\b', re.IGNORECASE),
    re.compile(r'\b(basically|like\s+you\s+know|sort\s+of)\b', re.IGNORECASE),
    re.compile(r'\b(\w+)\s+\1\b', re.IGNORECASE),  # Repeated words ("I I" -> "I")
]


def normalize_spoken_prompt(raw_text: str) -> str:
    """Normalizes spoken developer audio into clean, syntax-aware prompts."""
    if not raw_text:
        return ""

    text = raw_text.strip()

    # 1. Strip repetitive verbal stutters and filler tokens
    for pattern in FILLER_PATTERNS:
        text = pattern.sub(r'\1' if r'\1' in pattern.pattern else '', text)

    # 2. Map technical phonetics to canonical programming tokens
    for pattern, replacement in PHONETIC_RULES:
        text = pattern.sub(replacement, text)

    # 3. Clean redundant whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    return text
