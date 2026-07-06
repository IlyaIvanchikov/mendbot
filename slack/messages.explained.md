# slack/messages.py — Explained for Node.js Developers

This file contains **pure formatting functions** — no I/O, no side effects, no state.
They take data in and return formatted Slack message strings.
Like a `utils/formatters.js` file with template functions.

Every function here is a **pure function** — same input always produces same output.
This makes them easy to test (no mocks needed).

---

```python
# slack/messages.py
from __future__ import annotations
```
No other imports needed — these are all string manipulation functions.

---

## format_diagnostic_report

```python
def format_diagnostic_report(ticket_key: str, diagnosis_text: str, target_repo: str) -> str:
    sections = _extract_sections(diagnosis_text)
```
Takes the raw diagnosis markdown and formats it for Slack.
`_extract_sections` splits the markdown by `## Headers` into a dict (explained below).

```python
    root_cause = _truncate(sections.get("Root Cause", ""), 500)
    proposed_fix = _truncate(sections.get("Proposed Fix", ""), 500)
    risk_text = _truncate(sections.get("Risk", ""), 200)
    risk_emoji = _risk_emoji(risk_text)
```
- `sections.get("Root Cause", "")` — like `sections["Root Cause"] ?? ""` in JS.
  The second argument is the default if the key doesn't exist.
- `_truncate(text, 500)` — collapses to one line and cuts at 500 chars (Slack messages have limits)
- `_risk_emoji` — converts "Low"→🟢, "High"→🔴, other→🟡

```python
    parts = [
        f":mag: *Diagnostic Report for {ticket_key}*",
        f"*Repo:* `{target_repo}`",
        "",
        f"*Root Cause:* {root_cause}",
        "",
        f"*Fix:* {proposed_fix}",
        "",
        f"*Risk:* {risk_emoji} {risk_text}",
        "",
        "Reply *fix* to proceed or *skip* to pass.",
    ]
    return "\n".join(parts)
```
Builds the message as a list of lines, then joins with newlines.
- `:mag:` — Slack emoji syntax (renders as 🔍)
- `*bold*` — Slack markdown for bold (not `**bold**` like GitHub markdown!)
- `` `code` `` — inline code, same as regular markdown
- `""` — empty string = blank line in the message
- `"\n".join(parts)` — like `parts.join('\n')` in JS

