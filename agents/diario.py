import os
from agents.factory import create_agent
from agents.prompts import build_diario_prompt
from tools.read_tools import cerca_utenti, leggi_storico_sessioni, leggi_diari_bordo
from tools.diario_tools import salva_diario_bordo, aggiungi_nota_utente, modifica_diario_bordo, elimina_diario_bordo, esporta_diari_docx

def create_diario_agent(checkpointer):
    read_tools = [cerca_utenti, leggi_storico_sessioni, leggi_diari_bordo]
    write_tools = [salva_diario_bordo, aggiungi_nota_utente, modifica_diario_bordo, elimina_diario_bordo, esporta_diari_docx]
    
    return create_agent(
        agent_name="diario",
        model_name=os.getenv("OPENROUTER_MODEL", "qwen/qwen3.7-flash"),
        system_prompt_builder=build_diario_prompt,
        checkpointer=checkpointer,
        read_tools=read_tools,
        write_tools=write_tools,
        max_iterations=10,
        rate_limit_min=10,
        rate_limit_hour=100,
    )
