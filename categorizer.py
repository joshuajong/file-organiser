import time
from dataclasses import dataclass
from anthropic import Anthropic, RateLimitError
from scanner import FileItem

BATCH_SIZE = 30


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

    @property
    def cost(self) -> float:
        # Claude Sonnet pricing: $3/M input, $15/M output
        return (self.input_tokens * 3 + self.output_tokens * 15) / 1_000_000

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

TOOL_SCHEMA = {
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


def _call_claude(api_key: str, files: list[FileItem], dest_folders: list[str], dest_root: str) -> tuple[list[Suggestion], UsageInfo]:
    client = Anthropic(api_key=api_key)

    folder_tree = _build_folder_tree(dest_root, dest_folders)
    file_list = _build_file_list(files)

    user_message = f"""## Destination folder tree
{folder_tree}

## Files to categorize
{file_list}

Suggest the best destination subfolder for each file. Use the suggest_categorization tool."""

    # Retry with backoff on rate limit
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=4096,
                system=SYSTEM_PROMPT,
                tools=[TOOL_SCHEMA],
                tool_choice={"type": "tool", "name": "suggest_categorization"},
                messages=[{"role": "user", "content": user_message}],
            )
            break
        except RateLimitError:
            if attempt < max_retries - 1:
                wait = 2 ** (attempt + 1)  # 2s, 4s, 8s
                time.sleep(wait)
            else:
                raise

    # Track usage
    usage = UsageInfo(
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )

    # Extract tool use block
    for block in response.content:
        if block.type == "tool_use":
            data = block.input["suggestions"]
            suggestions = []
            for item in data:
                # Sanitize: no absolute paths or parent traversal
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
            return suggestions, usage

    return [], usage


def categorize_files(
    api_key: str,
    files: list[FileItem],
    dest_folders: list[str],
    dest_root: str,
) -> tuple[list[Suggestion], UsageInfo]:
    """Categorize files using Claude API. Handles batching for large file lists."""
    if not files:
        return [], UsageInfo()

    all_suggestions = []
    total_usage = UsageInfo()

    # Process in batches with delay between calls
    for i in range(0, len(files), BATCH_SIZE):
        if i > 0:
            time.sleep(1)  # 1s pause between batches
        batch = files[i : i + BATCH_SIZE]
        suggestions, usage = _call_claude(api_key, batch, dest_folders, dest_root)
        all_suggestions.extend(suggestions)
        total_usage.input_tokens += usage.input_tokens
        total_usage.output_tokens += usage.output_tokens

    return all_suggestions, total_usage
