import pytest
from langchain_core.runnables import RunnableConfig
from tools.write_tools import registra_sessione, crea_utente
from tools.read_tools import cerca_utenti

@pytest.mark.asyncio
async def test_registra_sessione_tool(mock_db):
    config = RunnableConfig(configurable={"user_id": "12345"})
    
    res = await registra_sessione.ainvoke({
        "Giorno": "2026-07-04",
        "Ore": 2.0,
        "Utente": "Luigi",
        "Attivita_svolte": "Fatto compiti",
        "Luogo": "Scuola"
    }, config=config)
    
    assert "registrata" in res
    
    col = mock_db["edu_agent_12345"]["diario_sessioni"]
    docs = await col.find().to_list(10)
    assert len(docs) == 1
    assert docs[0]["utente_id"] == "Luigi"

@pytest.mark.asyncio
async def test_crea_utente_duplicate(mock_db):
    config = RunnableConfig(configurable={"user_id": "12345"})
    
    # 1. Creiamo il primo utente
    await crea_utente.ainvoke({"nome": "Mario Rossi", "ore_settimanali": 10}, config=config)
    
    # 2. Tentiamo di crearne uno identico
    res = await crea_utente.ainvoke({"nome": "Mario Rossi", "ore_settimanali": 5}, config=config)
    assert "esiste già" in res
    
    col = mock_db["edu_agent_12345"]["utenti"]
    count = await col.count_documents({})
    assert count == 1 # Non deve averlo duplicato

@pytest.mark.asyncio
async def test_cerca_utenti_tool(mock_db):
    config = RunnableConfig(configurable={"user_id": "12345"})
    await crea_utente.ainvoke({"nome": "Luigi Bianchi", "ore_settimanali": 5}, config=config)
    
    res = await cerca_utenti.ainvoke({"query": "luigi"}, config=config)
    assert "Luigi Bianchi" in res
    
    res_empty = await cerca_utenti.ainvoke({"query": "giovanna"}, config=config)
    assert "Nessun utente trovato" in res_empty

@pytest.mark.asyncio
async def test_agenda_and_notes_tools(mock_db):
    config = RunnableConfig(configurable={"user_id": "12345"})
    from tools.write_tools import pianifica_sessione
    from tools.read_tools import leggi_agenda
    from tools.diario_tools import aggiungi_nota_utente, salva_diario_bordo
    
    # Pianifica sessione
    res_plan = await pianifica_sessione.ainvoke({
        "Data": "2026-08-25",
        "Ora_Inizio": "10:00",
        "Ora_Fine": "12:00",
        "Utente": "Luigi Bianchi",
        "Luogo": "Online"
    }, config=config)
    assert "pianificato" in res_plan
    
    # Leggi agenda
    agenda = await leggi_agenda.ainvoke({"data_inizio": "2026-08-20"}, config=config)
    assert "2026-08-25" in agenda
    assert "Luigi Bianchi" in agenda
    
    # Crea utente
    await crea_utente.ainvoke({"nome": "Luigi Bianchi", "ore_settimanali": 5}, config=config)

    # Aggiungi nota
    res_nota = await aggiungi_nota_utente.ainvoke({
        "nome_utente": "Luigi Bianchi",
        "nota_testuale": "Ottima attenzione oggi"
    }, config=config)
    assert "aggiunta con successo" in res_nota
    
    # Salva diario di bordo
    res_diario = await salva_diario_bordo.ainvoke({
        "data": "2026-08-20",
        "utente": "Luigi Bianchi",
        "testo_generato": "Sessione molto produttiva."
    }, config=config)
    assert "salvato con successo" in res_diario
