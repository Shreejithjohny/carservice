# Where the service prices come from

A package has its own price for every car model. The starting prices are in
`backend/api/service_prices.csv`; the site reads them once and keeps them in the database. Change them
at `/django-admin/` → **Service prices**. A price you changed is never overwritten. A price you delete
comes back at the next start while `LOAD_SAMPLE_DATA` is on.

All prices are in rupees before 18% GST, collected in December 2026. They are market prices for
independent workshops, usually well below an authorised dealer. **Your workshop has to confirm them before
real customers pay them.**

## Sources

- **GoMechanic** (gomechanic.in) publishes package prices per car or brand. Used directly for Swift, Baleno, Creta,
  City, Nexon, Seltos, Innova Crysta, Fortuner, Mercedes-Benz (taken for the C-Class), Volvo and Jaguar.
- **servicecost.in** gives a price range per model at independent workshops. It says itself that these
  are estimates, not quotes.

## How each package is priced

| Package | Price |
|---|---|
| Oil Change, General Service, Engine Service | GoMechanic's basic, standard and comprehensive service. For a model it has no page for: the price of a similar car, scaled by how the two models' basic service compares on servicecost.in. For BMW and Audi GoMechanic gives only the basic price; the other two follow Mercedes-Benz's steps. |
| AC Service | GoMechanic's regular AC service for that car or the similar one |
| Brake Service | GoMechanic's starting price for brake maintenance, without new pads. ₹3,649 for luxury cars is its Volvo price. |
| Battery Service | Middle of servicecost.in's range for the model, new 12V battery included. Luxury cars, and any model above it: ₹15,999, the middle of its ₹10,000 to ₹22,000 range for BMW and Mercedes-Benz. |
| Tyre Service | Within servicecost.in's ₹650 to ₹1,500 for alignment and balancing, by size of car |
| Full Inspection | GoMechanic's used-car inspection, ₹899 to ₹1,299 |

The last column of the file names the source or the similar car for the three main services.

Weak spots, worth checking first: Land Rover (GoMechanic's prices there looked too low, so Mercedes-Benz
GLE prices are scaled instead), Kia Sonet and Carens (scaled from a low Seltos price), and electric cars (scaled from
the petrol Nexon).

## Cars without a price

A model you add later costs the average of its brand until you give it prices. A brand without any
prices uses the package's general price (**Service types** in the admin).

Existing bookings keep the price they were made at.
