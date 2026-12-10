# WhatsApp Business Order Assistant & RAG Pipeline

A Flask webhook for WhatsApp businesses. Twilio delivers inbound WhatsApp
messages, remote Gemini AI interprets them and generates embeddings, ChromaDB stores vector embeddings for semantic retrieval, and MySQL remains the source of truth for customers, catalogue data, conversations, orders, prices, inventory, and RAG document metadata.

## Reliable Order Flow & RAG Integration

The language model does **not** create orders directly. It returns a small,
schema-constrained decision at temperature zero. The application then requires
an unambiguous product match and validates the live product record, price, and
stock inside a MySQL transaction before an order is inserted. This prevents a
hallucinated item, stale stock, or ambiguous product name from becoming an
order. Twilio message IDs are also recorded, so a webhook retry cannot create
the same order twice.

### Retrieval-Augmented Generation (RAG) Pipeline
- **Document Upload**: Shopkeepers can upload business knowledge documents (PDF, TXT, CSV up to 10 MB) via the authenticated shopkeeper dashboard.
- **Ingestion & Chunking**: Documents are validated, text-extracted, normalized, and split into overlapping chunks with SHA-256 duplicate detection per business.
- **Embeddings & Vector Storage**: Gemini generates embeddings (`gemini-embedding-001` / `text-embedding-004`), stored persistently in ChromaDB.
- **Multi-Business Isolation**: Every vector query is strictly filtered by `business_id` to ensure absolute tenant isolation.
- **Context Injection**: Inbound WhatsApp customer questions retrieve relevant business knowledge chunks, which are injected as untrusted reference information into the Gemini prompt workflow.

## Setup

1. Create and activate a Python virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and configure MySQL credentials and `GEMINI_API_KEY`.
3. Initialize the database with `mysql -u root -p < schema.sql`. Apply later migrations with `mysql -u root -p < migrations/002_add_rag_tables.sql`.
4. Add a business and products to MySQL. `businesses.whatsapp_number` must match Twilio's `To` number exactly (`whatsapp:+...`).
5. Run the service with `python app.py` (or `python run_app.py`), then configure Twilio's inbound WhatsApp webhook as `POST https://your-public-url/whatsapp`.

## Testing

Run the test suite with:
```bash
python -m unittest discover -s tests -v
```

## Main Files

- `app.py` — webhook, deterministic order gate, RAG retrieval integration, and TwiML replies.
- `utils/knowledge.py` — MySQL operations for knowledge documents and chunks.
- `utils/rag.py` — Document text extraction, chunking, Gemini embeddings, and ChromaDB vector retrieval.
- `utils/prompts.py` — Business-aware AI contract, catalogue context, and retrieved knowledge context formatting.
- `utils/ai.py` — Remote Gemini API inference and safe fallback.
- `utils/orders.py` — Transactional price/stock check and order creation.
- `schema.sql` — Required MySQL schema including RAG tables.
- `migrations/002_add_rag_tables.sql` — Incremental RAG database migration.

