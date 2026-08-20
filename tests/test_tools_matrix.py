import pytest
from bson import ObjectId
from langchain_core.runnables import RunnableConfig
from database.connection import get_collection
from tools.read_tools import (
    cerca_utenti, leggi_storico_sessioni, leggi_agenda, leggi_diari_bordo
)
from tools.write_tools import (
    registra_sessione, pianifica_sessione, crea_utente,
    elimina_sessione_pianificata, modifica_utente, elimina_utente,
    modifica_sessione_pianificata, modifica_sessione_passata,
    elimina_sessione_passata, modifica_nota_utente, elimina_nota_utente
)
from tools.diario_tools import (
    aggiungi_nota_utente, salva_diario_bordo, modifica_diario_bordo,
    elimina_diario_bordo, esporta_diari_docx
)

@pytest.mark.asyncio
async def test_cerca_utenti_and_read_tools(mock_db):
    config = RunnableConfig(configurable={"user_id": "test_user"})
    
    # 1. Popola dati
    await crea_utente.ainvoke({"nome": "Mario Rossi", "ore_settimanali": 10, "preferenze": "Mattina"}, config=config)
    await aggiungi_nota_utente.ainvoke({"nome_utente": "Mario Rossi", "nota_testuale": "Nota test 1"}, config=config)
    
    # Cerca esistente
    res = await cerca_utenti.ainvoke({"query": "mario"}, config=config)
    assert "Mario Rossi" in res
    assert "Mattina" in res
    assert "Nota test 1" in res
    
    # Cerca con regex special chars
    res_esc = await cerca_utenti.ainvoke({"query": "Mario (Rossi)"}, config=config)
    assert "Nessun utente trovato" in res_esc

    # Leggi storico sessioni vuoto vs con dati
    empty_hist = await leggi_storico_sessioni.ainvoke({"utente": "Inesistente"}, config=config)
    assert "Nessuno storico" in empty_hist
    
    await registra_sessione.ainvoke({
        "Giorno": "2026-08-10", "Ore": 1.5, "Utente": "Mario Rossi", "Attivita_svolte": "Studio"
    }, config=config)
    hist = await leggi_storico_sessioni.ainvoke({"utente": "Mario Rossi", "limite": 2}, config=config)
    assert "2026-08-10" in hist
    assert "1.5" in hist

@pytest.mark.asyncio
async def test_agenda_tools_and_date_ranges(mock_db):
    config = RunnableConfig(configurable={"user_id": "test_user"})
    
    await pianifica_sessione.ainvoke({
        "Data": "2026-09-01", "Ora_Inizio": "10:00", "Ora_Fine": "11:00", "Utente": "Anna", "Luogo": "Sede"
    }, config=config)
    await pianifica_sessione.ainvoke({
        "Data": "2026-09-15", "Ora_Inizio": "14:00", "Ora_Fine": "15:00", "Utente": "Anna", "Luogo": "Sede"
    }, config=config)
    
    # Leggi con data fine
    res_range = await leggi_agenda.ainvoke({"data_inizio": "2026-09-01", "data_fine": "2026-09-10"}, config=config)
    assert "2026-09-01" in res_range
    assert "2026-09-15" not in res_range
    
    # Modifica appuntamento
    mod_res = await modifica_sessione_pianificata.ainvoke({
        "Data_Attuale": "2026-09-01", "Ora_Inizio_Attuale": "10:00", "Utente": "Anna",
        "Nuova_Ora_Inizio": "10:30", "Nuova_Ora_Fine": "11:30"
    }, config=config)
    assert "modificato" in mod_res
    
    # Elimina appuntamento
    del_res = await elimina_sessione_pianificata.ainvoke({
        "Data": "2026-09-01", "Ora_Inizio": "10:30", "Utente": "Anna"
    }, config=config)
    assert "rimosso" in del_res

@pytest.mark.asyncio
async def test_cascading_rename_and_delete(mock_db):
    config = RunnableConfig(configurable={"user_id": "cascade_user"})
    
    # 1. Crea utente con sessioni, appuntamenti e diari
    await crea_utente.ainvoke({"nome": "Carlo Conti", "ore_settimanali": 4}, config=config)
    await registra_sessione.ainvoke({
        "Giorno": "2026-08-01", "Ore": 2.0, "Utente": "Carlo Conti", "Attivita_svolte": "Sessione 1"
    }, config=config)
    await pianifica_sessione.ainvoke({
        "Data": "2026-09-01", "Ora_Inizio": "09:00", "Ora_Fine": "10:00", "Utente": "Carlo Conti"
    }, config=config)
    await salva_diario_bordo.ainvoke({
        "data": "2026-08-01", "utente": "Carlo Conti", "testo_generato": "Diario Carlo"
    }, config=config)
    
    # 2. Rinomina utente (Cascata)
    rename_res = await modifica_utente.ainvoke({
        "nome_utente": "Carlo Conti", "nuovo_nome": "Carlo Magno"
    }, config=config)
    assert "rinominati" in rename_res
    
    col_sess = mock_db["edu_agent_cascade_user"]["diario_sessioni"]
    sess_doc = await col_sess.find_one({})
    assert sess_doc["utente_id"] == "Carlo Magno"
    
    # 3. Elimina utente (Cascata)
    del_res = await elimina_utente.ainvoke({"nome_utente": "Carlo Magno"}, config=config)
    assert "Eliminate anche tutte le sessioni" in del_res
    
    assert await mock_db["edu_agent_cascade_user"]["utenti"].count_documents({}) == 0
    assert await mock_db["edu_agent_cascade_user"]["diario_sessioni"].count_documents({}) == 0
    assert await mock_db["edu_agent_cascade_user"]["programmazione"].count_documents({}) == 0
    assert await mock_db["edu_agent_cascade_user"]["diari_bordo"].count_documents({}) == 0

