import { useEffect } from "react";
import { useLocation } from "react-router-dom";

const TITLES: [prefix: string, title: string][] = [
  ["/login", "Sign in"], ["/register", "Create account"], ["/forgot-password", "Reset password"], ["/verify", "Invoice check"],
  ["/unsubscribe", "Service reminders"], ["/privacy", "Privacy Policy"], ["/terms", "Terms of Service"],
  ["/refunds", "Refunds and cancellation"], ["/cookies", "Cookie Policy"], ["/contact", "Contact"],
  ["/app/vehicles", "My vehicles"], ["/app/book", "Book a service"], ["/app/track", "Track a booking"], ["/app/history", "Service history"],
  ["/app/estimate", "Cost estimate"], ["/app/health", "Car health"], ["/app/approvals", "Repair approvals"],
  ["/app/notifications", "Notifications"], ["/app/invoices", "Invoices"], ["/app/account", "Account and privacy"], ["/app", "Home"],
  ["/admin/catalog", "Car catalog"], ["/admin/analytics", "Analytics"], ["/admin/staff", "Staff"], ["/admin/bookings", "Bookings"],
  ["/admin/invoices", "Invoices"], ["/admin", "Admin overview"], ["/driver", "Pickup jobs"], ["/mechanic", "Service jobs"],
];

/** Names each page in the browser tab, and tells screen readers that a new page has opened. */
export function PageTitle() {
  const { pathname } = useLocation();
  const name = TITLES.find(([prefix]) => pathname === prefix || pathname.startsWith(`${prefix}/`))?.[1];
  const title = name ? `${name} | DoorStep` : "DoorStep: car service at your doorstep";

  useEffect(() => {
    document.title = title;
  }, [title]);

  return <p role="status" className="sr-only">{title}</p>;
}
