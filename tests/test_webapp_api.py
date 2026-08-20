import hmac
import hashlib
import json
import urllib.parse
import pytest
from aiohttp import web
from bot.main import validate_telegram_data, api_get_sessions, api_update_session
from database.connection import get_collection

def create_valid_init_data(user_dict, bot_token):
    user_str = json.dumps(user_dict, separators=(',', ':'))
    data = {
        'auth_date': '1700000000',
        'query_id': 'AAHdF6IQAAAAAN0XohC12345',
        'user': user_str
    }
    data_check_string = '\n'.join([f"{k}={v}" for k, v in sorted(data.items())])
    secret_key = hmac.new("WebAppData".encode(), bot_token.encode(), hashlib.sha256).digest()
    data['hash'] = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(data)

def test_validate_telegram_data():
    token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
    user = {"id": 99999, "first_name": "Test", "username": "testuser"}
    init_data = create_valid_init_data(user, token)
    
    validated = validate_telegram_data(init_data, token)
    assert validated is not None
    assert validated["id"] == 99999
    assert validated["first_name"] == "Test"
    
    # Invalid token or tampered
    invalid = validate_telegram_data(init_data, "wrong_token")
    assert invalid is None

@pytest.mark.asyncio
async def test_api_get_and_update_sessions(mock_db, monkeypatch):
    token = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    user = {"id": 55555, "first_name": "Educatore"}
    init_data = create_valid_init_data(user, token)
    
    # Inseriamo un record di sessione nel mock_db
    col = await get_collection("diario_sessioni", uid="55555")
    insert_res = await col.insert_one({
        "data": "2026-08-20",
        "ore_svolte": 2.0,
        "utente_id": "Mario Rossi",
        "luogo": "Sede",
        "testo_riassunto": "Compiti e lettura"
    })
    session_id = str(insert_res.inserted_id)
    
    # Test GET /api/sessions
    request_get = type("FakeRequest", (), {
        "headers": {"X-Telegram-Init-Data": init_data}
    })()
    
    response_get = await api_get_sessions(request_get)
    assert response_get.status == 200
    res_json = json.loads(response_get.text)
    assert len(res_json["sessions"]) == 1
    assert res_json["sessions"][0]["utente_id"] == "Mario Rossi"
    assert res_json["sessions"][0]["data"] == "2026-08-20"
    
    # Test POST /api/sessions/{id}
    async def fake_json(self=None):
        return {
            "Giorno": "2026-08-21",
            "Ore": 3.0,
            "Attività svolte": "Matematica avanzata"
        }
        
    request_post = type("FakeRequest", (), {
        "headers": {"X-Telegram-Init-Data": init_data},
        "match_info": {"id": session_id},
        "json": fake_json
    })()
    
    response_post = await api_update_session(request_post)
    assert response_post.status == 200
    
    # Verifica che il DB sia aggiornato
    updated_doc = await col.find_one({"_id": insert_res.inserted_id})
    assert updated_doc["data"] == "2026-08-21"
    assert updated_doc["ore_svolte"] == 3.0
    assert updated_doc["testo_riassunto"] == "Matematica avanzata"
