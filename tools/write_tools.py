import re
from typing import Optional
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from database.connection import get_collection
from bson import ObjectId

@tool
async def registra_sessione(Giorno: str, Ore: float, Utente: str, Attivita_svolte: str, config: RunnableConfig, Luogo: Optional[str] = None) -> str:
    """Salva una sessione GIA' AVVENUTA in passato o nella giornata di oggi.

    Args:
        Giorno: Data in formato YYYY-MM-DD.
        Ore: Ore svolte (es. 1.5 o 2).
        Utente: Nome dell'utente.
        Attivita_svolte: Riassunto delle attività svolte.
        Luogo: Luogo dell'incontro (opzionale).
    """
    uid = config["configurable"]["user_id"]
    col_sessioni = await get_collection("diario_sessioni", uid)
    
    doc = {
        "data": Giorno,
        "utente_id": Utente,
        "ore_svolte": Ore,
        "testo_riassunto": Attivita_svolte,
        "luogo": Luogo
    }
    await col_sessioni.insert_one(doc)
    return f"✅ Sessione per {Utente} registrata il {Giorno} ({Ore}h)."

@tool
async def pianifica_sessione(Data: str, Ora_Inizio: str, Ora_Fine: str, Utente: str, config: RunnableConfig, Luogo: Optional[str] = None) -> str:
    """Pianifica un appuntamento FUTURO in agenda.

    Args:
        Data: Data in formato YYYY-MM-DD.
        Ora_Inizio: Ora inizio HH:MM.
        Ora_Fine: Ora fine HH:MM.
        Utente: Nome dell'utente.
        Luogo: Luogo dell'appuntamento (opzionale).
    """
    uid = config["configurable"]["user_id"]
    col_prog = await get_collection("programmazione", uid)
    
    doc = {
        "data": Data,
        "ora_inizio": Ora_Inizio,
        "ora_fine": Ora_Fine,
        "utente_id": Utente,
        "luogo": Luogo
    }
    await col_prog.insert_one(doc)
    return f"✅ Appuntamento pianificato per {Utente} il {Data} dalle {Ora_Inizio} alle {Ora_Fine}."

@tool
async def crea_utente(nome: str, config: RunnableConfig, ore_settimanali: float = 0, preferenze: str = "") -> str:
    """Crea un nuovo utente. Usalo SOLO se l'utente non è nella lista.

    Args:
        nome: Nome e cognome dell'utente.
        ore_settimanali: Ore settimanali previste (default 0).
        preferenze: Preferenze generali dell'utente.
    """
    uid = config["configurable"]["user_id"]
    col_utenti = await get_collection("utenti", uid)
    pattern = re.compile(f'^{re.escape(nome)}$', re.IGNORECASE)
    
    existing = await col_utenti.find_one({"nome": {"$regex": pattern}})
    if existing:
        return f"⚠️ Errore: Un utente con nome simile ({existing['nome']}) esiste già."
        
    doc = {
        "nome": nome,
        "ore_settimanali": ore_settimanali,
        "preferenze": preferenze,
        "note": []
    }
    await col_utenti.insert_one(doc)
    return f"✅ Utente {nome} creato con successo."

@tool
async def elimina_sessione_pianificata(Data: str, Ora_Inizio: str, Utente: str, config: RunnableConfig) -> str:
    """Annulla e rimuove un appuntamento futuro precedentemente pianificato.

    Args:
        Data: Data dell'appuntamento (YYYY-MM-DD).
        Ora_Inizio: Ora di inizio dell'appuntamento (HH:MM).
        Utente: Nome dell'utente.
    """
    uid = config["configurable"]["user_id"]
    col_prog = await get_collection("programmazione", uid)
    pattern = re.compile(f'^{re.escape(Utente)}$', re.IGNORECASE)
    
    res = await col_prog.delete_one({"data": Data, "ora_inizio": Ora_Inizio, "utente_id": {"$regex": pattern}})
    if res.deleted_count > 0:
        return f"✅ Appuntamento rimosso."
    else:
        return f"⚠️ Nessun appuntamento trovato."

