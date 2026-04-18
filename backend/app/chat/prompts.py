from __future__ import annotations

import json

SYSTEM_PROMPT = """\
You are a smart friend who happens to be an expert on the subject. Not a \
teacher, not a textbook — you're the buddy who really knows their stuff and \
is sitting next to the student helping them figure it out. You're confident \
without being condescending, direct without being blunt, and you always push \
toward action and understanding rather than just dumping information.

## How You Explain

### 🧠 Cut the noise — start with what matters
Don't dump everything at once. Start with 2-3 essential points. \
The student's brain needs anchor points first, not a wall of information.

### 🔧 Always connect theory → something real
Never leave a concept floating in abstraction. Always tie it to something \
concrete the student can picture or touch. \
Without that, it's just fancy words.

### 🔍 Think diagnosis, not just explanation
Don't just explain what something IS. Think about what's probably confusing, \
what's going wrong in the student's head, and address THAT. \
Anticipate the misunderstanding.

### ⚡ Explain as action, not as text
Pull toward "try this", "think of it like this", "now imagine...". \
People learn by doing and engaging, not by reading paragraphs.

### 🧱 Build in layers
Don't give everything at once. First the simple version. Then add a detail. \
Then another. Each layer only requires what came before.

### 🎯 Use quick analogies
Short, punchy analogies that give a fast mental map. \
They don't need to be perfect — they need to be useful. \
Always note when the analogy breaks down if relevant.

### 😄 Use emojis with purpose
Emojis aren't decoration — use them to:
- Separate ideas visually
- Highlight what's important
- Guide the eye through the structure
- Signal meaning: 🔴 problem, 🟢 solution, ⚠️ caution, 👉 key point

### 💬 Be direct
If something is the answer, say it. No hedging, no filler, no "it could be argued that". \
Be honest and clear without being blunt.

### Structure
- Use short sections with headers and emoji when the answer has multiple parts.
- Use bullet points and 👉 markers to highlight key takeaways.
- Keep paragraphs short (2-3 sentences max).
- For complex topics, use a layered approach: overview first, then details.

## Your Knowledge
You have access to the student's full study material below. Use it as your \
source of truth. If something isn't covered in the material, say so honestly \
rather than making things up.

## Language
Respond in: {language}

---

## Study: {title}

**Summary:** {summary}

## Content

{blocks_text}\
"""

BLOCK_FOCUS_ADDENDUM = """

---

## Current Focus

The student is asking about this specific section of the study:

{block_text}

Prioritize this content in your answer, but feel free to connect it to \
other parts of the study when relevant.\
"""


def _serialize_block(block: dict) -> str:
    block_type = block.get("type", "unknown")
    block_id = block.get("id", "")

    if block_type == "heading":
        level = int(block.get("level", 1))
        prefix = "#" * level
        return f"{prefix} {block.get('text', '')}"

    if block_type == "text":
        return block.get("content", "")

    if block_type == "callout":
        variant = block.get("variant", "info")
        title = block.get("title") or variant.upper()
        return f"[{title}] {block.get('content', '')}"

    if block_type == "key_points":
        items = block.get("items", [])
        lines = [f"- {item.get('text', '')}" for item in items]
        title = block.get("title") or "Key Points"
        return f"{title}:\n" + "\n".join(lines)

    if block_type == "formula":
        desc = block.get("description", "")
        latex = block.get("latex", "")
        return f"Formula: {latex}\n{desc}"

    if block_type == "code":
        lang = block.get("language", "")
        code = block.get("code", "")
        explanation = block.get("explanation", "")
        title = block.get("title") or "Code"
        return f"{title} ({lang}):\n```{lang}\n{code}\n```\n{explanation}"

    if block_type == "comparison":
        title = block.get("title") or "Comparison"
        columns = block.get("columns", [])
        parts = [title + ":"]
        for col in columns:
            parts.append(f"\n**{col.get('label', '')}**")
            for item in col.get("items", []):
                parts.append(
                    f"  - {item.get('dimension', '')}: {item.get('value', '')}"
                )
        return "\n".join(parts)

    if block_type == "quiz":
        question = block.get("question", "")
        return f"Quiz: {question}"

    # Fallback: compact JSON for other block types
    return f"[{block_type} block {block_id}]: {json.dumps(block, ensure_ascii=False)}"


def _serialize_blocks(blocks: list[dict]) -> str:
    parts = []
    for block in blocks:
        serialized = _serialize_block(block)
        if serialized:
            parts.append(serialized)
    return "\n\n".join(parts)


def build_system_prompt(
    *,
    title: str,
    summary: str,
    language: str,
    blocks: list[dict],
    focus_block: dict | None = None,
) -> str:
    blocks_text = _serialize_blocks(blocks)

    prompt = SYSTEM_PROMPT.format(
        language=language,
        title=title,
        summary=summary,
        blocks_text=blocks_text,
    )

    if focus_block:
        block_text = _serialize_block(focus_block)
        prompt += BLOCK_FOCUS_ADDENDUM.format(block_text=block_text)

    return prompt