@pytest.mark.asyncio
async def test_past_session_crud_and_invalid_ids(mock_db):
    config = RunnableConfig(configurable={"user_id": "test_crud"})
    col = mock_db["edu_agent_test_crud"]["diario_sessioni"]
    insert_res = await col.insert_one({
        "data": "2026-08-01", "ore_svolte": 1.0, "utente_id": "Elena", "testo_riassunto": "Prima"
    })
    valid_id = str(insert_res.inserted_id)
    
    # Modifica valida
    mod_res = await modifica_sessione_passata.ainvoke({
        "id_sessione": valid_id, "Nuove_Attivita": "Aggiornato", "Nuove_Ore": 2.5
    }, config=config)
    assert "modificata" in mod_res
    
    # Modifica con ID non valido
    inv_res = await modifica_sessione_passata.ainvoke({
        "id_sessione": "invalid_mongo_id", "Nuove_Attivita": "Fail"
    }, config=config)
    assert "non valido" in inv_res
    
    # Elimina valida ed elimina con ID non valido
    del_inv = await elimina_sessione_passata.ainvoke({"id_sessione": "99999"}, config=config)
    assert "non valido" in del_inv
    
    del_ok = await elimina_sessione_passata.ainvoke({"id_sessione": valid_id}, config=config)
    assert "eliminata" in del_ok

@pytest.mark.asyncio
async def test_notes_crud_matrix(mock_db):
    config = RunnableConfig(configurable={"user_id": "test_notes"})
    await crea_utente.ainvoke({"nome": "Sara", "ore_settimanali": 3}, config=config)
    
    # Aggiungi nota
    await aggiungi_nota_utente.ainvoke({"nome_utente": "Sara", "nota_testuale": "Prima nota"}, config=config)
    user_doc = await mock_db["edu_agent_test_notes"]["utenti"].find_one({"nome": "Sara"})
    note_id = user_doc["note"][0]["id"]
    
    # Modifica nota
    mod_nota = await modifica_nota_utente.ainvoke({
        "nome_utente": "Sara", "id_nota": note_id, "nuovo_testo": "Nota modificata"
    }, config=config)
    assert "aggiornata" in mod_nota
    
    # Elimina nota
    del_nota = await elimina_nota_utente.ainvoke({
        "nome_utente": "Sara", "id_nota": note_id
    }, config=config)
    assert "eliminata" in del_nota
    
    user_after = await mock_db["edu_agent_test_notes"]["utenti"].find_one({"nome": "Sara"})
    assert len(user_after["note"]) == 0

@pytest.mark.asyncio
async def test_diario_crud_and_docx_export(mock_db):
    from tests.conftest import FakeBot
    fake_bot = FakeBot()
    config = RunnableConfig(configurable={
        "user_id": "test_diario", "bot": fake_bot, "chat_id": 12345
    })
    
    # 1. Salva diario
    await salva_diario_bordo.ainvoke({
        "data": "2026-08-20", "utente": "Paolo", "testo_generato": "Testo Diario Completo"
    }, config=config)
    
    # 2. Leggi diario
    read_res = await leggi_diari_bordo.ainvoke({"utente": "Paolo"}, config=config)
    assert "Testo Diario Completo" in read_res
    
    col = mock_db["edu_agent_test_diario"]["diari_bordo"]
    d_doc = await col.find_one({})
    d_id = str(d_doc["_id"])
    
    # 3. Modifica diario
    mod_res = await modifica_diario_bordo.ainvoke({
        "id_diario": d_id, "nuovo_testo": "Testo Revisionato"
    }, config=config)
    assert "modificato con successo" in mod_res
    
    # 4. Esporta diario docx
    exp_res = await esporta_diari_docx.ainvoke({"utente": "Paolo"}, config=config)
    assert "inviato all'utente con successo" in exp_res
    assert len(fake_bot.sent_documents) == 1
    
    # 5. Elimina diario
    del_res = await elimina_diario_bordo.ainvoke({"id_diario": d_id}, config=config)
    assert "eliminato con successo" in del_res
