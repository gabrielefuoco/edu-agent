import pytest
from mongomock_motor import AsyncMongoMockClient
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import AIMessage
import os

# --- Setup Global Env Vars for Imports ---
os.environ["GROQ_API_KEY"] = "mock_key"
os.environ["OPENROUTER_API_KEY"] = "mock_key"
os.environ["MONGODB_URI"] = "mongodb://localhost"
os.environ["TELEGRAM_BOT_TOKEN"] = "123:abc"

# --- Mock Telegram Objects ---

class FakeUser:
    def __init__(self, user_id=12345):
        self.id = user_id
        self.first_name = "UserTest"

class FakeChat:
    def __init__(self, chat_id=12345, type="supergroup"):
        self.id = chat_id
        self.type = type

class FakeBot:
    def __init__(self):
        self.sent_messages = []
        self.sent_documents = []
        
    async def send_message(self, chat_id, text, **kwargs):
        self.sent_messages.append({"chat_id": chat_id, "text": text, "kwargs": kwargs})
        return FakeMessage(text=text, user_id=chat_id)
        
    async def send_chat_action(self, *args, **kwargs):
        pass

    async def send_document(self, chat_id, document, caption=None, **kwargs):
        self.sent_documents.append({"chat_id": chat_id, "document": document, "caption": caption, "kwargs": kwargs})
        return FakeMessage(text=caption or "", user_id=chat_id)

    async def create_forum_topic(self, chat_id, name):
        class FakeTopic:
            def __init__(self, name):
                self.message_thread_id = 101 if "Segreteria" in name else 202
                self.name = name
        return FakeTopic(name)

    async def edit_forum_topic(self, chat_id, message_thread_id, name):
        pass

    async def set_chat_title(self, chat_id, title):
        pass

    async def set_chat_photo(self, chat_id, photo):
        pass

    async def get_file(self, file_id):
        class FakeFile:
            file_path = "mock_file.ogg"
        return FakeFile()

    async def download_file(self, file_path, destination):
        with open(destination, "wb") as f:
            f.write(b"MOCK_AUDIO_DATA")

class FakeVoice:
    def __init__(self, file_id="voice_123"):
        self.file_id = file_id

class FakeMessage:
    def __init__(self, text="", message_thread_id=None, user_id=12345, voice=None):
        self.text = text
        self.message_thread_id = message_thread_id
        self.from_user = FakeUser(user_id)
        self.chat = FakeChat(user_id)
        self.voice = voice
        self.bot = FakeBot()
        self.replies = []
        self.message_id = 999
        
    async def reply(self, text, **kwargs):
        self.replies.append({"text": text, "kwargs": kwargs})
        return self
        
    async def answer(self, text, **kwargs):
        self.replies.append({"text": text, "kwargs": kwargs})
        return self
        
    async def edit_text(self, text, **kwargs):
        self.replies.append({"text": text, "kwargs": kwargs})
        return self

    async def answer_document(self, document, caption=None, **kwargs):
        self.replies.append({"document": document, "caption": caption, "kwargs": kwargs})
        return self

class FakeCallbackQuery:
    def __init__(self, data, message: FakeMessage, user_id=None):
        self.data = data
        self.from_user = FakeUser(user_id) if user_id else message.from_user
        self.message = message
        
    async def answer(self, text=None):
        pass

@pytest.fixture
def fake_msg_factory():
    def _create_message(text="", thread_id=None, user_id=12345, voice=None):
        return FakeMessage(text=text, message_thread_id=thread_id, user_id=user_id, voice=voice)
    return _create_message

# --- Mock Database & Checkpointer ---

@pytest.fixture(autouse=True)
def mock_db(monkeypatch):
    mock_client = AsyncMongoMockClient()
    monkeypatch.setattr("database.connection.client", mock_client)
    return mock_client

@pytest.fixture(autouse=True)
def mock_checkpointer(monkeypatch):
    async def mock_get_checkpointer():
        return MemorySaver()
    monkeypatch.setattr("database.connection.get_checkpointer", mock_get_checkpointer)

@pytest.fixture(autouse=True)
def mock_group_config(monkeypatch):
    async def mock_get_group_config(group_id):
        return {
            "group_id": group_id,
            "segreteria_id": None,
            "diario_id": 200,
            "owner_id": "12345"
        }
    monkeypatch.setattr("bot.handlers.router.get_group_config", mock_get_group_config)
    monkeypatch.setattr("bot.handlers.callbacks.get_group_config", mock_get_group_config)

# --- Mock LLM ---

from tests.mock_llm_state import responses, set_next_llm_response

class MockChatModel:
    def __init__(self, *args, **kwargs):
        pass

    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages, *args, **kwargs):
        if responses:
            return responses.pop(0)
        return AIMessage(content="Mock response")

@pytest.fixture(autouse=True)
def mock_llm(monkeypatch):
    monkeypatch.setattr("agents.factory.ChatOpenAI", MockChatModel)
    monkeypatch.setattr("services.ai_service.ChatOpenAI", MockChatModel)
    responses.clear()

@pytest.fixture(autouse=True)
def mock_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test_key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test_key")
    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")

# --- Agent Conversation Driver Harness ---

from bot.handlers.router import route_message
from bot.handlers.callbacks import confirm_tools, cancel_tools

class AgentConversationDriver:
    """Fluent driver for simulating and asserting multi-turn agent conversations."""
    def __init__(self, factory):
        self.factory = factory
        self.last_msg = None

    def user_sends(self, text: str = "", thread_id: int = None, user_id: int = 12345, voice=None):
        self.last_msg = self.factory(text=text, thread_id=thread_id, user_id=user_id, voice=voice)
        return self

    def llm_will_call_tool(self, tool_name: str, args: dict):
        tc = {"name": tool_name, "args": args, "id": f"call_{tool_name}", "type": "tool_call"}
        set_next_llm_response(AIMessage(content="", tool_calls=[tc]))
        return self

    def llm_will_reply(self, content: str):
        set_next_llm_response(AIMessage(content=content))
        return self

    async def execute_message(self):
        await route_message(self.last_msg)
        return self.last_msg

    async def user_clicks_confirm(self, user_id=None):
        cb = FakeCallbackQuery("confirm_tools", message=self.last_msg, user_id=user_id)
        await confirm_tools(cb)
        return self.last_msg

    async def user_clicks_cancel(self, user_id=None):
        cb = FakeCallbackQuery("cancel_tools", message=self.last_msg, user_id=user_id)
        await cancel_tools(cb)
        return self.last_msg

@pytest.fixture
def driver(fake_msg_factory):
    return AgentConversationDriver(fake_msg_factory)

