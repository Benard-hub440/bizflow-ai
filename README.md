# WhatsApp Business Order Assistant

A Flask webhook for WhatsApp businesses. Twilio delivers inbound WhatsApp
messages, Ollama interprets them, and MySQL remains the source of truth for
customers, catalogue data, conversations, orders, prices, and inventory.

## Reliable order flow

The language model does **not** create orders directly. It returns a small,
schema-constrained decision at temperature zero. The application then requires
an unambiguous product match and validates the live product record, price, and
stock inside a MySQL transaction before an order is inserted. This prevents a
hallucinated item, stale stock, or ambiguous product name from becoming an
order. Twilio message IDs are also recorded, so a webhook retry cannot create
the same order twice.

Each business has its own `system_prompt` column. It is included as business
requirements in the model context, while the application retains non-negotiable
rules: never invent catalogue information and never treat a question as an
order.

## Setup

1. Create and activate a Python virtual environment.
2. Install packages: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and set MySQL credentials.
4. For a fresh database, create the tables with `mysql -u root -p < schema.sql`.
   To upgrade an existing database, run
   `mysql -u root -p < migrations/001_add_low_stock_threshold.sql` instead.
5. Add a business and products to MySQL. `businesses.whatsapp_number` must
   match Twilio's `To` number exactly (normally `whatsapp:+...`).
6. Start Ollama and pull the configured model, for example:
   `ollama pull qwen2.5:1.5b`.
7. Start the service with `python app.py`, then configure Twilio's inbound
   WhatsApp webhook as `POST https://your-public-url/whatsapp`.

`GET /health` gives a minimal liveness response. The service is configured by
environment variables; secrets and database credentials are not committed.

## Main files

- `app.py` — webhook, deterministic order gate, and TwiML replies.
- `utils/prompts.py` — business-aware AI contract and catalogue context.
- `utils/ai.py` — JSON-schema Ollama request and safe fallback.
- `utils/orders.py` — transactional price/stock check and order creation.
- `schema.sql` — required MySQL schema.
