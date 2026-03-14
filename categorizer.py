import json
import re
import time
from dataclasses import dataclass
from scanner import FileItem

BATCH_SIZE = 30

# Provider configs: (model_id, input_price_per_M, output_price_per_M)
MODELS = {
    "Claude Sonnet 4": {
        "provider": "anthropic",
        "model": "claude-sonnet-4-20250514",
        "input_price": 3,
        "output_price": 15,
    },
    "Claude Haiku 3.5": {
        "provider": "anthropic",
        "model": "claude-haiku-4-5-20251001",
        "input_price": 0.80,
        "output_price": 4,
    },
    "GPT-4o": {
        "provider": "openai",
        "model": "gpt-4o",
        "input_price": 2.50,
        "output_price": 10,
    },
    "GPT-4o Mini": {
        "provider": "openai",
        "model": "gpt-4o-mini",
        "input_price": 0.15,
        "output_price": 0.60,
    },
}


@dataclass
class Suggestion:
    file_name: str
    suggested_path: str
    confidence: str  # "high" | "medium" | "low"
    reasoning: str


@dataclass
class UsageInfo:
    input_tokens: int = 0
    output_tokens: int = 0
    input_price: float = 0  # per million
    output_price: float = 0  # per million

    @property
    def cost(self) -> float:
        return (self.input_tokens * self.input_price + self.output_tokens * self.output_price) / 1_000_000

    @property
    def cost_display(self) -> str:
        return f"${self.cost:.4f}"


SYSTEM_PROMPT = """You are a file organization assistant. You will be given:
1. A list of files/folders from a user's source directory (with metadata and content previews)
2. A tree of existing folders in their destination directory

For each item, suggest the best destination subfolder.

Rules:
- Suggest existing folders from the destination tree when possible.
- You may suggest creating a new subfolder if no existing folder fits well. Use the format "ExistingParent/NewSubfolder".
- Confidence levels: "high" if the categorization is obvious from the name/type/content, "medium" if reasonable but could go elsewhere, "low" if uncertain.
- Keep reasoning to 1-2 sentences.
- You must return suggestions for ALL files listed."""

# Anthropic tool schema
ANTHROPIC_TOOL_SCHEMA = {
    "name": "suggest_categorization",
    "description": "Suggest destination folders for a batch of files",
    "input_schema": {
        "type": "object",
        "properties": {
            "suggestions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "file_name": {"type": "string", "description": "Exact file name from the input"},
                        "suggested_path": {"type": "string", "description": "Relative path within destination folder"},
                        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                        "reasoning": {"type": "string", "description": "1-2 sentence explanation"},
                    },
                    "required": ["file_name", "suggested_path", "confidence", "reasoning"],
                },
            }
        },
        "required": ["suggestions"],
    },
}

# OpenAI function schema
OPENAI_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "suggest_categorization",
        "description": "Suggest destination folders for a batch of files",
        "parameters": {
            "type": "object",
            "properties": {
                "suggestions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "file_name": {"type": "string", "description": "Exact file name from the input"},
                            "suggested_path": {"type": "string", "description": "Relative path within destination folder"},
                            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
                            "reasoning": {"type": "string", "description": "1-2 sentence explanation"},
                        },
                        "required": ["file_name", "suggested_path", "confidence", "reasoning"],
                    },
                }
            },
            "required": ["suggestions"],
        },
    },
}


def _build_folder_tree(dest_root: str, folders: list[str]) -> str:
    lines = [f"{dest_root}/"]
    for folder in folders:
        depth = folder.count("/")
        name = folder.split("/")[-1]
        indent = "  " * (depth + 1)
        lines.append(f"{indent}├── {name}/")
    return "\n".join(lines)


def _build_file_list(files: list[FileItem]) -> str:
    lines = []
    for i, f in enumerate(files, 1):
        type_label = f.item_type
        line = f"{i}. {f.name} ({type_label}, {f.size_human})"
        if f.content_preview:
            preview = f.content_preview[:300].replace("\n", " ")
            line += f'\n   Preview: "{preview}"'
        lines.append(line)
    return "\n".join(lines)


