import asyncio
import asyncpg

async def main():
    try:
        # Try connecting with the current user (which is the default on Mac Homebrew Postgres)
        import getpass
        user = getpass.getuser()
        print(f"Trying to connect as: {user}")
        conn = await asyncpg.connect(user=user, host='127.0.0.1', port=5432, database='postgres')
        
        # Create modelmesh user and database
        print("Connected! Creating modelmesh role and database...")
        try:
            await conn.execute("CREATE ROLE modelmesh WITH LOGIN PASSWORD 'password';")
            print("Created role modelmesh")
        except asyncpg.exceptions.DuplicateObjectError:
            print("Role modelmesh already exists")
            await conn.execute("ALTER ROLE modelmesh WITH LOGIN PASSWORD 'password';")

        try:
            await conn.execute("CREATE DATABASE modelmesh OWNER modelmesh;")
            print("Created database modelmesh")
        except asyncpg.exceptions.DuplicateDatabaseError:
            print("Database modelmesh already exists")
            
        await conn.close()
        print("Setup complete.")
    except Exception as e:
        print("Failed to setup DB:", type(e).__name__, str(e))

if __name__ == "__main__":
    asyncio.run(main())
