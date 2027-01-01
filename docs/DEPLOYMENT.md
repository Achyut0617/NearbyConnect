# Deploying the API

Use a staging database and a test account for the first rollout. The local
Compose credentials are for development only. No provider is required to
run the checks below.

1. Build the container with `docker build -t nearby-api src/backend`. Use
   `docker compose up --build` for a local PostgreSQL trial. PostgreSQL binds
   to the host loopback interface and the API listens on port 8000.
2. At the host, use the backend Dockerfile with build context `src/backend`.
   Supply a persistent PostgreSQL URL in `DATABASE_URL` using the
   `postgresql+psycopg` driver. Inject secrets through the host. Keep an
   encrypted database backup and verify restore on a separate instance.
3. Set `CORS_ORIGINS` to the exact web origins, separated by commas. Terminate
   HTTPS at the host. Keep authorization headers, bodies and coordinates out
   of logs. Only set the optional [provider keys](API_KEYS.md) on the backend.
4. Start one instance first. It applies [migrations](MIGRATIONS.md) before
   serving requests. Check the logs and database revision before scaling up.
   The image honors the host's `PORT` with a default of 8000.
5. Probe `GET /health` for liveness and `GET /ready` before routing traffic.
   Readiness checks the users table and returns 503 on a database error.
   External map and trend providers do not affect either probe.
6. Configure the app with the public HTTPS address in `EXPO_PUBLIC_API_URL`.
   Test sign-up, relaunch, editing interests and stopping sharing from
   a phone on mobile data. Check CORS separately in a browser.

If readiness fails, keep traffic on the previous release. Check database
connectivity and the Alembic revision. Roll back the image only when it
supports the current schema. Practice restoring the backup in isolation
before making any irreversible database changes.
