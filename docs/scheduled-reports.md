# Scheduled weekly email and PDF reports

## PDF report

**Download PDF** on the Weekly report page (and **PDF · all batches** on Compare weeks) produces a branded A4 report for one Monday–Sunday week:

- headline measures with week-over-week arrows and words;
- the sentiment split;
- what changed by topic, with the most improved and most deteriorated topic;
- AI insights, only when the week's insights are ready. Otherwise the PDF is **statistics-only** and says so;
- open urgent reviews in their original language;
- aspects, platforms and languages.

Tamil text is shaped correctly: fpdf2 with HarfBuzz shaping, using the embedded **Noto Sans** and **Noto Sans Tamil** fonts (SIL Open Font License, see `backend/app/assets/fonts/OFL.txt`). Every page carries the generation time in India time, demo or live mode, and "Page X of Y".

- **Download:** `GET /api/v1/analyses/{id}/report/pdf?week_start=` for one batch, or `GET /api/v1/reports/pdf?week_start=` for the deduplicated workspace.
- **Authorization:** the same workspace session as everything else.
- **Response headers:** `Content-Disposition: attachment; filename="Unar-Weekly-Report-YYYY-MM-DD.pdf"`, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`.
- **No model calls:** building a PDF never calls a model.

## Weekly email

Every Monday at **09:00 India time**, Unar can email a summary of the **previous completed Monday–Sunday week** to one verified address, optionally with the PDF attached.

### Off by default, twice

Nothing is sent unless both of these are true:

1. **The operator enabled email on the server:**
   - `UNAR_EMAIL_PROVIDER` is `capture` or `smtp` (default `disabled`);
   - and for automatic Monday sends, `UNAR_SCHEDULED_EMAIL_ENABLED=true` (default `false`).
2. **The workspace turned its schedule on.** It starts off, and can only be turned on after the recipient is verified.

Settings → **Weekly email report** shows exactly which of these is blocking sending.

### Not an email relay

- **One recipient, verified first.**
  - Entering an address sends a **six-digit code** to it, valid for 15 minutes. Reports go there only after the code is entered.
  - Codes are stored hashed and compared in constant time. Five wrong codes lock the code.
  - Changing or removing the recipient turns the schedule off, and cancels queued sends to the old address.
- **Strict addresses.** A single plain ASCII address of at most 254 characters. Display names, lists, CR/LF and other header-injection attempts are rejected. Every header is checked again when the message is built.
- **Fixed content.** Messages contain Unar's own text and the workspace's own report. Nothing a user types is copied into an email.
- **Rate limits** (configurable):
  - 3 verification codes per workspace per hour;
  - 5 manual sends per workspace per day;
  - 10 messages per address per day across all workspaces.
- **Demo data is never emailed automatically.** A scheduled week containing only demo data is recorded as *Skipped (demo data)*.

### Delivery guarantees

- **Queued once:** each scheduled send is keyed `scheduled:<week>`, unique per schedule. Several workers, or a repeated tick, cannot queue it twice. Manual sends accept an `Idempotency-Key`.
- **Delivery claim:** a delivery is claimed with a fenced lease.
- **Retries:** temporary failures (timeouts, connection errors, SMTP 4xx) retry after 1, 5 and 25 minutes, up to 4 attempts. Permanent failures (authentication, rejected recipient, SMTP 5xx) stop at once.
- **No duplicates:** if a worker dies after handing the message to the server but before recording it, the outcome is **unknown**. It is marked so and **not resent automatically**: a duplicate report is worse than a missing one, which can be sent again by hand.
- **No data:** a week with no reviews is recorded as *No reviews that week* and nothing is sent.
- **History:** the last 20 deliveries are shown with short status words. Errors are stored as **codes only** (`auth_failed`, `timeout`, `connection_failed` and so on), never server responses or credentials.

### Preview without sending

**Preview email** renders the exact email for the last completed week in a sandboxed frame (no scripts, no same-origin access). `GET /api/v1/schedule/preview` returns `{subject, html, text}`.

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `UNAR_EMAIL_PROVIDER` | `disabled` | `disabled`, `capture` (write `.eml` files to `UNAR_EMAIL_CAPTURE_DIR`, never sent) or `smtp` |
| `UNAR_EMAIL_FROM` | — | Sender address (required for capture and smtp) |
| `UNAR_EMAIL_CAPTURE_DIR` | `.runs/mail` (git-ignored); `/data/mail` in Docker Compose | Where the capture provider writes messages. Must be writable by the application user, or capture is reported as not ready |
| `UNAR_SMTP_HOST` / `UNAR_SMTP_PORT` | — / `587` | SMTP server |
| `UNAR_SMTP_USERNAME` / `UNAR_SMTP_PASSWORD` | — | SMTP login (secret; server-side only) |
| `UNAR_SMTP_SECURITY` | `starttls` | `starttls` (587) or `ssl` (465) |
| `UNAR_SMTP_TIMEOUT_SECONDS` | `15` | Connection timeout |
| `UNAR_SCHEDULED_EMAIL_ENABLED` | `false` | Allow automatic Monday sends |
| `UNAR_EMAIL_VERIFICATION_PER_HOUR` | `3` | Verification codes per workspace per hour |
| `UNAR_EMAIL_MANUAL_PER_DAY` | `5` | Manual sends per workspace per day |
| `UNAR_EMAIL_RECIPIENT_PER_DAY` | `10` | Messages per address per day, all workspaces |
| `UNAR_PUBLIC_APP_URL` | `UNAR_FRONTEND_ORIGIN` | Base URL for links in emails |

**Credentials:** put SMTP credentials in `backend/.env` or the deployment's secret store, never in code or the frontend. Misconfiguration is reported by setting name only.

**Trying it locally:** set `UNAR_EMAIL_PROVIDER=capture` and `UNAR_EMAIL_FROM=reports@example.test`. Verification codes and reports are then written to `.runs/mail/` as `.eml` and `.html` files, and nothing leaves the machine.

### With Docker Compose

Compose forwards every email setting above to the two containers that send mail, `api` (preview, verification codes, **Send now**) and `worker` (automatic Monday sends), and to no other container. SMTP credentials never reach `migrate`, the web container or any image. Both containers share the `unar-mail` volume at `/data/mail`, owned by the image's non-root user.

**1. Capture mode (nothing leaves the machine).** In `infra/.env`:

```dotenv
UNAR_EMAIL_PROVIDER=capture
UNAR_EMAIL_FROM=reports@example.test
```

Then `docker compose -f infra/docker-compose.yml up -d api worker` to apply the change.

**2. Preview.** Settings → **Weekly email report** → **Preview email**, or `GET /api/v1/schedule/preview`. A preview never writes or sends a message.

**3. Inspect captured messages.**

```bash
docker compose -f infra/docker-compose.yml exec api ls -l /data/mail
docker compose -f infra/docker-compose.yml exec api sh -c 'cat "$(ls -t /data/mail/*.eml | head -1)"'
docker compose -f infra/docker-compose.yml cp api:/data/mail ./captured-mail   # open the .eml/.html files locally
```

Each message is a UTF-8 `.eml` file (Tamil review text is kept as written) with an `.html` copy, and the PDF is attached when the schedule's **Attach PDF** option is on.

**4. Real SMTP.** Replace the capture settings with your server's, in `infra/.env` (git-ignored) or your secret store, never in the Compose file:

```dotenv
UNAR_EMAIL_PROVIDER=smtp
UNAR_EMAIL_FROM=reports@your-domain.example
UNAR_SMTP_HOST=smtp.your-provider.example
UNAR_SMTP_PORT=587
UNAR_SMTP_SECURITY=starttls        # or ssl with port 465
UNAR_SMTP_USERNAME=...
UNAR_SMTP_PASSWORD=...
```

**5. Automatic Monday sends.** Set `UNAR_SCHEDULED_EMAIL_ENABLED=true` (and `false` to stop them; manual sends keep working), recreate `api` and `worker`, then turn the schedule on in Settings after verifying the recipient.

**6. Check the worker is ready.** The worker logs its email state at start-up, with setting names only:

```bash
docker compose -f infra/docker-compose.yml logs worker | grep "email:"
# email: provider=capture scheduled=off ready
# email: provider=smtp scheduled=on not ready: UNAR_SMTP_HOST is not set
```

Settings → **Weekly email report** shows the same blocking reasons in the app.

### API

| Method | Path | Purpose |
|---|---|---|
| GET / PUT | `/api/v1/schedule` | Settings, blocking reasons and history / change day, time, PDF, on/off |
| POST | `/api/v1/schedule/recipient` | Send a verification code |
| POST | `/api/v1/schedule/recipient/verify` | Confirm the code |
| DELETE | `/api/v1/schedule/recipient` | Forget the recipient (turns the schedule off) |
| POST | `/api/v1/schedule/send` | Queue one report now (`Idempotency-Key` supported) |
| GET | `/api/v1/schedule/preview?week_start=` | Render without sending |

The background worker (`app/worker.py`) queues due schedules and delivers one message per loop (`services/schedules.py: process_email_once`). The tests in `backend/tests/test_email_schedule.py` use the capture provider and a stub SMTP class; no test sends real email.
