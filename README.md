# edu-agent

**Multi-agent assistant for educational operators**, built on LangGraph and the Telegram Bot framework **aiogram**.

edu-agent helps educators manage their day-to-day operational work through two complementary stateful agents that share an agenda, user registry, and per-user notes:

## Agents

- **Segreteria Operativa (`segretario`)** — proactive office assistant: registers and plans sessions, manages the agenda, keeps the user registry, and answers questions about past sessions vs. upcoming appointments.
- **Diario di bordo (`diario`)** — keeps per-user journals and board notes, with bulk DOCX export.

Both agents are built from a shared `create_agent` factory (LangGraph `StateGraph` + prebuilt `ToolNode`), so they inherit the same tool-calling loop, write-tool confirmation gate, and rate-limiting.

## Key Features

- **Voice transcription** — incoming voice messages are transcribed with **Groq Whisper**, injecting known names as context to improve proper-noun accuracy.
- **Human-in-the-loop** — every write tool (register session, plan appointment, update user...) waits for explicit operator approval via Telegram before executing.
- **Context-aware prompts** — the office agent is injected with the current date, weekdays and explicit `YYYY-MM-DD` dates (Europe/Rome) to resolve relative references like "ieri" or "lunedì scorso" without hallucinating calendar math.
- **Read + write tool separation** across both agents, with peak rate limiting per agent.
- **DOCX export** of board diaries with filters.
- **Webapp** (Telegram login via HMAC-validated init data) backed by MongoDB, with an auth middleware.
- **Scheduler** for recurring jobs, plus a test suite covering agent flows, voice commands, concurrency, security and human-in-the-loop.

## Tech Stack

- Python, **LangGraph** + LangChain (OpenRouter / Qwen), **aiogram**, **Groq Whisper**
- **MongoDB** (motor + LangGraph checkpointing), python-docx, APScheduler
- pytest / pytest-asyncio for the test suite

## Directory Layout

```
agents/     agent factory, prompts, state, rate limiter
bot/        aiogram bot, handlers (commands, callbacks, router), middleware, scheduler
tools/      read/write tools exposed to the agents
services/   AI service, calendar, DOCX export
database/   MongoDB connection & checkpointer
webapp/     Telegram webapp frontend
tests/      agent flows, voice, concurrency, security, human-in-the-loop
```
