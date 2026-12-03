#!/usr/bin/env python3
"""shagun-book - offline ledger for family gift money (shagun).

Record the gifts your family receives at weddings and other events, the
gifts you give in return, and whether a thank-you has gone out yet. The
book then answers: how much came in at each event, what did we receive
from (and give to) each person over the years, and whose thank-you is
still pending.

Single file, Python 3.9+, standard library only. All data lives in one
JSON file (default: shagun.json) written with an atomic replace.
"""

import argparse
import csv
import json
import os
import re
import sys
import tempfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

SCHEMA_VERSION = 1
PAISE = Decimal("0.01")
KINDS = ("cash", "kind")


class BookError(Exception):
    """A user-facing error. Printed to stderr, exit code 2."""


# ---------------------------------------------------------------- parsing

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_date(value, field="date"):
    if not _DATE_RE.match(value):
        raise BookError("invalid {} '{}' (expected YYYY-MM-DD)".format(field, value))
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise BookError("invalid {} '{}' (not a real calendar day)".format(field, value))


def parse_money(value, field="amount"):
    try:
        dec = Decimal(value)
    except InvalidOperation:
        raise BookError("invalid {} '{}'".format(field, value))
    if dec.is_nan() or dec.is_infinite():
        raise BookError("invalid {} '{}'".format(field, value))
    if dec != dec.quantize(PAISE):
        raise BookError("{} must have at most 2 decimal places".format(field))
    if dec <= 0:
        raise BookError("{} must be positive".format(field))
    return int(dec * 100)


