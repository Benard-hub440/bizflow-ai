# Production deployment

This deployment uses Docker Compose for the Flask app, MySQL and persistent local ChromaDB. `cloudflared` makes an outbound connection to Cloudflare and sends traffic to the app over the private Compose network. The Compose file publishes no host ports.

## Requirements

- An ARM64 Oracle Cloud VPS with Docker Engine and the Docker Compose plugin.
- A Cloudflare zone with a remotely managed Tunnel and two hostnames, for example `dashboard.example.com` and `whatsapp.example.com`.
- Twilio WhatsApp webhook access, a Gemini API key, and the database and dashboard secrets below.

## Configure the VPS

Make the `deployment/cloudflare-docker` branch available on the VPS, then check it out and create the production environment file:

```sh
cp .env.production.example .env.production
chmod 600 .env.production
```

Generate and set `FLASK_SECRET_KEY`, `SHOPKEEPER_PASSWORD_HASH`, database passwords, and the Cloudflare Tunnel token in `.env.production`. For example:

```sh
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
python3 -c 'from werkzeug.security import generate_password_hash; print(generate_password_hash(input("Dashboard password: ")))'
```

Use separate strong passwords for `DB_PASSWORD` and `MYSQL_ROOT_PASSWORD`. Keep `.env.production` only on the VPS; it is ignored by Git.

## Configure Cloudflare and Twilio

In the Cloudflare dashboard, create a remotely managed Tunnel and put its token in `CLOUDFLARE_TUNNEL_TOKEN`. Add two public hostname routes to the same tunnel, each with service URL `http://app:8000`:

- `dashboard.example.com`: configure a Cloudflare Access self hosted application and policy for shopkeepers. The Flask login remains enabled as a second layer.
- `whatsapp.example.com`: do not attach an interactive Access login policy. Twilio must be able to call this hostname without a browser login.

Set `TWILIO_WEBHOOK_URL` to the exact public HTTPS URL configured in Twilio, such as `https://whatsapp.example.com/whatsapp`. Leave `BYPASS_TWILIO_VALIDATION` unset or set to `0`. Signature validation uses this configured canonical URL; it does not trust incoming `Host` or forwarded headers, so the app does not enable broad proxy-header trust.

Cloudflare terminates public HTTPS and `cloudflared` forwards traffic over the private Compose network. Do not add public port mappings for the app, MySQL, or ChromaDB.

## Start and maintain

Validate the rendered Compose configuration, then build and start the services:

```sh
docker compose --env-file .env.production config
docker compose --env-file .env.production up -d --build
docker compose ps
docker compose logs -f app cloudflared
```

The MySQL container initializes a new empty database volume from `schema.sql`. That initialization runs only on the first start with an empty volume. For an existing database, take a verified backup and migrate/import it explicitly; do not remove the volume or expect the initialization script to alter existing data.

To update after backing up the database and persistent volumes:

```sh
git pull --ff-only origin deployment/cloudflare-docker
docker compose --env-file .env.production up -d --build
```

To stop services while retaining data:

```sh
docker compose --env-file .env.production down
```

The named `mysql_data`, `chroma_data`, and `uploads_data` volumes persist across container recreation. Raw uploads are stored below a business and document ID directory; ChromaDB stores the ingested chunks and vectors. Do not use `docker compose down -v` unless intentionally deleting all persistent data.

## Backups and checks

Back up MySQL with `mysqldump` and include Docker volumes `chroma_data` and `uploads_data` in the backup plan. Confirm backups by restoring them to a separate environment. Check `docker compose ps` for healthy `mysql` and `app` services and review logs after upgrades. The public webhook should return a TwiML response to a valid Twilio-signed request; unsigned requests should receive HTTP 403.
