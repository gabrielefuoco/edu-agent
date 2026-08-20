import pytest
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, ToolMessage
from agents.segretario import create_segretario
from agents.diario import create_diario_agent
from bot.main_registry import AGENT_REGISTRY
from langgraph.checkpoint.memory import MemorySaver

@pytest.fixture(autouse=True)
def setup_agents():
    checkpointer = MemorySaver()
    segretario = create_segretario(checkpointer)
    diario = create_diario_agent(checkpointer)
    AGENT_REGISTRY.clear()
    AGENT_REGISTRY[None] = segretario
    AGENT_REGISTRY["segretario"] = segretario
    AGENT_REGISTRY[100] = segretario
    AGENT_REGISTRY["diario"] = diario
    AGENT_REGISTRY[200] = diario

@pytest.mark.asyncio
async def test_pure_read_flow(driver, mock_db):
    # Pre-popola utente
    col = mock_db["edu_agent_12345"]["utenti"]
    await col.insert_one({"nome": "Federico", "ore_settimanali": 8, "preferenze": "Pomeriggio", "note": []})
    
    # Flusso di sola lettura: l'agente chiama cerca_utenti, il ToolNode lo esegue subito senza interrupt
    driver.user_sends("Cerca informazioni su Federico") \
          .llm_will_call_tool("cerca_utenti", {"query": "Federico"}) \
          .llm_will_reply("Ho trovato Federico: ha 8 ore settimanali e preferisce il pomeriggio.")
          
    msg = await driver.execute_message()
    
    # Nessun interrupt di richiesta conferma
    assert not any("Richiesta di conferma" in r["text"] for r in msg.replies)
    # Risposta finale consegnata
    assert any("Ho trovato Federico" in r["text"] for r in msg.replies)

@pytest.mark.asyncio
async def test_write_flow_cancellation(driver, mock_db):
    driver.user_sends("Crea utente Giorgio") \
          .llm_will_call_tool("crea_utente", {"nome": "Giorgio", "ore_settimanali": 6}) \
          .llm_will_reply("Operazione annullata come richiesto.")
          
    msg = await driver.execute_message()
    assert "Richiesta di conferma" in msg.replies[-1]["text"]
    
    # L'utente clicca Annulla
    await driver.user_clicks_cancel()
    
    # Verifica che l'utente NON sia stato creato nel DB
    col = mock_db["edu_agent_12345"]["utenti"]
    count = await col.count_documents({"nome": "Giorgio"})
    assert count == 0
    assert any("Azione Annullata" in r["text"] for r in msg.replies)

@pytest.mark.asyncio
async def test_implicit_cancel_on_new_user_message(driver, mock_db):
    # 1. User avvia un'operazione di scrittura
    driver.user_sends("Elimina utente Marco") \
          .llm_will_call_tool("elimina_utente", {"nome_utente": "Marco"})
          
    msg1 = await driver.execute_message()
    assert "Richiesta di conferma" in msg1.replies[-1]["text"]
    
    # 2. Invece di cliccare bottoni, l'utente scrive un nuovo messaggio
    driver.user_sends("Quali sono gli orari di oggi?") \
          .llm_will_reply("Ecco gli orari di oggi: tutto libero.")
          
    msg2 = await driver.execute_message()
    # Il nuovo messaggio deve essere processato normalmente
    assert any("Ecco gli orari di oggi" in r["text"] for r in msg2.replies)

@pytest.mark.asyncio
async def test_memory_manager_node():
    long_text = "A" * 7000
    state = {
        "messages": [
            HumanMessage(content=long_text),
            AIMessage(content=long_text),
            HumanMessage(content=long_text),
            AIMessage(content=long_text),
            HumanMessage(content="Ultima richiesta")
        ]
    }
    
    agent_dict = AGENT_REGISTRY[None]
    graph = agent_dict["graph"]
    memory_node = graph.nodes["memory"]
    res = await memory_node.ainvoke(state)
    assert "messages" in res
    assert "troncato" in res["messages"][0].content
    assert len(res["messages"]) == 4 # 1 SystemMessage + 3 last messages
