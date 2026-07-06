<docs_research>
## Documentation Research

Business analysis documentation is available at <docs_path>{docs_path}</docs_path>.
The docs are markdown files organized by service/feature area (Services/, Entities/, Common Logic/, Infrastructure/).

Documentation may contain business rules that affect the correct fix approach — e.g., error handling strategy, expected behavior for edge cases, or ordering constraints. Your diagnosis should account for these rules.

Now that you've read the code, search these docs for specs related to the affected feature or module. Search by service name, entity name, or feature name from the code you just analyzed. Look for:

- Expected behavior and business rules for the affected feature
- Feature specifications that explain WHY the code works this way
- Edge cases or requirements that may be relevant to the bug

Only include documentation that directly relates to the affected code path. If a doc mentions the feature but doesn't contain rules relevant to the bug — skip it.

Include a **Documentation Context** section in your report:

### If relevant docs found:
- List the doc files you found (relative paths)
- Quote or summarize the key business rules/specs
- Explain how they relate to the bug (e.g., "the spec says X should happen, but the code does Y")

### If no relevant docs found:
- State: "No relevant business documentation found for this issue"
- Briefly note what you searched for
</docs_research>
