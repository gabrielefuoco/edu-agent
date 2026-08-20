import pytest
import os
from tests.conftest import FakeMessage, FakeBot, FakeVoice
from bot.handlers.commands import (
    cmd_start, run_setup, cmd_oggi, cmd_utenti, cmd_esporta, cmd_log, cmd_reset, cmd_progressi
)
from database.connection import get_collection, get_system_collection
from bot.main_registry import AGENT_REGISTRY
from bot.middlewares import current_user_id

@pytest.fixture(autouse=True)
def set_user_context():
    token = current_user_id.set("12345")
    yield
    current_user_id.reset(token)

@pytest.mark.asyncio
async def test_cmd_start_and_setup(mock_db):
    bot = FakeBot()
    msg = FakeMessage(text="/start", user_id=12345)
    await cmd_start(msg)
    assert len(msg.replies) == 1
    assert "Mini App" in str(msg.replies[0])
    
    # Run setup
    await run_setup(bot, chat_id=-100999, user_id="12345")
    # Verifica che le configurazioni siano state salvate in DB
    group_col = mock_db["edu_agent_system"]["groups"]
    cfg = await group_col.find_one({"group_id": -100999})
    assert cfg is not None
    assert cfg["segreteria_id"] == 101
    assert cfg["diario_id"] == 202
    assert int(cfg["segreteria_id"]) in AGENT_REGISTRY
    assert int(cfg["diario_id"]) in AGENT_REGISTRY

@pytest.mark.asyncio
async def test_cmd_oggi_and_utenti(mock_db):
    col_prog = mock_db["edu_agent_12345"]["programmazione"]
    from datetime import datetime
    from zoneinfo import ZoneInfo
    oggi = datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d")
    
    await col_prog.insert_one({
        "data": oggi, "ora_inizio": "15:00", "ora_fine": "16:30", "utente_id": "Chiara", "luogo": "Online"
    })
    
    msg_oggi = FakeMessage(text="/oggi", user_id=12345)
    await cmd_oggi(msg_oggi)
    assert any("Chiara" in r.get("text", "") for r in msg_oggi.replies)
    # Verifica invio file ics
    assert any("document" in r for r in msg_oggi.replies)
    
    # Test cmd_utenti
    col_utenti = mock_db["edu_agent_12345"]["utenti"]
    await col_utenti.insert_one({"nome": "Chiara", "ore_settimanali": 6, "note": []})
    msg_utenti = FakeMessage(text="/utenti", user_id=12345)
    await cmd_utenti(msg_utenti)
    assert any("Chiara" in r.get("text", "") for r in msg_utenti.replies)

@pytest.mark.asyncio
async def test_cmd_esporta_and_progressi(mock_db, monkeypatch):
    col_sess = mock_db["edu_agent_12345"]["diario_sessioni"]
    await col_sess.insert_one({
        "data": "2026-08-15", "ore_svolte": 2.0, "utente_id": "Davide", "testo_riassunto": "Lavoro svolto"
    })
    
    # Export excel
    msg_exp = FakeMessage(text="/esporta", user_id=12345)
    await cmd_esporta(msg_exp)
    assert any("document" in r for r in msg_exp.replies)
    
    # Progressi
    async def mock_summarize(texts, name):
        return f"Riassunto per {name}: ottimi risultati."
    monkeypatch.setattr("services.ai_service.summarize_progress", mock_summarize)
    
    msg_prog = FakeMessage(text="/progressi Davide", user_id=12345)
    await cmd_progressi(msg_prog)
    assert any("Progressi di Davide" in r.get("text", "") for r in msg_prog.replies)

@pytest.mark.asyncio
async def test_cmd_log_and_reset(mock_db):
    col_logs = mock_db["edu_agent_system"]["system_logs"]
    from datetime import datetime
    await col_logs.insert_one({
        "timestamp": datetime.now(), "level": "INFO", "module": "test", "message": "Test log message"
    })
    
    msg_log = FakeMessage(text="/log", user_id=12345)
    await cmd_log(msg_log)
    assert any("document" in r for r in msg_log.replies)
    # Log eliminati
    assert await col_logs.count_documents({}) == 0
    
    # Test reset
    msg_reset = FakeMessage(text="/reset", user_id=12345)
    await cmd_reset(msg_reset)
    assert any("Memoria del topic azzerata" in r.get("text", "") for r in msg_reset.replies)

@pytest.mark.asyncio
async def test_voice_message_transcription(driver, mock_db, monkeypatch):
    # Mock Whisper transcription
    async def mock_transcribe(file_path, known_names=None):
        return "Messaggio vocale trascritto: ciao a tutti"
    monkeypatch.setattr("bot.handlers.router.transcribe_audio", mock_transcribe)
    
    driver.user_sends(voice=FakeVoice(), user_id=12345) \
          .llm_will_reply("Ho ricevuto il tuo vocale!")
          
    msg = await driver.execute_message()
    assert any("Ho ricevuto il tuo vocale" in r.get("text", "") for r in msg.replies)
