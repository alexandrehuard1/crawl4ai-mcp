# How This App Works - A Deep Dive

This document explains the Crawl4AI RAG MCP Server in complete detail so you can understand and rebuild it from scratch.

---

## Table of Contents

1. [The Big Picture](#1-the-big-picture)
2. [Understanding MCP (Model Context Protocol)](#2-understanding-mcp-model-context-protocol)
3. [The Server Entry Point](#3-the-server-entry-point)
4. [The Lifespan Pattern](#4-the-lifespan-pattern)
5. [Web Crawling System](#5-web-crawling-system)
6. [Content Processing Pipeline](#6-content-processing-pipeline)
7. [Vector Embeddings & Storage](#7-vector-embeddings--storage)
8. [RAG Query System](#8-rag-query-system)
9. [Advanced RAG Strategies](#9-advanced-rag-strategies)
10. [Knowledge Graph System](#10-knowledge-graph-system)
11. [Database Schema](#11-database-schema)
12. [Putting It All Together](#12-putting-it-all-together)

---

## 1. The Big Picture

This application is an **MCP Server** that provides AI coding assistants (like Claude, Cursor, etc.) with tools to:

1. **Crawl websites** and extract their content
2. **Store content** in a vector database for semantic search
3. **Query content** using RAG (Retrieval Augmented Generation)
4. **Detect hallucinations** in AI-generated code using a knowledge graph

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  AI Assistant   │────▶│   MCP Server     │────▶│   PostgreSQL    │
│  (Claude, etc.) │◀────│   (This App)     │◀────│   (Vector DB)   │
└─────────────────┘     └──────────────────┘     └─────────────────┘
                               │
                               ▼
                        ┌──────────────────┐
                        │     Neo4j        │
                        │ (Knowledge Graph)│
                        └──────────────────┘
```

---

## 2. Understanding MCP (Model Context Protocol)

### What is MCP?

MCP is a protocol that lets AI assistants use external tools. Think of it like a plugin system for AI.

### How MCP Works

1. **Server** exposes "tools" (functions the AI can call)
2. **Client** (AI assistant) connects to the server
3. **AI** can invoke tools and get results

### Transport Methods

The server supports two transport methods:

```python
# SSE (Server-Sent Events) - HTTP-based, good for web
await mcp.run_sse_async()

# Stdio - Standard input/output, good for local processes
await mcp.run_stdio_async()
```

### Defining Tools

Tools are defined using the `@mcp.tool()` decorator:

```python
@mcp.tool()
async def my_tool(ctx: Context, param1: str, param2: int = 5) -> str:
    """
    Description shown to the AI.

    Args:
        ctx: Server context (automatic)
        param1: Description of param1
        param2: Description of param2

    Returns:
        What the tool returns
    """
    # Tool implementation
    return json.dumps({"result": "success"})
```

The **docstring is critical** - it tells the AI what the tool does and when to use it.

---

## 3. The Server Entry Point

### File: `src/crawl4ai_mcp.py`

The main file initializes and runs the server:

```python
# Create the FastMCP server instance
mcp = FastMCP(
    "mcp-crawl4ai-rag",                    # Server name
    description="MCP server for RAG...",   # Description
    lifespan=crawl4ai_lifespan,            # Lifecycle manager
    host=os.getenv("HOST", "0.0.0.0"),     # Listen address
    port=os.getenv("PORT", "8051")         # Listen port
)

# Entry point
async def main():
    transport = os.getenv("TRANSPORT", "sse")
    if transport == 'sse':
        await mcp.run_sse_async()
    else:
        await mcp.run_stdio_async()

if __name__ == "__main__":
    asyncio.run(main())
```

### Environment Variables

```bash
HOST=0.0.0.0          # Listen on all interfaces
PORT=8051             # Port number
TRANSPORT=sse         # "sse" or "stdio"
```

---

## 4. The Lifespan Pattern

### What is Lifespan?

Lifespan manages resources that need to exist for the server's entire lifetime:
- Database connections
- Browser instances
- ML models

### The Context Dataclass

```python
@dataclass
class Crawl4AIContext:
    """Holds all shared resources"""
    crawler: AsyncWebCrawler          # Browser for crawling
    postgres_client: PostgresClient   # Database connection (legacy name)
    reranking_model: Optional[CrossEncoder] = None  # ML model
    knowledge_validator: Optional[Any] = None       # Neo4j validator
    repo_extractor: Optional[Any] = None           # Neo4j extractor
```

### The Lifespan Function

```python
@asynccontextmanager
async def crawl4ai_lifespan(server: FastMCP) -> AsyncIterator[Crawl4AIContext]:
    """
    Manages resource lifecycle.

    This is an async context manager:
    - Everything before 'yield' runs at STARTUP
    - Everything after 'yield' runs at SHUTDOWN
    """

    # === STARTUP ===

    # 1. Create browser for crawling
    browser_config = BrowserConfig(headless=True, verbose=False)
    crawler = AsyncWebCrawler(config=browser_config)
    await crawler.__aenter__()  # Start the browser

    # 2. Connect to PostgreSQL
    postgres_client = get_postgres_client()

    # 3. Load reranking model (if enabled)
    reranking_model = None
    if os.getenv("USE_RERANKING", "false") == "true":
        reranking_model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")

    # 4. Connect to Neo4j (if enabled)
    knowledge_validator = None
    repo_extractor = None
    if os.getenv("USE_KNOWLEDGE_GRAPH", "false") == "true":
        # Initialize Neo4j connections...
        pass

    try:
        # Yield context to tools - server runs here
        yield Crawl4AIContext(
            crawler=crawler,
            postgres_client=postgres_client,
            reranking_model=reranking_model,
            knowledge_validator=knowledge_validator,
            repo_extractor=repo_extractor
        )
    finally:
        # === SHUTDOWN ===
        await crawler.__aexit__(None, None, None)  # Close browser
        # Close other connections...
```

### Accessing Context in Tools

```python
@mcp.tool()
async def my_tool(ctx: Context, url: str) -> str:
    # Access shared resources through context
    crawler = ctx.request_context.lifespan_context.crawler
    postgres_client = ctx.request_context.lifespan_context.postgres_client

    # Use them...
```

---

## 5. Web Crawling System

### Crawl4AI Library

The app uses [Crawl4AI](https://crawl4ai.com) for web crawling. It:
- Uses a real browser (Playwright/Chromium)
- Handles JavaScript-rendered pages
- Converts HTML to Markdown
- Extracts links

### URL Type Detection

The server auto-detects URL types:

```python
def is_sitemap(url: str) -> bool:
    """Check if URL is a sitemap"""
    return url.endswith('sitemap.xml') or 'sitemap' in urlparse(url).path

def is_txt(url: str) -> bool:
    """Check if URL is a text file"""
    return url.endswith('.txt')
```

### Three Crawling Strategies

#### 1. Single Page Crawl
```python
async def crawl_single_page(ctx: Context, url: str) -> str:
    crawler = ctx.request_context.lifespan_context.crawler

    # Configure: bypass cache, don't stream
    run_config = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, stream=False)

    # Crawl and get result
    result = await crawler.arun(url=url, config=run_config)

    if result.success:
        markdown = result.markdown  # The page content
        links = result.links        # Discovered links
```

#### 2. Sitemap Crawl
```python
def parse_sitemap(sitemap_url: str) -> List[str]:
    """Parse sitemap XML and extract URLs"""
    resp = requests.get(sitemap_url)
    tree = ElementTree.fromstring(resp.content)
    # Find all <loc> elements (standard sitemap format)
    return [loc.text for loc in tree.findall('.//{*}loc')]

# Then batch crawl all URLs
async def crawl_batch(crawler, urls, max_concurrent=10):
    dispatcher = MemoryAdaptiveDispatcher(
        memory_threshold_percent=70.0,  # Limit memory usage
        max_session_permit=max_concurrent  # Parallel browsers
    )
    results = await crawler.arun_many(urls=urls, dispatcher=dispatcher)
```

#### 3. Recursive Crawl
```python
async def crawl_recursive_internal_links(crawler, start_urls, max_depth=3):
    visited = set()
    current_urls = set(start_urls)
    all_results = []

    for depth in range(max_depth):
        # Crawl current level
        results = await crawler.arun_many(urls=list(current_urls))

        # Collect next level URLs from internal links
        next_urls = set()
        for result in results:
            visited.add(result.url)
            all_results.append(result)

            # Get internal links for next depth
            for link in result.links.get("internal", []):
                if link["href"] not in visited:
                    next_urls.add(link["href"])

        current_urls = next_urls

    return all_results
```

---

## 6. Content Processing Pipeline

### Smart Chunking

Large documents must be split into chunks for embedding. The chunking algorithm:

```python
def smart_chunk_markdown(text: str, chunk_size: int = 5000) -> List[str]:
    """Split text respecting structure"""
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size

        if end >= len(text):
            chunks.append(text[start:].strip())
            break

        chunk = text[start:end]

        # Priority 1: Break at code block boundary (```)
        code_block = chunk.rfind('```')
        if code_block > chunk_size * 0.3:  # Only if past 30%
            end = start + code_block

        # Priority 2: Break at paragraph
        elif '\n\n' in chunk:
            last_break = chunk.rfind('\n\n')
            if last_break > chunk_size * 0.3:
                end = start + last_break

        # Priority 3: Break at sentence
        elif '. ' in chunk:
            last_period = chunk.rfind('. ')
            if last_period > chunk_size * 0.3:
                end = start + last_period + 1

        chunks.append(text[start:end].strip())
        start = end

    return chunks
```

**Why these priorities?**
- Code blocks should stay together (breaking mid-code is useless)
- Paragraphs are natural semantic units
- Sentences are the smallest meaningful unit

### Metadata Extraction

```python
def extract_section_info(chunk: str) -> Dict[str, Any]:
    """Extract metadata from chunk"""
    # Find markdown headers (# Header, ## Subheader, etc.)
    headers = re.findall(r'^(#+)\s+(.+)$', chunk, re.MULTILINE)

    return {
        "headers": '; '.join([f'{h[0]} {h[1]}' for h in headers]),
        "char_count": len(chunk),
        "word_count": len(chunk.split())
    }
```

### Code Block Extraction (Agentic RAG)

When `USE_AGENTIC_RAG=true`, code blocks are extracted separately:

```python
def extract_code_blocks(markdown: str, min_length: int = 1000) -> List[Dict]:
    """Extract code blocks with surrounding context"""
    code_blocks = []

    # Find pairs of ``` markers
    # Extract code between them
    # Also capture 1000 chars before and after for context

    return [{
        'code': code_content,
        'language': detected_language,
        'context_before': text_before_code,
        'context_after': text_after_code
    }]
```

**Why extract code separately?**
- Code examples are high-value for AI assistants
- Separate table allows specialized code search
- Summaries help match queries to code

---

## 7. Vector Embeddings & Storage

### What are Embeddings?

Embeddings convert text into numbers (vectors) that capture meaning:
- Similar texts = similar vectors
- Enables semantic search (find by meaning, not keywords)

### Creating Embeddings

```python
def create_embeddings_batch(texts: List[str]) -> List[List[float]]:
    """Create embeddings for multiple texts"""
    response = openai.embeddings.create(
        model="text-embedding-3-small",  # OpenAI's model
        input=texts
    )
    # Returns list of 1536-dimensional vectors
    return [item.embedding for item in response.data]
```

**Key points:**
- Using OpenAI's `text-embedding-3-small` model
- Each embedding is 1536 floating-point numbers
- Batch processing is more efficient than one-by-one

### Contextual Embeddings (Optional)

When `USE_CONTEXTUAL_EMBEDDINGS=true`:

```python
def generate_contextual_embedding(full_document: str, chunk: str) -> str:
    """Enrich chunk with document context"""

    prompt = f"""
    <document>{full_document[:25000]}</document>
    <chunk>{chunk}</chunk>

    Give a short context to situate this chunk within the document
    for improving search retrieval.
    """

    # Call LLM to generate context
    response = openai.chat.completions.create(
        model=os.getenv("MODEL_CHOICE"),
        messages=[{"role": "user", "content": prompt}]
    )

    context = response.choices[0].message.content

    # Prepend context to chunk for embedding
    return f"{context}\n---\n{chunk}"
```

**Why contextual embeddings?**
- A chunk alone might be ambiguous
- Adding context improves retrieval accuracy
- Trade-off: slower indexing, better search

### Storing in PostgreSQL

```python
def add_documents_to_postgres(client, urls, contents, metadatas, ...):
    # 1. Delete existing records for these URLs (upsert pattern)
    client.delete("crawled_pages", {"url": urls})

    # 2. Create embeddings
    embeddings = create_embeddings_batch(contents)

    # 3. Insert new records (vector cast)
    rows = []
    for i, content in enumerate(contents):
        embedding_str = "[" + ",".join(map(str, embeddings[i])) + "]"
        rows.append((
            urls[i],
            i,
            content,
            Json(metadatas[i]),
            extract_domain(urls[i]),
            embedding_str
        ))

    client.execute_values(
        """
        INSERT INTO crawled_pages
        (url, chunk_number, content, metadata, source_id, embedding)
        VALUES %s
        """,
        rows,
        template="(%s, %s, %s, %s, %s, %s::vector)"
    )
```

---

## 8. RAG Query System

### Basic Vector Search

```python
def search_documents(client, query: str, match_count: int = 10):
    # 1. Convert query to embedding
    query_embedding = create_embedding(query)

    # 2. Vector similarity search (pgvector)
    return client.vector_search(
        table="crawled_pages",
        query_embedding=query_embedding,
        match_count=match_count
    )
```

Vector search uses **cosine similarity** with pgvector:

```sql
SELECT
    id,
    url,
    content,
    metadata,
    1 - (embedding <=> %s::vector) as similarity
FROM crawled_pages
ORDER BY embedding <=> %s::vector
LIMIT %s;
```

### Hybrid Search (Optional)

When `USE_HYBRID_SEARCH=true`, combines vector + keyword search:

```python
async def perform_rag_query(ctx, query, ...):
    # 1. Vector search (semantic)
    vector_results = search_documents(client, query, match_count * 2)

    # 2. Keyword search (exact match)
    keyword_results = client.keyword_search(
        table="crawled_pages",
        columns="content",
        search_term=query,
        limit=match_count * 2
    )

    # 3. Combine results
    # - Items in BOTH searches get boosted (1.2x similarity)
    # - Then remaining vector results
    # - Then remaining keyword results

    combined = merge_with_boost(vector_results, keyword_results)
    return combined[:match_count]
```

**Why hybrid search?**
- Vector search: finds semantically similar content
- Keyword search: finds exact terms (function names, etc.)
- Combined: best of both worlds

### Reranking (Optional)

When `USE_RERANKING=true`:

```python
def rerank_results(model, query: str, results: List[Dict]) -> List[Dict]:
    """Rerank using cross-encoder"""

    # Cross-encoder scores query-document pairs directly
    # More accurate than embedding similarity, but slower

    texts = [r["content"] for r in results]
    pairs = [[query, text] for text in texts]

    # Get relevance scores
    scores = model.predict(pairs)

    # Sort by score
    for i, result in enumerate(results):
        result["rerank_score"] = float(scores[i])

    return sorted(results, key=lambda x: x["rerank_score"], reverse=True)
```

**Why reranking?**
- Initial retrieval is fast but approximate
- Cross-encoder is more accurate (sees query+doc together)
- Applied to top N results for efficiency

---

## 9. Advanced RAG Strategies

### Strategy Comparison

| Strategy | When to Use | Trade-off |
|----------|-------------|-----------|
| Basic Vector | Fast queries, general use | May miss keyword matches |
| Hybrid Search | Technical docs, code | Slightly slower queries |
| Contextual Embeddings | Ambiguous content | Much slower indexing |
| Reranking | Precision critical | +100-200ms per query |
| Agentic RAG | Code examples needed | Slower indexing, more storage |

### Recommended Configurations

```bash
# Fast, basic RAG
USE_HYBRID_SEARCH=true
USE_CONTEXTUAL_EMBEDDINGS=false
USE_AGENTIC_RAG=false
USE_RERANKING=false

# High-quality for coding
USE_HYBRID_SEARCH=true
USE_CONTEXTUAL_EMBEDDINGS=true
USE_AGENTIC_RAG=true
USE_RERANKING=true
```

---

## 10. Knowledge Graph System

### Purpose

Detect when AI generates code that uses non-existent methods, wrong parameters, or hallucinated APIs.

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Knowledge Graph Flow                         │
└─────────────────────────────────────────────────────────────────┘

1. PARSE REPOSITORY
   GitHub Repo ──▶ Clone ──▶ Parse Python Files ──▶ Neo4j

   Extracts:
   - Classes and their methods
   - Function signatures
   - Parameter names and types

2. ANALYZE AI SCRIPT
   AI-generated .py ──▶ AST Parser ──▶ Extract:
   - Imports
   - Class instantiations
   - Method calls
   - Attribute accesses

3. VALIDATE
   Script Analysis ──▶ Compare with Neo4j ──▶ Find Mismatches

   Checks:
   - Does this method exist?
   - Are parameters correct?
   - Is this attribute real?

4. REPORT
   Validation Results ──▶ Generate Report ──▶ Return to AI
```

### Neo4j Schema

```
(:Repository {name})
    │
    ├──[:CONTAINS]──▶ (:File {path, module_name})
    │                      │
    │                      ├──[:DEFINES]──▶ (:Class {name, full_name})
    │                      │                    │
    │                      │                    ├──[:HAS_METHOD]──▶ (:Method {name, params_list, return_type})
    │                      │                    │
    │                      │                    └──[:HAS_ATTRIBUTE]──▶ (:Attribute {name, type})
    │                      │
    │                      └──[:DEFINES]──▶ (:Function {name, params_list, return_type})
```

### Repository Parsing (parse_repo_into_neo4j.py)

```python
class Neo4jCodeAnalyzer:
    def analyze_python_file(self, file_path, repo_root):
        # Parse Python file with AST
        with open(file_path) as f:
            tree = ast.parse(f.read())

        classes = []
        functions = []

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                # Extract class info
                methods = []
                attributes = []

                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        # Extract method signature
                        params = self._extract_parameters(item)
                        methods.append({
                            'name': item.name,
                            'params': params,
                            'return_type': self._get_return_type(item)
                        })

                classes.append({
                    'name': node.name,
                    'methods': methods,
                    'attributes': attributes
                })

            elif isinstance(node, ast.FunctionDef):
                # Top-level function
                functions.append({...})

        return {'classes': classes, 'functions': functions}
```

### AI Script Analysis (ai_script_analyzer.py)

```python
class AIScriptAnalyzer:
    def analyze_script(self, script_path):
        tree = ast.parse(open(script_path).read())

        result = AnalysisResult(file_path=script_path)

        # First pass: collect imports
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                # import foo
                result.imports.append(ImportInfo(
                    module=node.names[0].name,
                    is_from_import=False
                ))
            elif isinstance(node, ast.ImportFrom):
                # from foo import bar
                result.imports.append(ImportInfo(
                    module=node.module,
                    name=node.names[0].name,
                    is_from_import=True
                ))

        # Second pass: analyze usage
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute):
                    # Method call: obj.method()
                    result.method_calls.append(MethodCall(
                        object_name=node.func.value.id,
                        method_name=node.func.attr,
                        args=[...],
                        kwargs={...}
                    ))

        return result
```

### Validation (knowledge_graph_validator.py)

```python
class KnowledgeGraphValidator:
    async def validate_method_call(self, method_call, analysis):
        """Check if method exists on class"""

        class_name = method_call.object_type
        method_name = method_call.method_name

        # Query Neo4j
        query = """
        MATCH (c:Class)-[:HAS_METHOD]->(m:Method)
        WHERE c.full_name = $class_name AND m.name = $method_name
        RETURN m.params_list as params, m.return_type as return_type
        """

        result = await self.session.run(query,
            class_name=class_name,
            method_name=method_name
        )

        if not result:
            return ValidationResult(
                status=ValidationStatus.NOT_FOUND,
                message=f"Method '{method_name}' not found on class '{class_name}'"
            )

        # Also validate parameters...
        return ValidationResult(status=ValidationStatus.VALID)
```

### Reporting (hallucination_reporter.py)

```python
class HallucinationReporter:
    def generate_comprehensive_report(self, validation_result):
        return {
            'validation_summary': {
                'total_validations': ...,
                'valid_count': ...,
                'invalid_count': ...,
                'hallucination_rate': ...
            },
            'hallucinations_detected': [
                {
                    'type': 'METHOD_NOT_FOUND',
                    'location': 'line 42',
                    'description': "Method 'run_async' not found on Agent",
                    'suggestion': "Did you mean 'run'?"
                }
            ],
            'recommendations': [...]
        }
```

---

## 11. Database Schema

### PostgreSQL Tables

#### sources
```sql
CREATE TABLE sources (
    source_id TEXT PRIMARY KEY,        -- Domain name (e.g., 'docs.python.org')
    summary TEXT,                       -- LLM-generated summary
    total_word_count INTEGER,           -- Total words crawled
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
);
```

#### crawled_pages
```sql
CREATE TABLE crawled_pages (
    id BIGSERIAL PRIMARY KEY,
    url VARCHAR NOT NULL,
    chunk_number INTEGER NOT NULL,
    content TEXT NOT NULL,              -- The actual text
    metadata JSONB NOT NULL,            -- Headers, word count, etc.
    source_id TEXT REFERENCES sources,  -- Foreign key
    embedding VECTOR(1536),             -- The vector embedding!
    created_at TIMESTAMPTZ,

    UNIQUE(url, chunk_number)
);

-- Index for fast vector search
CREATE INDEX ON crawled_pages
    USING ivfflat (embedding vector_cosine_ops);
```

#### code_examples
```sql
CREATE TABLE code_examples (
    id BIGSERIAL PRIMARY KEY,
    url VARCHAR NOT NULL,
    chunk_number INTEGER NOT NULL,
    content TEXT NOT NULL,              -- The code
    summary TEXT NOT NULL,              -- LLM-generated summary
    metadata JSONB NOT NULL,
    source_id TEXT REFERENCES sources,
    embedding VECTOR(1536),
    created_at TIMESTAMPTZ,

    UNIQUE(url, chunk_number)
);
```

### Vector Search Query

```sql
SELECT
    id,
    url,
    content,
    1 - (embedding <=> %s::vector) as similarity
FROM crawled_pages
WHERE metadata @> %s
  AND (%s IS NULL OR source_id = %s)
ORDER BY embedding <=> %s::vector
LIMIT %s;
```

**Key operators:**
- `<=>`: Cosine distance (lower = more similar)
- `@>`: JSONB contains (for filtering)

---

## 12. Putting It All Together

### Complete Request Flow

```
User: "Find examples of async crawling in the docs"

1. AI calls perform_rag_query tool
   │
   ▼
2. Server receives request
   │
   ▼
3. Create embedding for query
   │ openai.embeddings.create("Find examples...")
   ▼
4. Search PostgreSQL
   │ SELECT * FROM crawled_pages
   │ ORDER BY embedding <=> query_embedding
   ▼
5. (If hybrid) Also keyword search
   │ SELECT * WHERE content ILIKE '%async%'
   ▼
6. Merge and deduplicate results
   │
   ▼
7. (If reranking) Rerank with cross-encoder
   │
   ▼
8. Return JSON results to AI
   │
   ▼
9. AI uses results to answer user
```

### Building From Scratch

To rebuild this project:

1. **Set up infrastructure**
   - PostgreSQL with pgvector extension
   - (Optional) Neo4j database

2. **Create MCP server skeleton**
   ```python
   from mcp.server.fastmcp import FastMCP
   mcp = FastMCP("my-server")
   ```

3. **Add lifespan for resources**
   ```python
   @asynccontextmanager
   async def lifespan(server):
       # Initialize connections
       yield context
       # Cleanup
   ```

4. **Implement crawling tools**
   - Use Crawl4AI for browser-based crawling
   - Implement chunking logic
   - Store with embeddings

5. **Implement query tools**
   - Vector search function
   - (Optional) Hybrid search
   - (Optional) Reranking

6. **Add knowledge graph (optional)**
   - Parse repos with AST
   - Store in Neo4j
   - Validate AI code

### Key Libraries

| Library | Purpose |
|---------|---------|
| `mcp` | MCP server framework |
| `crawl4ai` | Web crawling with browser |
| `psycopg2-binary` | PostgreSQL database client |
| `openai` | Embeddings API |
| `sentence-transformers` | Reranking model |
| `neo4j` | Knowledge graph database |

---

## Summary

This application demonstrates a complete RAG pipeline:

1. **Ingest**: Crawl websites → Chunk text → Create embeddings → Store
2. **Query**: Embed query → Vector search → (Hybrid) → (Rerank) → Return
3. **Validate**: Parse AI code → Check against knowledge graph → Report

The modular design allows enabling/disabling features via environment variables, making it easy to trade off between speed and accuracy based on your needs.
