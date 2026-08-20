import re
from typing import Optional
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from database.connection import get_collection
from bson import ObjectId

@tool
async def aggiungi_nota_utente(nome_utente: str, nota_testuale: str, config: RunnableConfig) -> str:
    """Aggiunge una nuova nota episodica a un utente per tracciare progressi o avvenimenti.

    Args:
        nome_utente: Il nome dell'utente.
        nota_testuale: Il testo della nota.
    """
    uid = config["configurable"]["user_id"]
    col_utenti = await get_collection("utenti", uid)
    pattern = re.compile(f'^{re.escape(nome_utente)}$', re.IGNORECASE)
    
    user = await col_utenti.find_one({"nome": {"$regex": pattern}})
    if not user:
        return f"Errore: Utente '{nome_utente}' non trovato."
        
    import time
    new_id = int(time.time() * 1000)
    nuova_nota = {"id": new_id, "testo": nota_testuale}
    
    await col_utenti.update_one(
        {"_id": user["_id"]},
        {"$push": {"note": nuova_nota}}
    )
    return f"Nota (ID {new_id}) aggiunta con successo all'utente {user['nome']}."

@tool
async def salva_diario_bordo(data: str, utente: str, testo_generato: str, config: RunnableConfig, note_estratte: Optional[list[str]] = None) -> str:
    """Salva un diario di bordo nel database. Deve essere approvato dall'operatore.

    Args:
        data: Data del diario in formato YYYY-MM-DD.
        utente: Nome dell'utente.
        testo_generato: Il testo formattato del diario di bordo.
        note_estratte: Elenco opzionale di note estratte automaticamente.
    """
    uid = config["configurable"]["user_id"]
    col_diari = await get_collection("diari_bordo", uid)
    
    doc = {
        "data": data,
        "utente": utente,
        "prompt_originale": config["configurable"].get("original_text", ""),
        "testo_generato": testo_generato,
        "note_estratte": note_estratte or []
    }
    
    await col_diari.insert_one(doc)
    return f"Diario di bordo salvato con successo per {utente} il {data}."

@tool
async def modifica_diario_bordo(id_diario: str, nuovo_testo: str, config: RunnableConfig) -> str:
    """Modifica (sovrascrive) un diario di bordo esistente.

    Args:
        id_diario: L'ID del diario da modificare (recuperato tramite leggi_diari_bordo).
        nuovo_testo: Il nuovo testo completo del diario.
    """
    uid = config["configurable"]["user_id"]
    col_diari = await get_collection("diari_bordo", uid)
    
    try:
        obj_id = ObjectId(id_diario)
    except Exception:
        return f"Errore: L'ID '{id_diario}' non è valido."
        
    result = await col_diari.update_one({"_id": obj_id}, {"$set": {"testo_generato": nuovo_testo}})
    if result.matched_count == 0:
        return f"Errore: Diario con ID '{id_diario}' non trovato."
    return f"✅ Diario di bordo (ID {id_diario}) modificato con successo."

@tool
async def elimina_diario_bordo(id_diario: str, config: RunnableConfig) -> str:
    """Elimina definitivamente un diario di bordo.

    Args:
        id_diario: L'ID del diario da eliminare.
    """
    uid = config["configurable"]["user_id"]
    col_diari = await get_collection("diari_bordo", uid)
    
    try:
        obj_id = ObjectId(id_diario)
    except Exception:
        return f"Errore: L'ID '{id_diario}' non è valido."
        
    result = await col_diari.delete_one({"_id": obj_id})
    if result.deleted_count == 0:
        return f"Errore: Diario con ID '{id_diario}' non trovato."
    return f"🗑️ Diario di bordo (ID {id_diario}) eliminato con successo."

@tool
async def esporta_diari_docx(config: RunnableConfig, utente: Optional[str] = None, data_inizio: Optional[str] = None, data_fine: Optional[str] = None) -> str:
    """Esporta i diari di bordo in formato Word (.docx) e li invia direttamente all'utente in chat. Usa questo tool quando l'utente ti chiede di scaricare o esportare i diari.

    Args:
        utente: Nome dell'utente di cui esportare i diari (opzionale).
        data_inizio: Data di inizio in formato YYYY-MM-DD (opzionale).
        data_fine: Data di fine in formato YYYY-MM-DD (opzionale).
    """
    from services.export_docx_service import export_diari_to_docx
    import os
    from aiogram.types import FSInputFile
    
    uid = config["configurable"]["user_id"]
    bot = config["configurable"].get("bot")
    chat_id = config["configurable"].get("chat_id")
    
    if not bot or not chat_id:
        return "Errore: impossibile inviare il file (contesto Telegram mancante)."
        
    filepath = await export_diari_to_docx(
        user_id=uid,
        utente=utente,
        data_inizio=data_inizio,
        data_fine=data_fine
    )
    
    if not filepath:
        return f"Nessun diario di bordo trovato con i filtri specificati (utente: {utente}, periodo: {data_inizio} - {data_fine})."
        
    try:
        doc = FSInputFile(filepath)
        await bot.send_document(chat_id=chat_id, document=doc, caption="Ecco il documento Word con i diari esportati!")
        os.remove(filepath)
        return "Esportazione completata. Il file DOCX è stato inviato all'utente con successo."
    except Exception as e:
        if os.path.exists(filepath):
            os.remove(filepath)
        return f"Errore durante l'invio del file: {str(e)}"

