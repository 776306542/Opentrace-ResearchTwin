# OpenTrace Server

Local FastAPI backend for capture storage, LLM/rule summarization, research session summaries, and Obsidian Vault writes.

## Start

```powershell
cd opentrace-server
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 9876 --reload
```

## Obsidian Vault path

```powershell
$env:OPENTRACE_VAULT_PATH="C:\Users\77630\Documents\ObsidianVault"
python -m uvicorn app.main:app --host 127.0.0.1 --port 9876 --reload
```

If unset, writes go to `vault-template/` at the project root.

## LLM configuration

### Ollama

```powershell
$env:LLM_PROVIDER="ollama"
$env:LLM_BASE_URL="http://127.0.0.1:11434"
$env:LLM_MODEL="qwen2.5:7b"
```

### OpenAI-compatible

```powershell
$env:LLM_PROVIDER="openai-compatible"
$env:LLM_BASE_URL="https://api.deepseek.com"
$env:LLM_MODEL="deepseek-chat"
$env:LLM_API_KEY="your-api-key"
```

### Optional parameters

```env
LLM_PROVIDER=none
LLM_BASE_URL=
LLM_MODEL=
LLM_API_KEY=
LLM_TIMEOUT=90
```

With `LLM_PROVIDER=none`, rule-based summaries are used and no API key is required.

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | /api/health | Health check |
| POST | /api/session/start | Start a research session |
| POST | /api/session/end/{session_id} | End session and generate summary |
| GET | /api/session/{session_id} | Session details |
| POST | /api/capture/page | Capture a single page |

### GET /api/health example response

```json
{
  "status": "ok",
  "version": "0.2.0",
  "vault_path": "C:\\Users\\...\\vault-template",
  "llm_provider": "none",
  "server_port_hint": 9876
}
```

## Environment variables

| Variable | Description |
|----------|-------------|
| `OPENTRACE_VAULT_PATH` | Obsidian Vault path |
| `OPENTRACE_DATABASE_URL` | SQLite connection string |
| `LLM_PROVIDER` | LLM provider |
| `LLM_BASE_URL` | API base URL |
| `LLM_MODEL` | Model name |
| `LLM_API_KEY` | API key |
| `LLM_TIMEOUT` | Timeout in seconds |

## Vault layout

Created automatically on startup:

```
Vault/
├── 00_Inbox/WebClips/       # single-page clip cards
├── 10_ResearchSessions/      # session summaries
├── 20_KnowledgeCards/        # knowledge cards (reserved)
└── 30_TraceGraphs/           # research path graphs (reserved)
```
