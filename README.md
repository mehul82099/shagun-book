# shagun-book

Offline ledger for family gift money (shagun). Record the gifts your family
receives at weddings and other events, the gifts you give in return, and
whether a thank-you has gone out yet. The book then answers: how much came
in at each event, what did we receive from (and give to) each person over
the years, and whose thank-you is still pending. The answer to "chacha ne
kitna diya tha, aur humne unke bete ki shaadi mein kya diya" without
depending on anyone's memory.

## The itch

Razorpay's [Fix My Itch](https://razorpay.com/m/fix-my-itch/) initiative
lists (FinTech category, itch score 73.5, verified on the live page on
2026-12-03):

> Why do families lose track of wedding gift money?

That list is a curated collection of problems, not proof of demand. This
repo is one small take on one entry.

## What exists already

A dated look at the landscape (2026-12-03): mobile apps like Nyota,
Shagunly, Shagun Tracker and Vowana offer shagun registers, Thankaroo,
ChicInvitation, WrapSheet and GiftLog track gifts and thank-yous, and
thebigdays covers angpow tracking. shagun-book is a different, smaller
scope: a free, fully-offline ledger that runs as a single Python file with
no signup and no account, and that tracks both directions - received and
given - so reciprocity over the years is visible in one place.

## Install

Python 3.9 or newer. No dependencies, nothing to install:

```
python3 shagun_book.py --help
```

## Usage

Record gifts as they come in (cash or kind), and the ones you give:

```
$ python3 shagun_book.py --db demo.json received --event "Priya's wedding" --from "Ramesh Chacha" --relation chacha --amount 5001.00 --on 2026-11-14
gift of 5001.00 (cash) from Ramesh Chacha recorded for Priya's wedding on 2026-11-14
$ python3 shagun_book.py --db demo.json received --event "Priya's wedding" --from "Meena Mausi" --amount 1100.00 --on 2026-11-14
gift of 1100.00 (cash) from Meena Mausi recorded for Priya's wedding on 2026-11-14
$ python3 shagun_book.py --db demo.json received --event "Priya's wedding" --from "Vikram" --amount 21000.00 --kind kind --note "silver coin set" --on 2026-11-15
gift of 21000.00 (kind) from Vikram recorded for Priya's wedding on 2026-11-15
$ python3 shagun_book.py --db demo.json given --event "Rohit's wedding" --to "Ramesh Chacha" --amount 2100.00 --on 2024-02-10
gift of 2100.00 (cash) to Ramesh Chacha recorded for Rohit's wedding on 2024-02-10
```

Mark thank-yous as they go out, then ask what is still open:

```
$ python3 shagun_book.py --db demo.json thank --from "Meena Mausi" --event "Priya's wedding" --on 2026-11-20
thank-you for Meena Mausi's gift of 1100.00 (Priya's wedding) marked on 2026-11-20
$ python3 shagun_book.py --db demo.json summary
EVENT                   RECEIVED        GIVEN           UNTHANKED
Priya's wedding         27101.00 (3)    0.00 (0)        2
Rohit's wedding         0.00 (0)        2100.00 (1)     0
$ python3 shagun_book.py --db demo.json unthanked --as-of 2026-11-24
pending thank-yous (as of 2026-11-24):
PERSON              EVENT                   AMOUNT      GIFT DATE   AGE
Ramesh Chacha       Priya's wedding         5001.00     2026-11-14  10 days
Vikram              Priya's wedding         21000.00    2026-11-15  9 days
$ python3 shagun_book.py --db demo.json person "Ramesh Chacha"
Ramesh Chacha
  received 5001.00 (cash) at Priya's wedding on 2026-11-14 [thank-you pending]
  given    2100.00 (cash) at Rohit's wedding on 2024-02-10
  total received 5001.00 across 1 gifts; given 2100.00 across 1 gifts
  net: 2901.00 more received than given
```

`export-csv` prints every gift as CSV on stdout for a spreadsheet.

The book refuses entries that would corrupt the record: marking the same
gift thanked twice, a thank-you dated before the gift itself, or a gift for
someone with no recorded gift all exit with an error and change nothing.

## What it does not do

- It does not tell you how much you should give. It only records what
  happened.
- Amounts for gifts in kind are whatever value you write down; the book
  does not appraise anything.
- It is one family's single ledger file, not a shared app - no sync, no
  accounts, no guest management.
- Durability is limited to writing its JSON file with an atomic replace
  (tested); it is not a backup system. Keep copies of the file.

## Development

Single file, standard library only. Tests (35 of them) run with:

```
python -m unittest -v
```

CI runs the same suite on Ubuntu 24.04 and Windows, on Python 3.9 and
3.13, via `.github/workflows/tests.yml`.

## License

MIT, see [LICENSE](LICENSE).
