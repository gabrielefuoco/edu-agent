import asyncio
import pytest
from langchain_core.messages import AIMessage
from tests.conftest import FakeMessage
from bot.handlers.router import route_message
from database.connection import get_collection
from agents.segretario import create_segretario
from bot.main_registry import AGENT_REGISTRY
from langgraph.checkpoint.memory import MemorySaver

@pytest.fixture(autouse=True)
def setup_agents():
    checkpointer = MemorySaver()
    segretario = create_segretario(checkpointer)
    AGENT_REGISTRY.clear()
    AGENT_REGISTRY[None] = segretario
    AGENT_REGISTRY["segretario"] = segretario

@pytest.mark.asyncio
async def test_tenant_isolation_between_users(mock_db, monkeypatch):
    # User 11111 esegue una registrazione
    from tools.write_tools import registra_sessione
    from langchain_core.runnables import RunnableConfig
    
    cfg_user1 = RunnableConfig(configurable={"user_id": "11111"})
    cfg_user2 = RunnableConfig(configurable={"user_id": "22222"})
    
    await registra_sessione.ainvoke({
        "Giorno": "2026-08-20", "Ore": 2.0, "Utente": "User One Kid", "Attivita_svolte": "Studio"
    }, config=cfg_user1)
    
    await registra_sessione.ainvoke({
        "Giorno": "2026-08-20", "Ore": 3.0, "Utente": "User Two Kid", "Attivita_svolte": "Disegno"
    }, config=cfg_user2)
    
    # Verifica che il DB di 11111 contenga solo il proprio record
    col1 = mock_db["edu_agent_11111"]["diario_sessioni"]
    docs1 = await col1.find().to_list(10)
    assert len(docs1) == 1
    assert docs1[0]["utente_id"] == "User One Kid"
    
    # Verifica che il DB di 22222 contenga solo il proprio record
    col2 = mock_db["edu_agent_22222"]["diario_sessioni"]
    docs2 = await col2.find().to_list(10)
    assert len(docs2) == 1
    assert docs2[0]["utente_id"] == "User Two Kid"

@pytest.mark.asyncio
async def test_group_owner_context_routing(driver, mock_db, monkeypatch):
    # Simuliamo un gruppo dove l'owner è 99999 e il collaboratore che scrive è 88888
    async def mock_group(group_id):
        return {"group_id": group_id, "segreteria_id": None, "diario_id": 200, "owner_id": "99999"}
    monkeypatch.setattr("bot.handlers.router.get_group_config", mock_group)
    monkeypatch.setattr("bot.handlers.callbacks.get_group_config", mock_group)
    
    driver.user_sends("Registra 1 ora per Luca", thread_id=None, user_id=88888) \
          .llm_will_call_tool("registra_sessione", {
              "Giorno": "2026-08-20", "Ore": 1.0, "Utente": "Luca", "Attivita_svolte": "Compiti"
          }) \
          .llm_will_reply("Registrato per Luca!")
          
    await driver.execute_message()
    await driver.user_clicks_confirm(user_id=88888)
    
    # Il record deve essere finito nel DB dell'owner 99999, non del collaboratore 88888!
    assert await mock_db["edu_agent_99999"]["diario_sessioni"].count_documents({"utente_id": "Luca"}) == 1
    assert "edu_agent_88888" not in await mock_db.list_database_names()

@pytest.mark.asyncio
async def test_rate_limiter_sliding_window(fake_msg_factory):
    user_id = 77777
    agent = AGENT_REGISTRY[None]
    rate_limiter = agent["rate_limiter"]
    
    # Consumiamo 10 richieste
    for _ in range(10):
        allowed, err = rate_limiter.check(str(user_id))
        assert allowed is True
        assert err is None
        
    # L'11esima richiesta deve essere bloccata
    allowed, err = rate_limiter.check(str(user_id))
    assert allowed is False
    assert "Troppi messaggi" in err

@pytest.mark.asyncio
async def test_concurrent_messages_locking(fake_msg_factory, monkeypatch):
    # Invio di 2 messaggi simultanei per lo stesso thread
    msg1 = fake_msg_factory("Messaggio concorrente 1", thread_id=None, user_id=12345)
    msg2 = fake_msg_factory("Messaggio concorrente 2", thread_id=None, user_id=12345)
    
    # Esecuzione concorrente con asyncio.gather
    res1, res2 = await asyncio.gather(
        route_message(msg1),
        route_message(msg2)
    )
    
    # Entrambi i messaggi devono ricevere risposta senza race conditions o crash
    assert len(msg1.replies) >= 1
    assert len(msg2.replies) >= 1