def fmt(paise):
    return "{}.{:02d}".format(paise // 100, paise % 100)


# ---------------------------------------------------------------- storage

def empty_book():
    return {"schema": SCHEMA_VERSION, "next_id": 1, "gifts": []}


def load_book(path):
    if not os.path.exists(path):
        return empty_book()
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise BookError("cannot read {}: {}".format(path, exc))
    if not isinstance(data, dict) or "gifts" not in data:
        raise BookError("cannot read {}: not a shagun-book file".format(path))
    return data


def save_book(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".shagun-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- helpers

def add_gift(book, direction, event, person, amount_paise, on, relation, kind, note):
    gift = {
        "id": book["next_id"],
        "direction": direction,
        "event": event,
        "person": person,
        "relation": relation or "",
        "amount_paise": amount_paise,
        "kind": kind,
        "on": on.isoformat(),
        "note": note or "",
        "thanked_on": None,
    }
    book["gifts"].append(gift)
    book["next_id"] += 1
    return gift


def persons(book):
    return sorted({g["person"] for g in book["gifts"]})


def find_person(book, name):
    for p in persons(book):
        if p == name:
            return p
    raise BookError("unknown person '{}' (no gifts recorded for them)".format(name))


# ---------------------------------------------------------------- commands

def cmd_received(book, args):
    amount = parse_money(args.amount)
    on = parse_date(args.on, "gift date")
    gift = add_gift(book, "received", args.event, args.giver, amount, on,
                    args.relation, args.kind, args.note)
    print("gift of {} ({}) from {} recorded for {} on {}".format(
        fmt(amount), args.kind, args.giver, args.event, on.isoformat()))
    return True


def cmd_given(book, args):
    amount = parse_money(args.amount)
    on = parse_date(args.on, "gift date")
    gift = add_gift(book, "given", args.event, args.recipient, amount, on,
                    args.relation, args.kind, args.note)
    print("gift of {} ({}) to {} recorded for {} on {}".format(
        fmt(amount), args.kind, args.recipient, args.event, on.isoformat()))
    return True


def cmd_thank(book, args):
    person = find_person(book, args.giver)
    on = parse_date(args.on, "thank-you date") if args.on else date.today()
    candidates = [g for g in book["gifts"]
                  if g["direction"] == "received" and g["person"] == person
                  and g["event"] == args.event and g["thanked_on"] is None]
    if not candidates:
        prior = [g for g in book["gifts"]
                 if g["direction"] == "received" and g["person"] == person
                 and g["event"] == args.event]
        if prior:
            raise BookError("gift from {} for {} already marked thanked".format(person, args.event))
        raise BookError("no received gift from {} for {}".format(person, args.event))
    gift = sorted(candidates, key=lambda g: (g["on"], g["id"]))[0]
    if on < date.fromisoformat(gift["on"]):
        raise BookError("thank-you date {} is before the gift date {}".format(
            on.isoformat(), gift["on"]))
    gift["thanked_on"] = on.isoformat()
    print("thank-you for {}'s gift of {} ({}) marked on {}".format(
        person, fmt(gift["amount_paise"]), gift["event"], on.isoformat()))
    return True


def cmd_person(book, args):
    person = find_person(book, args.name)
    received = [g for g in book["gifts"] if g["person"] == person and g["direction"] == "received"]
    given = [g for g in book["gifts"] if g["person"] == person and g["direction"] == "given"]
    print("{}".format(person))
    rec_total = sum(g["amount_paise"] for g in received)
    giv_total = sum(g["amount_paise"] for g in given)
    for g in sorted(received, key=lambda x: (x["on"], x["id"])):
        thanked = "thanked {}".format(g["thanked_on"]) if g["thanked_on"] else "thank-you pending"
        print("  received {} ({}) at {} on {} [{}]".format(
            fmt(g["amount_paise"]), g["kind"], g["event"], g["on"], thanked))
    for g in sorted(given, key=lambda x: (x["on"], x["id"])):
        print("  given    {} ({}) at {} on {}".format(
            fmt(g["amount_paise"]), g["kind"], g["event"], g["on"]))
    print("  total received {} across {} gifts; given {} across {} gifts".format(
        fmt(rec_total), len(received), fmt(giv_total), len(given)))
    if rec_total >= giv_total:
        print("  net: {} more received than given".format(fmt(rec_total - giv_total)))
    else:
        print("  net: {} more given than received".format(fmt(giv_total - rec_total)))
    return False


def cmd_persons(book, args):
    names = persons(book)
    if not names:
        print("no gifts recorded")
        return False
    for name in names:
        print(name)
    return False


def cmd_summary(book, args):
    events = sorted({g["event"] for g in book["gifts"]
                     if args.event is None or g["event"] == args.event})
    if not events:
        print("no gifts recorded" if args.event is None
              else "no gifts recorded for {}".format(args.event))
        return False
    print("EVENT".ljust(24) + "RECEIVED".ljust(16) + "GIVEN".ljust(16) + "UNTHANKED")
    for ev in events:
        mine = [g for g in book["gifts"] if g["event"] == ev]
        rec = [g for g in mine if g["direction"] == "received"]
        giv = [g for g in mine if g["direction"] == "given"]
        unthanked = len([g for g in rec if g["thanked_on"] is None])
        rec_s = "{} ({})".format(fmt(sum(g["amount_paise"] for g in rec)), len(rec))
        giv_s = "{} ({})".format(fmt(sum(g["amount_paise"] for g in giv)), len(giv))
        print(ev[:23].ljust(24) + rec_s.ljust(16) + giv_s.ljust(16) + str(unthanked))
    return False


def cmd_unthanked(book, args):
    as_of = parse_date(args.as_of, "as-of date") if args.as_of else date.today()
    rows = [g for g in book["gifts"]
            if g["direction"] == "received" and g["thanked_on"] is None]
    if not rows:
        print("no pending thank-yous")
        return False
    print("pending thank-yous (as of {}):".format(as_of.isoformat()))
    print("PERSON".ljust(20) + "EVENT".ljust(24) + "AMOUNT".ljust(12) + "GIFT DATE".ljust(12) + "AGE")
    for g in sorted(rows, key=lambda x: (x["on"], x["id"])):
        age = (as_of - date.fromisoformat(g["on"])).days
        print(g["person"][:19].ljust(20) + g["event"][:23].ljust(24)
              + fmt(g["amount_paise"]).ljust(12) + g["on"].ljust(12)
              + "{} days".format(age))
    return False


def cmd_export_csv(book, args):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["id", "direction", "event", "person", "relation", "amount",
                     "kind", "on", "thanked_on", "note"])
    for g in sorted(book["gifts"], key=lambda x: x["id"]):
        writer.writerow([g["id"], g["direction"], g["event"], g["person"],
                         g["relation"], fmt(g["amount_paise"]), g["kind"],
                         g["on"], g["thanked_on"] or "", g["note"]])
    return False


# ---------------------------------------------------------------- cli

def build_parser():
    parser = argparse.ArgumentParser(
        prog="shagun_book.py",
        description="Offline ledger for family gift money (shagun).")
    parser.add_argument("--db", default="shagun.json",
                        help="ledger file (default: shagun.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("received", help="record a gift you received")
    p.add_argument("--event", required=True, help="event name, e.g. \"Priya's wedding\"")
    p.add_argument("--from", dest="giver", required=True, help="who gave the gift")
    p.add_argument("--amount", required=True, help="amount in rupees (or value for kind gifts)")
    p.add_argument("--on", required=True, help="gift date, YYYY-MM-DD")
    p.add_argument("--relation", help="relation, e.g. chacha, college friend")
    p.add_argument("--kind", choices=KINDS, default="cash", help="cash or kind (default: cash)")
    p.add_argument("--note")
    p.set_defaults(func=cmd_received)

    p = sub.add_parser("given", help="record a gift you gave")
    p.add_argument("--event", required=True)
    p.add_argument("--to", dest="recipient", required=True, help="who you gave the gift to")
    p.add_argument("--amount", required=True)
    p.add_argument("--on", required=True, help="gift date, YYYY-MM-DD")
    p.add_argument("--relation")
    p.add_argument("--kind", choices=KINDS, default="cash")
    p.add_argument("--note")
    p.set_defaults(func=cmd_given)

    p = sub.add_parser("thank", help="mark a received gift's thank-you as done")
    p.add_argument("--from", dest="giver", required=True)
    p.add_argument("--event", required=True)
    p.add_argument("--on", help="thank-you date, YYYY-MM-DD (default: today)")
    p.set_defaults(func=cmd_thank)

    p = sub.add_parser("person", help="show the full gift history with one person")
    p.add_argument("name")
    p.set_defaults(func=cmd_person)

    p = sub.add_parser("persons", help="list everyone in the book")
    p.set_defaults(func=cmd_persons)

    p = sub.add_parser("summary", help="totals per event")
    p.add_argument("--event", help="only this event")
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser("unthanked", help="gifts whose thank-you is still pending")
    p.add_argument("--as-of", help="compute ages on this date, YYYY-MM-DD")
    p.set_defaults(func=cmd_unthanked)

    p = sub.add_parser("export-csv", help="print all gifts as CSV on stdout")
    p.set_defaults(func=cmd_export_csv)

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        book = load_book(args.db)
        changed = args.func(book, args)
        if changed:
            save_book(args.db, book)
    except BookError as exc:
        print("error: {}".format(exc), file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: {}".format(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