Node.js equivalent:
```javascript
function formatDiagnosticReport(ticketKey, diagnosisText, targetRepo) {
  const sections = extractSections(diagnosisText);
  const rootCause = truncate(sections['Root Cause'] ?? '', 500);
  // ...
  return [
    `:mag: *Diagnostic Report for ${ticketKey}*`,
    `*Repo:* \`${targetRepo}\``,
    '',
    `*Root Cause:* ${rootCause}`,
    // ...
  ].join('\n');
}
```

---

## _extract_sections — Markdown Section Parser

```python
def _extract_sections(text: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current_name = None
    current_lines: list[str] = []
```
Parses markdown with `## Header` sections into a dictionary.
Input:
```markdown
## Root Cause
The bug is in foo.ts line 42...

## Proposed Fix
Change X to Y...
```
Output: `{"Root Cause": "The bug is...", "Proposed Fix": "Change X..."}`

- `sections: dict[str, str] = {}` — type-annotated empty dict. Like `const sections: Record<string, string> = {}` in TS.
- `current_name = None` — currently being parsed section name. `None` = null.
- `current_lines: list[str] = []` — accumulator for lines in current section.

```python
    for line in text.split("\n"):
        if line.startswith("## "):
            if current_name:
                sections[current_name] = "\n".join(current_lines).strip()
            current_name = line.lstrip("# ").strip()
            current_lines = []
        elif current_name is not None:
            current_lines.append(line)
```
Iterates through each line:
- `text.split("\n")` — like `text.split('\n')` in JS
- `line.startswith("## ")` — like `line.startsWith('## ')` in JS
- When we hit a `## Header`:
  - Save the previous section (if any)
  - `line.lstrip("# ")` — strips all `#` and spaces from the left. Like a regex replace: `line.replace(/^[# ]+/, '')`
  - Start collecting lines for the new section
- Otherwise, add the line to the current section's content

```python
    if current_name:
        sections[current_name] = "\n".join(current_lines).strip()

    return sections
```
Don't forget the last section (no `## Header` follows it to trigger the save).
`.strip()` — like `.trim()` in JS — removes leading/trailing whitespace.

---

## Utility Functions

```python
def _truncate(text: str, max_chars: int) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) > max_chars:
        return collapsed[:max_chars].rstrip() + "..."
    return collapsed
```
Collapses multi-line text to one line, then truncates.
- `text.split()` — splits on ANY whitespace (spaces, newlines, tabs). Like `text.split(/\s+/)` in JS.
  No argument = split on whitespace. This removes all newlines and multiple spaces.
- `" ".join(...)` — like `parts.join(' ')` in JS. Joins everything with single spaces.
- `collapsed[:max_chars]` — **slice syntax**. Like `collapsed.substring(0, maxChars)` in JS.
  Python uses `[start:end]` for slicing. `:max_chars` means "from 0 to max_chars".
- `.rstrip()` — like `.trimEnd()` in JS — strips trailing whitespace before adding `...`

```python
def _risk_emoji(risk_text: str) -> str:
    lower = risk_text.lower()
    if lower.startswith("low"):
        return ":large_green_circle:"
    if lower.startswith("high"):
        return ":red_circle:"
    return ":large_yellow_circle:"
```
Maps risk level to Slack emoji. Simple if/else chain.
- `.lower()` = `.toLowerCase()` in JS
- `.startswith("low")` = `.startsWith('low')` in JS
- Returns Slack emoji names (rendered as 🟢, 🔴, 🟡 in Slack)

---

## Message Templates

These are all simple template functions — no complex logic.

```python
def format_short_diagnostic(
    ticket_key: str,
    repo_name: str,
    base_branch: str,
    root_cause: str,
    risk_text: str,
) -> str:
```
Multi-line function signature. Python allows you to put each parameter on its own line
for readability. The trailing comma after `risk_text: str,` is optional but conventional.
TypeScript equivalent:
```typescript
function formatShortDiagnostic(
  ticketKey: string,
  repoName: string,
  baseBranch: string,
  rootCause: string,
  riskText: string,
): string {
```

```python
    risk_emoji = _risk_emoji(risk_text)

    parts = [
        f":mag: *{ticket_key}* | `{repo_name}` → `{base_branch}` | {risk_emoji} {risk_text}",
        "",
        "See the attached report for details.",
        "Reply *fix* to proceed or *skip* to pass.",
    ]
    return "\n".join(parts)
```
Compact one-line summary. Example output:
```
🔍 *PROJ-32953* | `billing-service` → `develop` | 🟢 Low

See the attached report for details.
Reply *fix* to proceed or *skip* to pass.
```

```python
def format_pr_created(pr_url: str, branch_name: str, base_branch: str) -> str:
    return (
        f":white_check_mark: Fix applied and PR created\n"
        f"*PR:* {pr_url}\n"
        f"*Branch:* `{branch_name}` → `{base_branch}`"
    )
```
Multi-line f-string using **implicit string concatenation** in parentheses.
Adjacent strings in Python are auto-concatenated:
```python
"hello " "world"  # → "hello world"
```
This is like template literals in JS but spread across lines. The `(...)` groups them.

```python
def format_skipped(user_id: str) -> str:
    return f":x: Skipped by <@{user_id}>"
```
`<@{user_id}>` — Slack syntax for mentioning a user. Renders as a clickable @mention.

```python
def format_error(stage: str, error_message: str) -> str:
    return f":warning: Pipeline failed at *{stage}* stage\nError: {error_message}"
```

```python
def format_not_backend(ticket_key: str) -> str:
    return (
        f":next_track_button: {ticket_key} — Frontend tickets are not supported yet. "
        f"Only backend tickets can be auto-fixed."
    )
```

```python
def format_ask_repo(ticket_key: str, repos_list: str) -> str:
    return (
        f"I couldn't determine which repo {ticket_key} belongs to.\n"
        f"Please reply with the repo name from the list below:\n\n"
        f"{repos_list}"
    )
```
`repos_list` is a pre-formatted string with all available repos.

```python
def format_ask_fix_version(ticket_key: str) -> str:
    return (
        f"No fix version found on {ticket_key}.\n"
        f"Which branch should I target? Reply with `develop` or `stage`."
    )
```

```python
def format_already_processing(ticket_key: str) -> str:
    return f"Already processing {ticket_key}."
```

All these functions follow the same pattern — take data, return a formatted string.
No side effects, no I/O. Easy to test:
```python
assert format_already_processing("PROJ-123") == "Already processing PROJ-123."
```
