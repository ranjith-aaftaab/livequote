# Architecture

```mermaid
flowchart LR
  UI[Next.js 14 frontend<br/>no business logic] -->|REST + SSE| API[FastAPI app/api]
  API --> SVC[Application services<br/>app/domain]
  SVC --> SCR[Screening rules<br/>app/screening]
  SVC --> PRC[Pricing engine<br/>app/pricing - no LLM imports]
  SVC --> CAP[Capacity planner<br/>app/capacity]
  SVC --> ECO[Impact model<br/>app/economics]
  SVC --> EXT{Extractor<br/>app/domain/llm_select.py}
  EXT -->|no API key| RULES[Rule extractor]
  EXT -->|API key| LLM[LLM wrapper app/llm<br/>redaction, schema, retry, 12 s, fixtures]
  SVC --> STT[faster-whisper app/stt]
  SVC --> DB[(SQLite<br/>append-only triggers)]
  SVC --> PDF[reportlab PDFs app/pdf]
```

Rule of the system: language goes through the extractor, money goes only through `app/pricing`. Every extractor returns the same Pydantic schemas, which contain no money fields (T15).