def _build_user_message(files: list[FileItem], dest_folders: list[str], dest_root: str) -> str:
    folder_tree = _build_folder_tree(dest_root, dest_folders)
    file_list = _build_file_list(files)
    return f"""## Destination folder tree
{folder_tree}

## Files to categorize
{file_list}

Suggest the best destination subfolder for each file. Use the suggest_categorization tool."""


def _parse_suggestions(data: list[dict]) -> list[Suggestion]:
    suggestions = []
    for item in data:
        path = item["suggested_path"].lstrip("/")
        if ".." in path:
            path = path.replace("..", "")
        confidence = item.get("confidence", "low")
        if confidence not in ("high", "medium", "low"):
            confidence = "low"
        suggestions.append(Suggestion(
            file_name=item["file_name"],
            suggested_path=path,
            confidence=confidence,
            reasoning=item.get("reasoning", ""),
        ))
    return suggestions


def _call_anthropic(api_key: str, files: list[FileItem], dest_folders: list[str], dest_root: str, model: str) -> tuple[list[Suggestion], UsageInfo]:
    from anthropic import Anthropic, RateLimitError

    client = Anthropic(api_key=api_key)
    user_message = _build_user_message(files, dest_folders, dest_root)

    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.messages.create(
                model=model,
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=[ANTHROPIC_TOOL_SCHEMA],
                tool_choice={"type": "tool", "name": "suggest_categorization"},
                messages=[{"role": "user", "content": user_message}],
            )
            break
        except RateLimitError:
            if attempt < max_retries - 1:
                time.sleep(2 ** (attempt + 1))
            else:
                raise

    usage = UsageInfo(
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )

    for block in response.content:
        if block.type == "tool_use":
            return _parse_suggestions(block.input["suggestions"]), usage

    return [], usage


def _call_openai(api_key: str, files: list[FileItem], dest_folders: list[str], dest_root: str, model: str) -> tuple[list[Suggestion], UsageInfo]:
    from openai import OpenAI, RateLimitError

    client = OpenAI(api_key=api_key)
    user_message = _build_user_message(files, dest_folders, dest_root)

    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=model,
                max_tokens=4096,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
                tools=[OPENAI_TOOL_SCHEMA],
                tool_choice={"type": "function", "function": {"name": "suggest_categorization"}},
            )
            break
        except RateLimitError:
            if attempt < max_retries - 1:
                time.sleep(2 ** (attempt + 1))
            else:
                raise

    usage = UsageInfo(
        input_tokens=response.usage.prompt_tokens,
        output_tokens=response.usage.completion_tokens,
    )

    # Extract function call
    message = response.choices[0].message
    if message.tool_calls:
        args = json.loads(message.tool_calls[0].function.arguments)
        return _parse_suggestions(args["suggestions"]), usage

    return [], usage


def categorize_files(
    api_key: str,
    files: list[FileItem],
    dest_folders: list[str],
    dest_root: str,
    model_name: str = "Claude Sonnet 4",
) -> tuple[list[Suggestion], UsageInfo]:
    """Categorize files using AI. Handles batching for large file lists."""
    if not files:
        return [], UsageInfo()

    model_config = MODELS[model_name]
    provider = model_config["provider"]
    model = model_config["model"]

    if provider == "anthropic":
        call_fn = _call_anthropic
    else:
        call_fn = _call_openai

    all_suggestions = []
    total_usage = UsageInfo(
        input_price=model_config["input_price"],
        output_price=model_config["output_price"],
    )

    for i in range(0, len(files), BATCH_SIZE):
        if i > 0:
            time.sleep(1)
        batch = files[i : i + BATCH_SIZE]
        suggestions, usage = call_fn(api_key, batch, dest_folders, dest_root, model)
        all_suggestions.extend(suggestions)
        total_usage.input_tokens += usage.input_tokens
        total_usage.output_tokens += usage.output_tokens

    return all_suggestions, total_usage
