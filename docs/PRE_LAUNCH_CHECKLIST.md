# Five minutes before every launch

Do this on the staging copy first, then repeat step 3 on the live site right after the deploy.
Stop and fix if any box can't be ticked.

## 1. Secrets (1 minute)
- [ ] `git ls-files | grep -iE '\.env$|\.pem$|\.key$|sqlite3'` prints nothing.
- [ ] `SECRET_KEY`, the database password, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` on the live server differ from staging and from your computer.
- [ ] Any key that was ever in a chat, screenshot or commit has been replaced at its provider. A new `SECRET_KEY` signs everybody out and makes the QR codes on old invoices and the links in old reminders invalid.
- [ ] `ADMIN_PASSWORD` is removed from the server settings after the first start, and no demo account can sign in.

## 2. Staging (2 minutes)
- [ ] The CI check is green on the exact commit you are deploying.
- [ ] A database backup from today exists (`docs/BACKUP.md`). Migration `0031` deletes three unused profile columns and can't be undone without it.
- [ ] Staging runs with `DEBUG=False`, PostgreSQL and Razorpay **test** keys. `/health` answers 200.
- [ ] In a private window: sign up, add a car, book, cancel. The total with GST on the booking page equals the one on the Track page.
- [ ] Open `/admin` as that customer: you land on the admin sign-in page.

## 3. DevTools, Network tab (2 minutes)
Open DevTools (F12) > **Network**, tick **Preserve log**, use a private window.
- [ ] Before you answer the cookie banner, every request goes to your own domain. Sort by **Domain** to see it.
- [ ] Sign in as a customer and click `login`, `bookings`, `invoices` and `me`. In **Response**, press Ctrl+F: no `password`, no `is_superuser`, no email or phone number of another customer, and no staff email.
- [ ] `login` > **Headers**: `doorstep_refresh` is set with `HttpOnly`, `Secure` and `SameSite`. In **Application > Local storage** there is no token.
- [ ] Right-click `bookings` > **Copy as cURL**, delete the `authorization` line, run it: the answer is 401. With another customer's booking number in the address it is 404.
- [ ] The page's response headers include `content-security-policy` and `strict-transport-security`. **Console** shows no errors.
- [ ] Open a wrong address such as `/api/bookings/999999/`: a short message, no Python error page.

Something wrong after the deploy? Roll back in the host's dashboard first, then look for the cause.
