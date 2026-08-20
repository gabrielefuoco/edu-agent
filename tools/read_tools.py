import re
from typing import Optional
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from database.connection import get_collection

@tool
async def cerca_utenti(query: str, config: RunnableConfig) -> str:
    """Cerca nel database il nome completo di un utente. Restituisce anche il suo ID e la lista delle note episodiche con i relativi ID.

    Args:
        query: Nome o parte del nome dell'utente da cercare.
    """
    uid = config["configurable"]["user_id"]
    col_utenti = await get_collection("utenti", uid)
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    cursor = col_utenti.find({"nome": {"$regex": pattern}})
    utenti = await cursor.to_list(length=10)
    
    if not utenti:
        return f"Nessun utente trovato con nome simile a '{query}'."
        
    risposta = f"Utenti trovati (query '{query}'):\n"
    for u in utenti:
        risposta += f"- NOME: {u.get('nome')} | ORE: {u.get('ore_settimanali')} | ID DB: {u['_id']}\n"
        if u.get('preferenze'):
            risposta += f"  PREFERENZE GENERALI: {u.get('preferenze')}\n"
        note = u.get('note', [])
        if note:
            risposta += f"  NOTE EPISODICHE:\n"
            for n in note:
                risposta += f"    [{n['id']}] {n['testo']}\n"
        else:
            risposta += f"  NOTE EPISODICHE: Nessuna.\n"
    return risposta

@tool
async def leggi_storico_sessioni(utente: str, config: RunnableConfig, limite: int = 5) -> str:
    """Legge le sessioni passate di un utente per ricavare contesto. Restituisce anche l'id di ogni sessione per eventuali modifiche.

    Args:
        utente: Nome dell'utente.
        limite: Numero massimo di sessioni da recuperare (default 5).
    """
    uid = config["configurable"]["user_id"]
    col_sessioni = await get_collection("diario_sessioni", uid)
    pattern = re.compile(f'^{re.escape(utente)}$', re.IGNORECASE)
    cursor = col_sessioni.find({"utente_id": {"$regex": pattern}}).sort("data", -1).limit(limite)
    sessioni = await cursor.to_list(length=limite)
    
    if not sessioni:
        return f"Nessuno storico trovato per l'utente '{utente}'."
        
    risposta = f"Ultime {len(sessioni)} sessioni registrate per {utente}:\n"
    for s in sessioni:
        risposta += f"-[ID: {s['_id']}] DATA: {s.get('data')} | ORE: {s.get('ore_svolte')} | TESTO: {s.get('testo_riassunto')}\n"
    return risposta

@tool
async def leggi_agenda(data_inizio: str, config: RunnableConfig, data_fine: Optional[str] = None) -> str:
    """Legge gli appuntamenti pianificati nel futuro.

    Args:
        data_inizio: Data inizio ricerca in formato YYYY-MM-DD.
        data_fine: Data fine ricerca in formato YYYY-MM-DD (opzionale).
    """
    uid = config["configurable"]["user_id"]
    col_prog = await get_collection("programmazione", uid)
    query = {"data": {"$gte": data_inizio}}
    if data_fine:
        query["data"]["$lte"] = data_fine
        
    cursor = col_prog.find(query).sort("data", 1)
    appuntamenti = await cursor.to_list(length=50)
    
    if not appuntamenti:
        return f"Nessun appuntamento trovato a partire da {data_inizio}."
        
    risposta = f"Agenda dal {data_inizio}:\n"
    for a in appuntamenti:
        risposta += f"- {a.get('data')} | {a.get('ora_inizio')}-{a.get('ora_fine')} | {a.get('utente_id')} ({a.get('luogo')})\n"
    return risposta

@tool
async def leggi_diari_bordo(utente: str, config: RunnableConfig, limite: int = 3) -> str:
    """Legge i diari di bordo completi (dettagliati) passati di un utente. Restituisce anche l'ID per eventuali modifiche o eliminazioni.

    Args:
        utente: Nome dell'utente.
        limite: Numero massimo di diari da recuperare (default 3).
    """
    uid = config["configurable"]["user_id"]
    col_diari = await get_collection("diari_bordo", uid)
    pattern = re.compile(f'^{re.escape(utente)}$', re.IGNORECASE)
    cursor = col_diari.find({"utente": {"$regex": pattern}}).sort("data", -1).limit(limite)
    diari = await cursor.to_list(length=limite)
    
    if not diari:
        return f"Nessun diario di bordo trovato per l'utente '{utente}'."
        
    risposta = f"Ultimi {len(diari)} diari di bordo per {utente}:\n\n"
    for d in diari:
        risposta += f"=== DIARIO ID: {d['_id']} ===\n"
        risposta += f"DATA: {d.get('data')}\n"
        risposta += f"{d.get('testo_generato')}\n\n"
    return risposta
