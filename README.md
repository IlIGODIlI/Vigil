# Vigil

Vigil reviews GitHub pull requests. It reads the repository's structure, asks an AI model for findings, checks each finding against the actual code, and leaves the decision to a person.

> AI proposes. Evidence verifies. Humans approve.

## How a review works

```mermaid
flowchart LR
    GH[GitHub App webhook] --> SYNC[Sync pull request and commits]
    SYNC --> CTX[Repository context: files, symbols, imports]
    CTX --> AI[AI review]
    AI --> CHECK[Check every finding against the diff]
    CHECK -->|matches the code| QUEUE[Review queue]
    CHECK -->|does not| DROP[Dropped]
    QUEUE --> HUMAN[A reviewer approves or rejects]
    HUMAN --> PUB[Published on the pull request]
```

- **Repository context** comes from Python's AST and tree-sitter (JavaScript, TypeScript, Java), not from the model.
- **Grounding:** a finding must point at a real file and line, or it is discarded.
- **Repository text is untrusted.** A detector looks for prompt injection in the code under review.
- **Security assumptions** (for example "only the owner can call this") are recorded, and changes to them are flagged.
- **Decisions are kept.** Each verification stores who decided, what, and when.

## Layout

| Folder | Contents |
|---|---|
| `vigil-backend/` | FastAPI, SQLAlchemy, Alembic, the AI review engine and the GitHub App |
| `vigil-frontend/` | React, TypeScript, Vite |
| `docs/` | [Security assumption analysis](docs/security-assumption-analysis.md), [evaluation notes](docs/ai-review-evaluation.md) |

## Run it locally

```bash
cd vigil-backend
pip install -r requirements.txt
cp .env.example .env          # then set ALLOW_UNVERIFIED_REVIEWER=True for local use
uvicorn app.main:app --reload # http://127.0.0.1:8000/docs

cd ../vigil-frontend
npm ci
cp .env.example .env
npm run dev                   # http://localhost:5173
```

It starts with a local SQLite file and no AI key. Reviews need `GROQ_API_KEY`, and syncing needs a GitHub App. All settings are in [`.env.example`](vigil-backend/.env.example).

## Signing in

Every route needs an identity, except the health check and the webhook (which checks GitHub's signature).

| Setup | Who is accepted |
|---|---|
| `ENTRA_TENANT_ID` and `ENTRA_CLIENT_ID` | Users with a valid Microsoft Entra ID token |
| `REVIEWER_IDENTITY_HMAC_SECRET` | Names signed by your own gateway |
| `ALLOW_UNVERIFIED_REVIEWER=True` | Anyone, under any name. For local development only |

With none of these set, every request is refused. Set `CORS_ORIGINS` to your web address on a server.

## Tests

```bash
cd vigil-backend && pytest
cd vigil-frontend && npm run lint && npm run build
```

The backend tests use a temporary database and a mock AI provider.

## Known limits

- The published evaluation ran against a mock provider, so it tests the pipeline and says nothing about review quality yet.
- Every signed-in reviewer can see and act on every synced repository. There are no per-repository permissions.
- The frontend has no tests of its own.
- Webhook delivery IDs are remembered in memory, so duplicates are only caught until a restart.
