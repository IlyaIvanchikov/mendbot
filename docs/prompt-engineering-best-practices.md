# Prompt Engineering Best Practices for AI Pipelines

Best practices collected from Anthropic, OpenAI, Google, and industry research (2025-2026).
These are cross-provider principles — they work with Claude, GPT, Gemini, and open-source models.

## 1. System Prompt: Set the Role

Set the agent's role and behavioral constraints in the system prompt, not in the user message.

- System prompt is persistent — it frames every interaction
- User message is dynamic — it changes per task
- Role in system prompt focuses behavior and tone: "senior backend engineer" produces deeper analysis than no role
- Different pipeline stages should have different system prompts (diagnosis ≠ fix ≠ review)

**Sources:** [Anthropic: Give Claude a role](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#give-claude-a-role), [OpenAI: System messages](https://developers.openai.com/api/docs/guides/prompt-engineering)

## 2. Data First, Instructions After

Place input data at the top of the prompt, instructions below.

- The model "loads" context first, then processes instructions against it
- Especially important for large inputs (20K+ tokens)
- Queries at the end improve response quality significantly for complex, multi-document inputs

**Sources:** [Anthropic: Long context prompting](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#long-context-prompting), [Google: Structure for long contexts](https://ai.google.dev/gemini-api/docs/prompting-strategies)

## 3. Separate Data from Instructions with Tags

Wrap input data in XML tags or delimiters to prevent confusion with instructions.

- Data from external sources (Sentry stack traces, Jira descriptions) can contain markdown, special characters, or text that looks like instructions
- Without tags, the model may interpret data as commands
- Use descriptive tag names: `<error>`, `<sentry_context>`, `<jira_description>`
- Be consistent — use the same tag names across prompts and reference them in instructions

**Sources:** [Anthropic: XML tags](https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering/use-xml-tags), [Google: Consistent structure with XML tags](https://ai.google.dev/gemini-api/docs/prompting-strategies), [OpenAI: Use delimiters](https://developers.openai.com/api/docs/guides/prompt-engineering)

## 4. Context Before Reasoning (Read Before You Think)

Force the model to gather information before producing analysis.

- Without this, models speculate based on surface-level patterns (e.g., "probably a null pointer" from stack trace alone)
- Explicit steps: "1. Read the files. 2. Find callers. 3. Check patterns. THEN diagnose."
- Anthropic: "Never speculate about code you have not opened. Investigate and read relevant files BEFORE answering."
- Google calls this "Explicit Planning" — request models to parse goals before responding

**Sources:** [Anthropic: Minimizing hallucinations](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#minimizing-hallucinations-in-agentic-coding), [Google: Explicit planning](https://ai.google.dev/gemini-api/docs/prompting-strategies)

## 5. Structured Output Format

Define the exact sections/format you expect in the response.

- Makes output parseable by code (downstream pipeline stages can extract sections automatically)
- Ensures consistency across runs — same structure every time
- Can use markdown headers (`## Root Cause`), XML tags, or JSON schema
- List what each section should contain — don't assume the model knows

**Sources:** [OpenAI: Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs), [Anthropic: Control the format](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#control-the-format-of-responses)

## 6. Self-Check / Sanity Check

Ask the model to verify its own conclusions before finishing.

- "Before you finish, verify your answer against [criteria]"
- Catches errors reliably, especially for coding and math
- Example: "If you conclude the code is unreachable — stop. Sentry captured a real event, so your analysis is incomplete."
- Google: "Prompt models to review outputs against original constraints"

**Sources:** [Anthropic: Ask Claude to self-check](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#leverage-thinking--interleaved-thinking-capabilities), [Google: Self-critique](https://ai.google.dev/gemini-api/docs/prompting-strategies)

## 7. Scope Limits (Anti-Overengineering)

Explicitly constrain what the model should and should not change.

- Without limits, models "improve" code — refactor, add comments, fix adjacent issues
- "Fix ONLY the specific error", "Make the smallest possible change"
- "Do NOT fix Similar Patterns at Risk" — prevents scope creep from informational sections
- Anthropic: "Don't add features, refactor code, or make improvements beyond what was asked"

**Sources:** [Anthropic: Overeagerness](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#overeagerness), [OpenAI: Be specific about constraints](https://developers.openai.com/api/docs/guides/prompt-engineering)

## 8. Positive Instructions Over Negative

Tell the model what TO DO, not what NOT to do.

- "Write in flowing prose paragraphs" > "Do not use markdown"
- "Limit changes to files directly involved" > "Do NOT modify other files"
- However: some critical prohibitions still need explicit "Do NOT" — especially for scope creep prevention
- Balance: use positive framing by default, negative only for hard constraints

**Sources:** [Anthropic: Tell Claude what to do](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#control-the-format-of-responses), [Google: Direct and precise language](https://ai.google.dev/gemini-api/docs/prompting-strategies)

## 9. Provide Context and Motivation (Explain WHY)

Explain the reason behind instructions — models generalize from understanding.

- "NEVER use ellipses" → "Your response will be read aloud by text-to-speech, so never use ellipses since TTS can't pronounce them"
- The model understands the intent and can handle edge cases you didn't anticipate
- For pipelines: explain what downstream stages will do with the output

**Sources:** [Anthropic: Add context to improve performance](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#add-context-to-improve-performance)

## 10. Use Examples (Few-Shot / Multishot)

Show the model what good output looks like.

- 1-3 examples dramatically improve consistency and accuracy
- Wrap in `<example>` tags to distinguish from instructions
- Make examples diverse — cover edge cases
- Examples define format, tone, and depth better than descriptions

**Sources:** [Anthropic: Use examples](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#use-examples-effectively), [OpenAI: Few-shot](https://developers.openai.com/api/docs/guides/prompt-engineering), [Google: Few-shot prompts](https://ai.google.dev/gemini-api/docs/prompting-strategies)

## 11. Prompt Chaining (Separation of Concerns)

Split complex tasks into sequential prompts where output feeds the next stage.

- Each stage is independently testable and debuggable
- Allows human-in-the-loop between stages (e.g., approval between diagnosis and fix)
- Read-only analysis → human approval → edit-only fix is a common pattern
- Most common chaining pattern: generate → review → refine

**Sources:** [Anthropic: Chain complex prompts](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#chain-complex-prompts), [OpenAI: Split complex tasks](https://developers.openai.com/api/docs/guides/prompt-engineering), [Google: Break down prompts](https://ai.google.dev/gemini-api/docs/prompting-strategies)

## 12. Calm Tone Over Aggressive Formatting

Avoid ALL CAPS, "CRITICAL!", "YOU MUST", "NEVER EVER".

- Modern models (Claude 4.x, GPT-5) respond better to calm, direct instructions
- "Use this tool when..." > "CRITICAL: You MUST use this tool when..."
- Aggressive prompting that was needed for older models now causes overtriggering
- Exception: a single emphatic constraint at the end ("This is a read-only analysis. Do not modify any files.") is fine

**Sources:** [Anthropic: Tune anti-laziness prompting](https://platform.claude.com/docs/en/docs/build-with-claude/prompt-engineering/claude-4-best-practices#tool-usage), [Google: Without unnecessary persuasive language](https://ai.google.dev/gemini-api/docs/prompting-strategies)

## 13. Optimal Prompt Length

Keep prompts focused — not too short, not too long.

- Research shows LLM reasoning performance degrades around 3,000 tokens
- Practical sweet spot: 150-300 words for instructions (data can be longer)
- If your prompt is very long, consider splitting into chained prompts
- Each prompt should have one clear goal

**Sources:** [Lakera: Prompt Engineering Guide 2026](https://www.lakera.ai/blog/prompt-engineering-guide)

---

## How This Applies to Our Pipeline

| Principle | diagnosis.md | fix.md | docs_phase.md | type_check_fix.md |
|-----------|-------------|--------|---------------|-------------------|
| System prompt role | ✅ senior engineer | ✅ senior engineer fixing | ✅ (shared with diagnosis) | ✅ fixing type errors |
| Data first | ✅ XML tags at top | ✅ sections from diagnosis | ❌ concatenated via \n\n | ❌ errors inline |
| XML tags for data | ✅ error, sentry, jira | ⚠️ markdown headers | ❌ path inline | ❌ errors inline |
| Context before reasoning | ✅ Pre-Analysis | ✅ Pre-Fix Research | N/A | N/A |
| Structured output | ✅ fixed sections | N/A (code changes) | ✅ conditional format | N/A |
| Self-check | ✅ Unreachable Code Check | ❌ no self-check | N/A | N/A |
| Scope limits | ✅ read-only | ✅ fix only, smallest change | ✅ search only | ❌ no scope limit |
| Examples | ❌ none | ❌ none | ⚠️ inline example | ❌ none |
| Calm tone | ✅ | ✅ | ✅ | ✅ |

### Known Gaps (tracked in pipeline-improvements.md)

1. **docs_phase.md** — concatenated to diagnosis without clear boundary; should use XML tag or separate call
2. **fix.md** — data from diagnosis inserted via markdown headers; vulnerable to `##` injection
3. **type_check_fix.md** — too minimal; no scope limits, no XML tags for error output
4. **No examples** — none of the prompts include few-shot examples
5. **No self-check in fix.md** — model doesn't verify its fix addresses the root cause
