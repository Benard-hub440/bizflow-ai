# Deployment context

- `app:8000` runs the existing Flask application under Gunicorn on the private Compose network.
- `mysql` runs MySQL 8.4 and initializes an empty persistent volume with the repository's existing `schema.sql`.
- `chroma_data` and `uploads_data` are named persistent volumes mounted into the app container.
- `cloudflared` runs a remotely managed Cloudflare Tunnel using `CLOUDFLARE_TUNNEL_TOKEN`; tunnel hostname routes point to `http://app:8000`.
- There are no published Compose ports. Separate Cloudflare hostnames allow dashboard Access policy and public Twilio webhook routing to be managed independently.
- Twilio signatures remain validated against `TWILIO_WEBHOOK_URL`; the app does not trust forwarded host or scheme headers.
- Required production configuration is documented in `.env.production.example` and `.env.production` is excluded from Git.
