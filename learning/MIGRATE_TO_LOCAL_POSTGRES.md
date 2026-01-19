# Local PostgreSQL Setup

This guide covers setting up the local PostgreSQL + pgvector database used by this project.

---

## 1. Overview

The server stores crawled content and embeddings in a local PostgreSQL database with the pgvector extension enabled. You will configure the database, apply the schema, and set environment variables for the app.

---

## 2. Install PostgreSQL

### Option A: Docker (Recommended)

```bash
# Create a docker-compose.yml
cat > docker-compose.yml << 'EOF_DOCKER'
version: '3.8'
services:
  postgres:
    image: pgvector/pgvector:pg16
    container_name: crawl4ai_postgres
    environment:
      POSTGRES_USER: crawl4ai
      POSTGRES_PASSWORD: crawl4ai_password
      POSTGRES_DB: crawl4ai_db
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

volumes:
  postgres_data:
EOF_DOCKER

# Start the database
docker-compose up -d
```

### Option B: Native Installation

#### Ubuntu/Debian
```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
sudo systemctl enable postgresql
sudo systemctl start postgresql

sudo -u postgres psql << 'SQL_EOF'
CREATE USER crawl4ai WITH PASSWORD 'crawl4ai_password';
CREATE DATABASE crawl4ai_db OWNER crawl4ai;
GRANT ALL PRIVILEGES ON DATABASE crawl4ai_db TO crawl4ai;
SQL_EOF
```

#### macOS
```bash
brew install postgresql@16
brew services start postgresql@16

psql postgres << 'SQL_EOF'
CREATE USER crawl4ai WITH PASSWORD 'crawl4ai_password';
CREATE DATABASE crawl4ai_db OWNER crawl4ai;
GRANT ALL PRIVILEGES ON DATABASE crawl4ai_db TO crawl4ai;
SQL_EOF
```

---

## 3. Install pgvector

### Docker
The `pgvector/pgvector:pg16` image includes pgvector by default.

### Native
```bash
# Ubuntu/Debian
sudo apt install postgresql-16-pgvector

# macOS
brew install pgvector
```

Enable the extension:
```bash
psql -U crawl4ai -d crawl4ai_db -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

---

## 4. Apply the Schema

Use the schema in `crawled_pages.sql`:

```bash
psql -U crawl4ai -d crawl4ai_db -f crawled_pages.sql
```

---

## 5. Environment Variables

Add the PostgreSQL settings to your `.env`:

```bash
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=crawl4ai_db
POSTGRES_USER=crawl4ai
POSTGRES_PASSWORD=crawl4ai_password
```

---

## 6. Code Layout (for reference)

- `src/db.py` contains the PostgreSQL client and vector search helpers.
- `src/utils.py` uses `PostgresClient` for inserts and searches.
- `src/crawl4ai_mcp.py` uses `postgres_client` from the lifespan context.

Key helpers:
- `get_postgres_client()`
- `add_documents_to_postgres()`
- `add_code_examples_to_postgres()`
- `search_documents()`
- `search_code_examples()`

---

## 7. Quick Checks

```bash
# Verify connection
psql -U crawl4ai -d crawl4ai_db -c "SELECT 1;"

# Verify pgvector
psql -U crawl4ai -d crawl4ai_db -c "SELECT '[1,2,3]'::vector;"
```

---

## 8. Run the Server

```bash
uv run src/crawl4ai_mcp.py
```
