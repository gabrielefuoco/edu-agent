import asyncio
from aiogram import Router, F
from aiogram.types import CallbackQuery
from langchain_core.messages import ToolMessage
from bot.main_registry import AGENT_REGISTRY, _processing_locks
from database.connection import get_group_config
from utils.helpers import invoke_with_backoff, send_split_message
from utils.logger import db_log

router = Router()

async def _resume_graph(callback: CallbackQuery, action_name: str, prefix_title: str, pre_resume_hook=None):
    topic_id = callback.message.message_thread_id
    user_id = str(callback.from_user.id)
    thread_key = f"{user_id}_{topic_id}"
    agent_config = AGENT_REGISTRY.get(topic_id, AGENT_REGISTRY[None])
    
    group_config = await get_group_config(callback.message.chat.id)
    owner_id = group_config.get("owner_id", user_id) if group_config else user_id
    
    config = {
        "configurable": {
            "thread_id": thread_key,
            "user_id": owner_id,
            "bot": callback.message.bot,
            "chat_id": callback.message.chat.id
        }
    }
    
    if thread_key not in _processing_locks:
        _processing_locks[thread_key] = asyncio.Lock()
        
    async with _processing_locks[thread_key]:
        try:
            await db_log("INFO", "agent", f"Utente {user_id} ha {action_name} l'esecuzione dei tool.")
            if pre_resume_hook:
                await pre_resume_hook(agent_config, config)
                
            await callback.message.edit_text(f"⏳ <i>{action_name.capitalize()} in corso...</i>", parse_mode="HTML")
            
            result = await invoke_with_backoff(
                agent_config["graph"],
                None,
                config,
                callback.message
            )
            state = await agent_config["graph"].aget_state(config)
            if not (state.next and "write_tools" in state.next):
                final_msg = result["messages"][-1]
                await send_split_message(callback.message, f"{prefix_title}\n\n{final_msg.content}", parse_mode="HTML_from_Markdown")
        except Exception as e:
            await callback.message.edit_text(f"❌ Errore durante l'operazione: {e}")
            
    if thread_key in _processing_locks and not _processing_locks[thread_key].locked():
        _processing_locks.pop(thread_key, None)

@router.callback_query(F.data == "confirm_tools")
async def confirm_tools(callback: CallbackQuery):
    await callback.answer("⏳ Esecuzione in corso...")
    await _resume_graph(callback, action_name="CONFERMATO", prefix_title="✅ **Eseguito**")

@router.callback_query(F.data == "cancel_tools")
async def cancel_tools(callback: CallbackQuery):
    await callback.answer("Annullato")
    
    async def inject_cancellation(agent_config, config):
        state = await agent_config["graph"].aget_state(config)
        last_msg = state.values["messages"][-1]
        if hasattr(last_msg, 'tool_calls') and last_msg.tool_calls:
            tool_messages = [
                ToolMessage(
                    tool_call_id=tc["id"],
                    name=tc["name"],
                    content="L'utente ha annullato l'operazione."
                ) for tc in last_msg.tool_calls
            ]
            await agent_config["graph"].aupdate_state(config, {"messages": tool_messages}, as_node="write_tools")
            
    await _resume_graph(callback, action_name="ANNULLATO", prefix_title="❌ **Azione Annullata**", pre_resume_hook=inject_cancellation)
