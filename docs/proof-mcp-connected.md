# Proof: Built with Geniffy over MCP

This file is a plain log of live Geniffy MCP tool calls made from the Antigravity session on the submission date (`2026-12-19`, around `13:07 UTC` / `18:37 IST`). No API keys, tokens, or request headers are included.

## MCP Servers Configured (`ls ~/.gemini/antigravity/mcp`)

Names-only listing:

```text
chrome_devtools
geniffy
github-mcp-server
scientific-literature_citations_viewer_mcp
scientific-literature_dataset_viewer
StitchMCP
structural-biology_structure_viewer
```

## Live Geniffy MCP Tool Calls

Note: The Antigravity MCP connection targets the default account space (showing the earlier Antigravity connection test note from `2026-12-18`), while Continuum's CLI/SDK isolates all project memories inside `client.space("team_continuum")` (never the personal account space).

### 1. `geniffy` / `briefing`

- **Timestamp:** `2026-12-19T18:37+05:30` (`2026-12-19T13:07Z`)
- **Server / Tool:** `geniffy` -> `briefing`
- **Arguments:**
  ```json
  {
    "cue": "continuum submission"
  }
  ```
- **Returned snippet (verbatim JSON fields, no headers/keys):**
  ```json
  {
    "project": null,
    "briefing": "Where things stand, as of 2026-12-18 05:17 (UTC):\nLast time (2026-12-18 05:16, UTC):\n- Test note: No work started; the note only checks that notes can be saved.\nWhat is known (facts):\n- [2026-12-18] Aniket Chaudhary wrote a test note from Antigravity.",
    "episodes": [
      {
        "id": 7783,
        "title": "Test note",
        "outcome": "No work started; the note only checks that notes can be saved.",
        "source": {
          "id": "e074d29f13814309901e3ce41fdb7314",
          "kind": "note",
          "title": "A note",
          "at": "2026-12-18T05:16:33.266133+00:00"
        }
      }
    ],
    "memories": [
      {
        "id": "memory:26364",
        "title": "Aniket Chaudhary wrote a test note from Antigravity.",
        "url": "https://geniffy.com/app/memories?focus=26364",
        "kind": "plan",
        "status": "current"
      }
    ]
  }
  ```

### 2. `geniffy` / `search`

- **Timestamp:** `2026-12-19T18:37+05:30` (`2026-12-19T13:07Z`)
- **Server / Tool:** `geniffy` -> `search`
- **Arguments:**
  ```json
  {
    "query": "dead end"
  }
  ```
- **Returned snippet (verbatim JSON):**
  ```json
  {
    "results": [
      {
        "id": "memory:26364",
        "title": "Aniket Chaudhary wrote a test note from Antigravity.",
        "url": "https://geniffy.com/app/memories?focus=26364",
        "text": "Aniket Chaudhary wrote a test note from Antigravity.",
        "about": "Aniket Chaudhary",
        "kind": "plan",
        "said_at": "2026-12-18T05:16:33.269746+00:00",
        "learned_at": "2026-12-18T05:16:39.316414+00:00",
        "status": "current",
        "source": {
          "id": "source:e074d29f13814309901e3ce41fdb7314",
          "kind": "note",
          "title": "A note",
          "url": null
        }
      }
    ]
  }
  ```
