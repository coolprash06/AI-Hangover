# Agent instructions for AI-Hangover

Paste the section below into any project's `CLAUDE.md` (or the equivalent rules file for Cursor/Codex) once the `ai-hangover` MCP server is registered.

---

## Memory (AI-Hangover MCP server)
- **At the start of every session**, call `recall` with a query like "<project name> overview, decisions and user preferences" before doing anything else.
- **Before a decision or change**, call `recall` to check for earlier choices, preferences or known fixes.
- **After something worth keeping**, call `remember` with one clear, self-contained sentence and the `project` name. That covers decisions and why they were made, user preferences, bug fixes (cause + fix), and project facts (stack, deadlines, conventions).
- Name things explicitly ("Ahead uses Postgres", not "it uses that"). Never store secrets.
- If a memory is wrong or outdated, call `forget` with its id (shown in [brackets] in `recall` output), then `remember` the correct version.
- Occasionally (e.g. at the end of a long session), call `improve` to merge duplicates and resolve contradictions.
