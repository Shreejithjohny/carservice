# Load test

`heaviest-endpoints.js` opens the three heaviest lists the way real users do (one round a second each):

| Request | Who | Budget (95% of answers within) |
|---|---|---|
| `GET /api/service-center/bookings/` | admin | 800 ms |
| `GET /api/bookings/` | customer | 400 ms |
| `GET /api/invoices/` | customer | 400 ms |

Fewer than 1% of requests may fail. k6 ends with an error when a budget is missed.

**Never run it against the live site.** Use your own computer or a staging copy. The script refuses any other
address unless you add `-e STAGING=yes`.

1. Install k6: https://grafana.com/docs/k6/latest/set-up/install-k6/
2. Start the backend the way production runs it: `DEBUG=False`, PostgreSQL, gunicorn (`docs/DEPLOY.md`, option C). The development server and SQLite give other numbers.
3. Run it with accounts of that copy:

```bash
k6 run -e PASSWORD='the-test-password' -e ADMIN=admin@example.com -e CUSTOMERS=a@example.com,b@example.com load/heaviest-endpoints.js
```

Use at least 10 customers (at most 29: sign-in allows 30 tries a minute). Each account may send 600 requests a
minute, so too few accounts end in `429` answers. Other settings: `BASE_URL`, `VUS` (default 30), `HOLD` (default `40s`).

## Last result

31 December 2026: 30 users at once, 1,041 accounts, 3,000 bookings, 2,322 invoices, PostgreSQL, 2 gunicorn processes
with 4 threads. The server, the database and k6 shared one 4-core machine.

| Request | Typical (median) | 95% within | Slowest | Errors |
|---|---|---|---|---|
| Staff booking list (790 bookings, 2 MB before compression) | 329 ms | 586 ms | 691 ms | 0 |
| Customer's bookings | 145 ms | 352 ms | 496 ms | 0 |
| Customer's invoices | 126 ms | 301 ms | 445 ms | 0 |

About 34 requests a second. A small hosting plan with less than one CPU core will be slower: measure there too.
The staff list is the one that grows with the business, because it returns every open booking.
