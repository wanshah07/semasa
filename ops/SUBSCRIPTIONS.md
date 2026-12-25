# Langganan · subscriptions and recurring bills (9 Oct 2026)

Wan: *"can review my email and list pending payment subscription and add to new section"* (with Wallos as the reference).

## What it is
One table, `semasa_subscriptions` (`supabase/030_subscriptions.sql`, applied to the KPI project on 9 Oct 2026), in the shape of
Wallos: vendor, name, amount in the vendor's currency (+ the ringgit the bank actually took for a foreign bill), cycle
(daily / weekly / monthly / yearly / one-time), next payment, last paid, status (active / paused / ended), auto-pay, category,
account reference, link, notes, and the Gmail thread id the fact came from.

- **Langganan tab** (`web/src/pages/SubscriptionsTab.jsx`): tiles (per month estimate in MYR, due in 30 days, overdue, this week),
  the table, add / edit / delete, and **Paid**, which steps `next_payment` one cycle on from the date that was due
  (`lib/subscriptions.js markPaid`: a bill paid late keeps its billing day; two months behind lands on the first date ahead).
- **Papan** (the home dashboard, `pages/HomeTab.jsx`) shows the next 30 days beside the chart.
- Overdue and due-soon are computed from the date every time; nothing has to be re-marked by hand.
- A foreign bill with no `amount_myr` is **not** in the monthly total and the tile says how many were left out; the page never
  invents an exchange rate.

## The first rows
Entered on 9 Oct 2026 from a review of the mailbox, straight into the database. This repo is public: a bill, an account number, a
card or a plate is never written here.

## Not done, said plainly
- Nothing reads the mailbox automatically: the seed was a one-off review. A new bill is added by hand (or by a later sweep).
- No exchange rate: a USD/EUR bill shows its MYR only when the bank's figure is typed in.
