import contextvars
from aiogram import BaseMiddleware

current_user_id = contextvars.ContextVar('current_user_id', default=None)

class AuthMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        from_user = getattr(event, "from_user", None)
        if not from_user:
            return await handler(event, data)
            
        current_user_id.set(str(from_user.id))
        return await handler(event, data)