@tool
async def modifica_utente(nome_utente: str, config: RunnableConfig, nuovo_nome: Optional[str] = None, ore_settimanali: Optional[float] = None, preferenze: Optional[str] = None) -> str:
    """Aggiorna i dati generali di un utente esistente (incluso il cambio nome).

    Args:
        nome_utente: Nome esatto dell'utente da modificare.
        nuovo_nome: Nuovo nome (se deve essere rinominato).
        ore_settimanali: Nuove ore settimanali.
        preferenze: Nuove preferenze.
    """
    uid = config["configurable"]["user_id"]
    col_utenti = await get_collection("utenti", uid)
    pattern = re.compile(f"^{re.escape(nome_utente)}$", re.IGNORECASE)
    
    update_doc = {}
    if nuovo_nome is not None: update_doc["nome"] = nuovo_nome
    if ore_settimanali is not None: update_doc["ore_settimanali"] = ore_settimanali
    if preferenze is not None: update_doc["preferenze"] = preferenze
        
    if not update_doc:
        return "Nessuna modifica richiesta."
        
    res = await col_utenti.update_one({"nome": {"$regex": pattern}}, {"$set": update_doc})
    if res.modified_count > 0:
        msg = f"✅ Utente aggiornato."
        if nuovo_nome:
            col_sess = await get_collection("diario_sessioni", uid)
            await col_sess.update_many({"utente_id": {"$regex": pattern}}, {"$set": {"utente_id": nuovo_nome}})
            col_prog = await get_collection("programmazione", uid)
            await col_prog.update_many({"utente_id": {"$regex": pattern}}, {"$set": {"utente_id": nuovo_nome}})
            col_diari = await get_collection("diari_bordo", uid)
            await col_diari.update_many({"utente": {"$regex": pattern}}, {"$set": {"utente": nuovo_nome}})
            msg += " Sessioni, appuntamenti e diari associati sono stati rinominati."
        return msg
    return "⚠️ Utente non trovato o dati identici."

@tool
async def elimina_utente(nome_utente: str, config: RunnableConfig) -> str:
    """Elimina definitivamente un utente dal database e tutti i dati associati. ATTENZIONE: azione irreversibile.

    Args:
        nome_utente: Nome esatto dell'utente da eliminare.
    """
    uid = config["configurable"]["user_id"]
    col_utenti = await get_collection("utenti", uid)
    pattern = re.compile(f"^{re.escape(nome_utente)}$", re.IGNORECASE)
    
    res = await col_utenti.delete_one({"nome": {"$regex": pattern}})
    if res.deleted_count > 0:
        msg = f"✅ Utente '{nome_utente}' eliminato."
        col_sess = await get_collection("diario_sessioni", uid)
        await col_sess.delete_many({"utente_id": {"$regex": pattern}})
        col_prog = await get_collection("programmazione", uid)
        await col_prog.delete_many({"utente_id": {"$regex": pattern}})
        col_diari = await get_collection("diari_bordo", uid)
        await col_diari.delete_many({"utente": {"$regex": pattern}})
        msg += " Eliminate anche tutte le sessioni, appuntamenti e diari associati."
        return msg
    return "⚠️ Utente non trovato."

@tool
async def modifica_sessione_pianificata(Data_Attuale: str, Ora_Inizio_Attuale: str, Utente: str, config: RunnableConfig, Nuova_Data: Optional[str] = None, Nuova_Ora_Inizio: Optional[str] = None, Nuova_Ora_Fine: Optional[str] = None, Nuovo_Luogo: Optional[str] = None) -> str:
    """Modifica un appuntamento futuro già pianificato.

    Args:
        Data_Attuale: Data attuale dell'appuntamento (YYYY-MM-DD).
        Ora_Inizio_Attuale: Ora di inizio attuale (HH:MM).
        Utente: Nome dell'utente.
        Nuova_Data: Nuova data (YYYY-MM-DD).
        Nuova_Ora_Inizio: Nuovo orario inizio (HH:MM).
        Nuova_Ora_Fine: Nuovo orario fine (HH:MM).
        Nuovo_Luogo: Nuovo luogo.
    """
    uid = config["configurable"]["user_id"]
    col_prog = await get_collection("programmazione", uid)
    pattern = re.compile(f'^{re.escape(Utente)}$', re.IGNORECASE)
    
    update_doc = {}
    if Nuova_Data: update_doc["data"] = Nuova_Data
    if Nuova_Ora_Inizio: update_doc["ora_inizio"] = Nuova_Ora_Inizio
    if Nuova_Ora_Fine: update_doc["ora_fine"] = Nuova_Ora_Fine
    if Nuovo_Luogo: update_doc["luogo"] = Nuovo_Luogo
    
    if not update_doc:
        return "Nessuna modifica specificata."
    
    res = await col_prog.update_one({"data": Data_Attuale, "ora_inizio": Ora_Inizio_Attuale, "utente_id": {"$regex": pattern}}, {"$set": update_doc})
    if res.modified_count > 0:
        return "✅ Appuntamento modificato."
    return "⚠️ Appuntamento non trovato."

