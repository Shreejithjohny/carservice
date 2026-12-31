# Backups and recovery

Targets this plan aims for: lose at most **24 hours** of data, and be online again within **2 hours**.
With point-in-time recovery from the database host (paid plans), the loss shrinks to minutes.

## What needs a backup
| What | Where | How |
|---|---|---|
| Bookings, invoices, payments, accounts, profile photos | PostgreSQL | daily dump, plus the host's own backups |
| Car condition photos, repair evidence | `MEDIA_ROOT` folder | daily copy |
| Settings (`SECRET_KEY`, Razorpay, `VAPID_*`, ...) | the host's environment page | a password manager; never in Git |
| Code | Git | already there |

## Daily backup
1. Switch on your host's automatic database backups. Render's free database has none.
2. Also keep your own copy somewhere else, in case the hosting account itself is lost. Run this once a
   day (cron) on a machine that is not the web server, with `DATABASE_URL` set there:

```bash
pg_dump "$DATABASE_URL" --format=custom --no-owner --file="doorstep-$(date -u +%F).dump"
```

3. Copy the uploads folder the same day, for example:

```bash
rsync -a server:/var/data/media/ backup/media/
```

4. The files hold customers' personal data: store them encrypted, with access for one or two people.
   Keep 7 daily, 4 weekly and 6 monthly copies.
5. Get alerted when a backup fails or doesn't run. An alert nobody receives is the usual way backups are lost.

`pg_dump` must be the same major version as the server or newer (16 for the Render blueprint).

## Restore
Always restore into a **new, empty** database, never over the damaged one.

```bash
pg_restore --no-owner --exit-on-error --dbname="$NEW_DATABASE_URL" doorstep-2026-12-31.dump
```

1. Copy the media folder back to `MEDIA_ROOT`.
2. Point `DATABASE_URL` at the new database and restart. The start script applies newer migrations.
3. Open `/health`: it must show `"database": "ok"`. Sign in; check the newest bookings and invoices.
4. Compare Razorpay's dashboard with the invoices for the lost hours: a payment made after the backup
   is at Razorpay but not in the restored database.

## Which situation, which step
| What happened | What to do |
|---|---|
| A booking or vehicle was deleted by mistake | No restore needed: `/django-admin/` > Service bookings (or Vehicles) > filter "Deleted" > select > "Restore selected" |
| A bad release | Redeploy the previous version. Take a dump **before** deploying anything with a new migration. |
| Data damaged or database lost | Restore as above |
| `SECRET_KEY` leaked | Set a new one. Everyone has to sign in again. |
| Hosting account lost | New host, then `docs/DEPLOY.md`, then restore |

## Practice
Every 3 months, restore the newest dump into an empty database and time it. A backup that was never
restored is a guess.
