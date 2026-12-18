# Repository notes

- Keep changes small and preserve the existing Flask routes, dashboard, MySQL schema, and RAG behavior.
- Deployment runs through Docker Compose and a token-authenticated Cloudflare Tunnel. Do not publish app, MySQL, or ChromaDB ports.
- Keep production environment files and persistent application data out of Git.
- Set `TWILIO_WEBHOOK_URL` to the exact HTTPS URL registered in Twilio; do not disable signature validation.
- The dashboard requires its existing password session and CSRF protection. Cloudflare Access belongs on the dashboard hostname only.
- Run the existing Python test suite and validate Compose configuration when changing deployment files.
