import os
import time
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_openai import ChatOpenAI
from agents.state import AgentState
from agents.rate_limiter import InMemoryRateLimiter
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from database.connection import get_collection
from datetime import datetime
from zoneinfo import ZoneInfo
from utils.logger import logger

def create_agent(
    agent_name: str,
    model_name: str,
    system_prompt_builder,
    checkpointer,
    read_tools: list = None,
    write_tools: list = None,
    max_iterations: int = 10,
    rate_limit_min: int = 10,
    rate_limit_hour: int = 100,
) -> dict:
    """Factory to create a LangGraph agent with specific tools and configuration."""
    read_tools = read_tools or []
    write_tools = write_tools or []
    tools = read_tools + write_tools
    write_names = {t.name for t in write_tools}
    
    api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.error("⚠️ ATTENZIONE: OPENROUTER_API_KEY non trovata nelle variabili d'ambiente!")
        api_key = "MISSING_KEY"
    
    llm = ChatOpenAI(
        model=model_name,
        api_key=api_key,
        base_url="https://openrouter.ai/api/v1",
        temperature=0,
        default_headers={
            "HTTP-Referer": "https://github.com/gabrielefuoco/edu-agent",
            "X-Title": "EduAgent",
        }
    )
    llm_with_tools = llm.bind_tools(tools) if tools else llm
    
    # 1. Memory Manager Node (pre-LLM)
    async def memory_manager(state: AgentState):
        messages = state["messages"]
        total_chars = sum(len(str(m.content)) for m in messages)
        if total_chars > 25000 and len(messages) > 4:
            return {"messages": [SystemMessage(content=f"Il contesto è stato troncato per motivi di memoria. Mantieni il focus sulle ultime richieste.")] + messages[-3:]}
        return {}

    # 2. LLM Node
    async def call_model(state: AgentState, config):
        messages = list(state["messages"]) # Creiamo una copia per sicurezza
        
        # 1. Recuperiamo i dati freschi dal DB per costruire il System Prompt
        if agent_name == "segretario":
            uid = config.get("configurable", {}).get("user_id")
            col_utenti = await get_collection("utenti", uid)
            col_prog = await get_collection("programmazione", uid)
            oggi = datetime.now(ZoneInfo("Europe/Rome")).strftime("%Y-%m-%d")
            
            utenti_list = await col_utenti.find().to_list(100)
            agenda_list = await col_prog.find({"data": oggi}).to_list(50)
            
            sys_text = system_prompt_builder(utenti_list, agenda_list)
        else:
            # Per l'agente 'diario' non passiamo argomenti al builder
            sys_text = system_prompt_builder()
            
        sys_msg = SystemMessage(content=sys_text)
        
        # 2. Rimuoviamo eventuali SystemMessage precedenti per evitare conflitti o accumuli
        filtered_messages = [m for m in messages if not isinstance(m, SystemMessage)]
            
        # 3. Invochiamo il modello (il system prompt viene prepeso al volo)
        response = await llm_with_tools.ainvoke([sys_msg] + filtered_messages)
        return {"messages": [response]}

    # 3. Router
    def should_continue(state: AgentState) -> str:
        messages = state["messages"]
        last_message = messages[-1]
        
        if not getattr(last_message, "tool_calls", None):
            return "end"
            
        # Sicurezza per loop infiniti (es. troppe chiamate tool consecutive)
        # Contiamo quanti AIMessage con tool_calls ci sono senza un HumanMessage in mezzo
        consecutive_tool_calls = 0
        for m in reversed(messages):
            if isinstance(m, HumanMessage):
                break
            if isinstance(m, AIMessage) and getattr(m, "tool_calls", None):
                consecutive_tool_calls += 1
                
        if consecutive_tool_calls > max_iterations:
            return "end"
            
        has_write = any(tc["name"] in write_names for tc in last_message.tool_calls)
        
        if has_write:
            return "write_tools"
        elif last_message.tool_calls:
            return "read_tools"
            
        return "end"

    # Costruzione del grafo
    workflow = StateGraph(AgentState)
    workflow.add_node("memory", memory_manager)
    workflow.add_node("agent", call_model)
    
    if tools:
        # Usiamo tutti i tools per entrambi i nodi così in caso di chiamate miste il ToolNode non va in errore
        workflow.add_node("read_tools", ToolNode(tools))
        workflow.add_edge("read_tools", "agent")
        
        workflow.add_node("write_tools", ToolNode(tools))
        workflow.add_edge("write_tools", "agent")

    workflow.set_entry_point("memory")
    workflow.add_edge("memory", "agent")
    
    workflow.add_conditional_edges("agent", should_continue, {
        "read_tools": "read_tools" if tools else END,
        "write_tools": "write_tools" if tools else END,
        "end": END
    })

    # Compilazione
    app = workflow.compile(
        checkpointer=checkpointer,
        interrupt_before=["write_tools"] if write_tools else None
    )

    return {
        "name": agent_name,
        "graph": app,
        "rate_limiter": InMemoryRateLimiter(rate_limit_min, rate_limit_hour),
        "system_prompt_builder": system_prompt_builder
    }
