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

**Assistente multi-agente per operatori educativi**, costruito su LangGraph e sul framework per bot Telegram **aiogram**.

edu-agent aiuta un operatore educativo a gestire la parte operativa del lavoro con due agenti stateful complementari che condividono agenda, registro utenti e note per utente: uno tiene la segreteria, l'altro tiene il diario. Tutto ciò che un modello propone e che modificherebbe dei dati aspetta l'approvazione dell'operatore prima di accadere.

## Indice

- [I due agenti](#i-due-agenti)
- [Come funziona](#come-funziona)
- [Decisioni](#decisioni)
- [Mappa del repository](#mappa-del-repository)
- [Eseguirlo](#eseguirlo)
- [Limiti](#limiti)

## I due agenti

- **Segreteria Operativa** (`segretario`) — assistente di ufficio proattivo: registra e pianifica le sessioni, gestisce l'agenda, tiene il registro utenti e risponde a domande sulle sessioni passate rispetto agli appuntamenti futuri.
- **Diario di bordo** (`diario`) — tiene diari per utente e note di bordo, con export DOCX massivo.

Entrambi escono dalla stessa factory `create_agent` (LangGraph `StateGraph` più un `ToolNode` prebuilt), quindi condividono il ciclo di tool calling, il cancello di conferma sugli strumenti di scrittura e il rate limiting. Cambiano il prompt, gli strumenti e il topic su cui rispondono.

## Come funziona

**Un grafo per agente, costruito da una factory.** `create_agent` prende il nome di un modello, un system prompt e un insieme di strumenti, e monta sempre lo stesso `StateGraph`: un nodo `agent` che chiama il modello, un `ToolNode` che esegue gli strumenti, e l'arco condizionale che torna indietro. Aggiungere un terzo agente è un prompt e una lista di strumenti, non una nuova architettura.

**Un cancello di conferma su ogni scrittura.** Gli strumenti sono divisi fra lettura e scrittura. Uno strumento di scrittura non viene eseguito quando il modello lo chiama: la chiamata diventa una tastiera inline in Telegram, e l'operazione parte solo dopo che l'operatore ha toccato. È la differenza fra un assistente e un agente autonomo, e per uno strumento che prenota appuntamenti è tutto il punto.

**Le date si iniettano, non si deducono.** Il prompt dell'agente di segreteria porta con sé la data corrente, il giorno della settimana e valori `YYYY-MM-DD` espliciti in `Europe/Rome`. Le espressioni relative — «ieri», «lunedì scorso» — si risolvono su quello, invece di chiedere al modello aritmetica sul calendario, che fa male.

**I messaggi vocali si trascrivono col contesto.** Le note vocali vanno a **Groq Whisper**; i nomi conosciuti del registro utenti vengono passati come contesto, così i nomi propri escono scritti correttamente. Senza quell'indizio, il cognome di uno studente è quello che preferisce il modello acustico.

**Lo stato in MongoDB.** LangGraph salva il checkpoint della conversazione in Mongo, così una conversazione sopravvive al riavvio e i due agenti condividono lo stesso registro senza stato globale in memoria.

**Autorizzazione a lista bianca.** `AUTHORIZED_USER_IDS` fa da cancello al bot; la webapp valida i dati di init di Telegram con HMAC. Non ci sono account da gestire, perché il deployment serve una manciata di persone note.

## Decisioni

**Due agenti invece di uno generalista.** Un agente unico con tutti gli strumenti confonde «cosa abbiamo fatto martedì scorso» con «registra la sessione di oggi»: i prompt vogliono voci diverse e gli strumenti vogliono guardrail diversi. La separazione costa un topic id per agente e compra comportamenti chiari.

**Una factory condivisa invece di due implementazioni.** La logica interessante — ciclo, cancello, rate limiter — esiste una volta sola. Due copie divergerebbero esattamente nella parte che non deve divergere.

**L'human-in-the-loop è un cancello, non una politica.** La conferma avviene nel trasporto (la tastiera di Telegram), non nel prompt, così un modello che decide di essere proattivo non può aggirarla.

**OpenRouter per il modello, Groq per la trascrizione.** Il modello di chat sta dietro OpenRouter (`OPENROUTER_MODEL`, default `qwen/qwen3.7-flash`) così si cambia senza toccare il codice; la trascrizione sta dietro Groq perché Whisper lì è veloce ed economico, e questo è l'unico passo in cui la latenza si sente su ogni messaggio.

**Rate limiting per agente.** Il limitatore di picco è per agente e non globale: l'agente del diario non deve rallentare perché la segreteria ha una mattina piena.

## Mappa del repository

```
agents/     factory create_agent, prompt, stato, rate limiter
bot/        bot aiogram: comandi, callback, router, middleware, scheduler
tools/      strumenti di lettura e scrittura esposti agli agenti
services/   servizio AI, calendario, export DOCX
database/   connessione MongoDB e checkpointer di LangGraph
webapp/     frontend della webapp Telegram
utils/      helper condivisi
tests/      nove suite: flussi degli agenti, bot e voce, concorrenza e sicurezza,
            human-in-the-loop, router, servizi, strumenti e matrice degli strumenti
```

Circa 3.200 righe di Python. Due script nella radice, `test_aiogram.py` e `test_groq.py`, sono sonde scritte mentre si cablavano il trasporto e la chiamata a Whisper; non fanno parte della suite.

## Eseguirlo

Requisiti: Python 3.12 (vedi `.python-version`), un token di bot Telegram, una chiave OpenRouter, una chiave Groq e un'istanza MongoDB.

```bash
pip install -r requirements.txt
cp .env.example .env      # compila i valori
python -m bot.main
```

Le variabili che contano sono `TELEGRAM_BOT_TOKEN`, `AUTHORIZED_USER_IDS`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `GROQ_API_KEY`, `MONGODB_URI`, più `TELEGRAM_GROUP_ID` e i topic id per agente (`SEGRETERIA_TOPIC_ID`, `DIARIO_TOPIC_ID`) quando il bot gira dentro un gruppo in stile forum.

Test:

```bash
pytest -q
```

La suite è mockata sul modello e sul trasporto, quindi gira senza chiavi: lo stato del modello è sostituito in `tests/mock_llm_state.py`.

## Limiti

| Cosa | Impatto | Stato |
|---|---|---|
| Nessuna qualità delle risposte misurata | gli agenti sono verificati dalle 9 suite comportamentali, non da una cifra di accuratezza su conversazioni reali | aperto |
| La suite è mockata al confine del modello | i test dimostrano che grafo, cancello e strumenti si comportano; non dicono nulla sulla qualità dei prompt | per progetto |
| Deployment a singolo operatore | l'autorizzazione è una lista bianca di id Telegram, non un modello multi-tenant | accettato |
| Agenda e registro dipendono da MongoDB | un clone pulito non può esercitare i flussi reali senza un database | per scelta |
| Due script di sonda nella radice | duplicano ciò che `tests/` copre e confondono la struttura | aperto |
| Il costo del modello non è limitato per conversazione | il rate limiter limita il picco, non la spesa giornaliera | aperto |
