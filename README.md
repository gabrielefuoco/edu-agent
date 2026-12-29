# edu-agent

![edu-agent](logo.png)

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&amp;logo=python&amp;logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&amp;logo=langgraph&amp;logoColor=white" alt="LangGraph" />
  <img src="https://img.shields.io/badge/MongoDB-47A248?style=for-the-badge&amp;logo=mongodb&amp;logoColor=white" alt="MongoDB" />
  <img src="https://img.shields.io/badge/Whisper-412991?style=for-the-badge" alt="Whisper" /><br/>
  <img src="https://img.shields.io/badge/LangChain-1C3C3C?style=flat-square&amp;logo=langchain&amp;logoColor=white" alt="LangChain" />
  <img src="https://img.shields.io/badge/Telegram%20Bot%20API-26A5E4?style=flat-square&amp;logo=telegram&amp;logoColor=white" alt="Telegram Bot API" />
  <img src="https://img.shields.io/badge/aiogram-2AABEE?style=flat-square" alt="aiogram" />
  <img src="https://img.shields.io/badge/Pytest-0A9EDC?style=flat-square&amp;logo=pytest&amp;logoColor=white" alt="Pytest" />
</p>

**Multi-agent assistant for educational operators**, built on LangGraph and the Telegram Bot framework **aiogram**.

edu-agent helps an educator run the operational side of the job through two complementary stateful agents that share an agenda, a user registry and per-user notes: one keeps the office, the other keeps the journal. Everything a model proposes that would change data waits for the operator's approval before it happens.

## Table of contents

- [The two agents](#the-two-agents)
- [How it works](#how-it-works)
- [Decisions](#decisions)
- [Repository map](#repository-map)
- [Running it](#running-it)
- [Limitations](#limitations)

## The two agents

- **Segreteria Operativa** (`segretario`) — proactive office assistant: registers and plans sessions, manages the agenda, keeps the user registry, and answers questions about past sessions versus upcoming appointments.
- **Diario di bordo** (`diario`) — keeps per-user journals and board notes, with bulk DOCX export.

Both come out of the same `create_agent` factory (LangGraph `StateGraph` plus a prebuilt `ToolNode`), so they share the tool-calling loop, the write-tool confirmation gate and the rate limiting. What differs is the prompt, the tools and the topic they answer on.

## How it works

**One graph per agent, built by a factory.** `create_agent` takes a model name, a system prompt and a tool set, and assembles the same `StateGraph`: an `agent` node that calls the model, a `ToolNode` that executes tools, and the conditional edge that loops back. Adding a third agent is a prompt and a tool list, not a new architecture.

**A confirmation gate on every write.** Tools are split into read and write. A write tool does not execute when the model calls it: the call becomes an inline keyboard in Telegram, and the operation runs only after the operator taps. This is the difference between an assistant and an autonomous agent, and for a tool that books appointments it is the whole point.

**Dates injected, not inferred.** The office agent's prompt carries the current date, the weekday and explicit `YYYY-MM-DD` values in `Europe/Rome`. Relative expressions — "ieri", "lunedì scorso" — are resolved against that, instead of asking the model to do calendar arithmetic, which it does badly.

**Voice messages transcribed with context.** Incoming voice notes go to **Groq Whisper**; the known names of the user registry are passed as context so proper nouns come out spelled correctly. Without that hint, a student's surname is whatever the acoustic model prefers.

**State in MongoDB.** LangGraph checkpoints the conversation state in Mongo, so a conversation survives a restart and the two agents can share the same registry without a global in-memory state.

**Authorization by allowlist.** `AUTHORIZED_USER_IDS` gates the bot; the webapp validates Telegram init data with HMAC. There are no accounts to manage, because the deployment serves a handful of known people.

## Decisions

**Two agents over one generalist.** A single agent with every tool available confuses "what did we do last Tuesday" with "register today's session": the prompts want different voices and the tools want different guardrails. Splitting costs a topic ID per agent and buys clear behaviour.

**A shared factory instead of two implementations.** The interesting logic — the loop, the gate, the rate limiter — exists once. Two copies would drift in exactly the part that must not.

**Human-in-the-loop as a hard gate, not a policy.** The confirmation happens in the transport (the Telegram keyboard), not in the prompt, so a model that decides to be proactive cannot bypass it.

**OpenRouter for the model, Groq for the transcript.** The chat model is behind OpenRouter (`OPENROUTER_MODEL`, default `qwen/qwen3.7-flash`) so it can be swapped without touching the code; transcription is behind Groq because Whisper there is fast and cheap and this is the one step where latency is felt on every message.

**Rate limiting per agent.** The peak limiter is per agent rather than global: the journal agent must not be slowed down because the office agent is having a busy morning.

## Repository map

```
agents/     create_agent factory, prompts, state, rate limiter
bot/        aiogram bot: commands, callbacks, router, middlewares, scheduler
tools/      read and write tools exposed to the agents
services/   AI service, calendar, DOCX export
database/   MongoDB connection and LangGraph checkpointer
webapp/     Telegram webapp frontend
utils/      shared helpers
tests/      nine suites: agent flows, bot and voice, concurrency and security,
            human-in-the-loop, router, services, tools and the tool matrix
```

Around 3,200 lines of Python. Two scripts at the root, `test_aiogram.py` and `test_groq.py`, are ad-hoc probes written while wiring the transport and the Whisper call; they are not part of the suite.

## Running it

Requirements: Python 3.12 (see `.python-version`), a Telegram bot token, an OpenRouter key, a Groq key and a MongoDB instance.

```bash
pip install -r requirements.txt
cp .env.example .env      # fill in the values
python -m bot.main
```

The variables that matter are `TELEGRAM_BOT_TOKEN`, `AUTHORIZED_USER_IDS`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `GROQ_API_KEY`, `MONGODB_URI`, plus `TELEGRAM_GROUP_ID` and the per-agent topic ids (`SEGRETERIA_TOPIC_ID`, `DIARIO_TOPIC_ID`) when the bot runs inside a forum-style group.

Tests:

```bash
pytest -q
```

The suite is mocked against the model and the transport, so it runs without keys — the LLM state is stubbed in `tests/mock_llm_state.py`.

## Limitations

| Item | Impact | Status |
|---|---|---|
| No measured answer quality | the agents are verified by the 9 behavioural suites, not by an accuracy figure on real conversations | open |
| The suite is mocked at the model boundary | the tests prove the graph, the gate and the tools behave; they say nothing about prompt quality | by design |
| Single-operator deployment | authorization is an allowlist of Telegram ids, not a tenant model | accepted |
| Agenda and registry depend on MongoDB | a fresh clone cannot exercise the real flows without a database | by choice |
| Two ad-hoc probe scripts at the root | they duplicate what `tests/` covers and confuse the layout | open |
| LLM cost is unbounded per conversation | the rate limiter caps the peak, not the daily spend | open |