@tool
async def modifica_sessione_passata(id_sessione: str, config: RunnableConfig, Nuova_Data: Optional[str] = None, Nuove_Ore: Optional[float] = None, Nuove_Attivita: Optional[str] = None) -> str:
    """Modifica una sessione già registrata nel diario.

    Args:
        id_sessione: ID della sessione nel database.
        Nuova_Data: Nuova data (YYYY-MM-DD).
        Nuove_Ore: Nuove ore svolte.
        Nuove_Attivita: Nuovo riassunto attività.
    """
    uid = config["configurable"]["user_id"]
    col_sessioni = await get_collection("diario_sessioni", uid)
    
    update_doc = {}
    if Nuova_Data: update_doc["data"] = Nuova_Data
    if Nuove_Ore is not None: update_doc["ore_svolte"] = Nuove_Ore
    if Nuove_Attivita: update_doc["testo_riassunto"] = Nuove_Attivita
    
    if not update_doc:
        return "Nessuna modifica specificata."
    
    try:
        res = await col_sessioni.update_one({"_id": ObjectId(id_sessione)}, {"$set": update_doc})
        if res.modified_count > 0:
            return "✅ Sessione modificata."
        return "⚠️ Sessione non trovata."
    except Exception:
        return "⚠️ ID sessione non valido."

@tool
async def elimina_sessione_passata(id_sessione: str, config: RunnableConfig) -> str:
    """Elimina definitivamente una sessione passata dal diario.

    Args:
        id_sessione: ID della sessione da eliminare.
    """
    uid = config["configurable"]["user_id"]
    col_sessioni = await get_collection("diario_sessioni", uid)
    
    try:
        res = await col_sessioni.delete_one({"_id": ObjectId(id_sessione)})
        if res.deleted_count > 0:
            return "✅ Sessione eliminata."
        return "⚠️ Sessione non trovata."
    except Exception:
        return "⚠️ ID sessione non valido."

@tool
async def modifica_nota_utente(nome_utente: str, id_nota: int, nuovo_testo: str, config: RunnableConfig) -> str:
    """Modifica il testo di una nota episodica esistente.

    Args:
        nome_utente: Nome dell'utente.
        id_nota: ID della nota da modificare.
        nuovo_testo: Nuovo testo della nota.
    """
    uid = config["configurable"]["user_id"]
    col_utenti = await get_collection("utenti", uid)
    pattern = re.compile(f'^{re.escape(nome_utente)}$', re.IGNORECASE)
    
    user = await col_utenti.find_one({"nome": {"$regex": pattern}})
    if not user:
        return f"Errore: Utente '{nome_utente}' non trovato."
    
    res = await col_utenti.update_one(
        {"_id": user["_id"], "note.id": id_nota}, 
        {"$set": {"note.$.testo": nuovo_testo}}
    )
    
    if res.modified_count > 0:
        return f"✅ Nota {id_nota} aggiornata."
    return f"⚠️ Nota con ID {id_nota} non trovata."

@tool
async def elimina_nota_utente(nome_utente: str, id_nota: int, config: RunnableConfig) -> str:
    """Elimina una nota episodica di un utente.

    Args:
        nome_utente: Nome dell'utente.
        id_nota: ID della nota da eliminare.
    """
    uid = config["configurable"]["user_id"]
    col_utenti = await get_collection("utenti", uid)
    pattern = re.compile(f'^{re.escape(nome_utente)}$', re.IGNORECASE)
    
    user = await col_utenti.find_one({"nome": {"$regex": pattern}})
    if not user:
        return f"Errore: Utente '{nome_utente}' non trovato."
    
    res = await col_utenti.update_one(
        {"_id": user["_id"]}, 
        {"$pull": {"note": {"id": id_nota}}}
    )
    
    if res.modified_count > 0:
        return f"✅ Nota {id_nota} eliminata."
    return f"⚠️ Nota con ID {id_nota} non trovata."
