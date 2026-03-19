import asyncio
from src.core.database import get_db_session
from src.modules.model_registry.repository import ModelRepository

async def main():
    try:
        async for session in get_db_session():
            repo = ModelRepository(session)
            models = await repo.list_all()
            print(f"Success, found {len(models)} models")
            break
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
