# Other companies' code and services

Checked on 31 December 2026 against the code, and by `client/e2e/consent-and-privacy.spec.ts`, which fails when
a page contacts another company before the visitor agrees.

## Contacted by the visitor's browser

| Service | Used for | Receives | Loaded |
|---|---|---|---|
| OpenFreeMap (`tiles.openfreemap.org`) | Map pictures | IP address, area viewed | After "Show the map" or "Accept all" |
| Google Maps (only with `VITE_GOOGLE_MAPS_API_KEY`) | Map, instead of OpenFreeMap | The same; may set cookies | After the same consent |
| Google Identity Services (only with `GOOGLE_CLIENT_ID`) | Sign in with Google | IP address, the Google account chosen; may set cookies | After "Use Google sign-in" or "Accept all" |
| Razorpay Checkout (only with `PAYMENT_GATEWAY=razorpay`) | Card and UPI payments | Payment details, name, email, phone | Only when the customer presses Pay |
| The browser's own push service | Alerts | An encrypted message | Only after the bell is switched on |

There is no advertising, analytics or social media script. Fonts and the number plate reader are served from this
site; Google Fonts was removed because it received every visitor's IP address.

## Contacted by the server

| Service | Receives |
|---|---|
| Address search and road routes (`backend/api/location_service.py`) | The text searched for or the two points of a route. No name, account or visitor IP address. |
| Google (sign-in keys), Razorpay (orders, refunds) | What the sign-in or payment needs |
| Sentry (only with `SENTRY_DSN`) | Server errors, with visitors' data removed |

## When you add something new
1. Can the server fetch it, or this site host it? Then no consent is needed.
2. If the browser must contact another company and the page works without it, add it to `client/src/consent.ts`, the banner and the Cookie Policy.
3. Add its address to `SECURE_CSP` in `backend/config/settings.py`; the browser blocks it otherwise.
4. Add it to this page and to the Privacy Policy.
