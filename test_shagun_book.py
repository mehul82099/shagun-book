import contextlib
import io
import json
import os
import tempfile
import unittest

import shagun_book
from shagun_book import BookError, fmt, parse_date, parse_money


def run(db, *argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = shagun_book.main(["--db", db] + list(argv))
    return code, out.getvalue(), err.getvalue()


def add_received(db, giver="Ramesh Chacha", event="Priya's wedding",
                 amount="5001.00", on="2026-11-14", **over):
    argv = ["received", "--event", event, "--from", giver,
            "--amount", amount, "--on", on]
    if "relation" in over:
        argv += ["--relation", over["relation"]]
    if "kind" in over:
        argv += ["--kind", over["kind"]]
    return run(db, *argv)


def add_given(db, recipient="Ramesh Chacha", event="Rohit's wedding",
              amount="2100.00", on="2024-02-10"):
    return run(db, "given", "--event", event, "--to", recipient,
               "--amount", amount, "--on", on)


class HelpersTest(unittest.TestCase):
    def test_fmt_zero(self):
        self.assertEqual(fmt(0), "0.00")

    def test_fmt_paise(self):
        self.assertEqual(fmt(7), "0.07")

    def test_fmt_large(self):
        self.assertEqual(fmt(500100), "5001.00")

    def test_parse_date_ok(self):
        self.assertEqual(parse_date("2026-02-28").isoformat(), "2026-02-28")

    def test_parse_date_rejects_bad_format(self):
        with self.assertRaises(BookError):
            parse_date("14/11/2026")

    def test_parse_date_rejects_impossible_day(self):
        with self.assertRaises(BookError):
            parse_date("2026-02-30")

    def test_parse_money_paise(self):
        self.assertEqual(parse_money("5001.00"), 500100)

    def test_parse_money_rejects_third_decimal(self):
        with self.assertRaises(BookError):
            parse_money("10.005")

    def test_parse_money_rejects_zero(self):
        with self.assertRaises(BookError):
            parse_money("0.00")

    def test_parse_money_rejects_negative(self):
        with self.assertRaises(BookError):
            parse_money("-5.00")

    def test_parse_money_rejects_text(self):
        with self.assertRaises(BookError):
            parse_money("abc")


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "book.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_received_creates_file(self):
        code, out, _ = add_received(self.db)
        self.assertEqual(code, 0)
        self.assertIn("gift of 5001.00 (cash) from Ramesh Chacha recorded for Priya's wedding on 2026-11-14", out)
        self.assertTrue(os.path.exists(self.db))

    def test_given_records(self):
        code, out, _ = add_given(self.db)
        self.assertEqual(code, 0)
        self.assertIn("gift of 2100.00 (cash) to Ramesh Chacha recorded for Rohit's wedding on 2024-02-10", out)

    def test_received_kind_gift(self):
        code, out, _ = add_received(self.db, giver="Meena Mausi", kind="kind",
                                    amount="15000.00")
        self.assertEqual(code, 0)
        self.assertIn("(kind)", out)

    def test_thank_marks_earliest_unthanked(self):
        add_received(self.db)
        code, out, _ = run(self.db, "thank", "--from", "Ramesh Chacha",
                           "--event", "Priya's wedding", "--on", "2026-11-20")
        self.assertEqual(code, 0)
        self.assertIn("thank-you for Ramesh Chacha's gift of 5001.00 (Priya's wedding) marked on 2026-11-20", out)

    def test_thank_twice_rejected(self):
        add_received(self.db)
        run(self.db, "thank", "--from", "Ramesh Chacha",
            "--event", "Priya's wedding", "--on", "2026-11-20")
        code, _, err = run(self.db, "thank", "--from", "Ramesh Chacha",
                           "--event", "Priya's wedding", "--on", "2026-11-21")
        self.assertEqual(code, 2)
        self.assertIn("error: gift from Ramesh Chacha for Priya's wedding already marked thanked", err)

    def test_thank_unknown_gift_rejected(self):
        add_received(self.db)
        code, _, err = run(self.db, "thank", "--from", "Ramesh Chacha",
                           "--event", "Other event", "--on", "2026-11-21")
        self.assertEqual(code, 2)
        self.assertIn("error: no received gift from Ramesh Chacha for Other event", err)

    def test_thank_unknown_person_rejected(self):
        code, _, err = run(self.db, "thank", "--from", "Nobody",
                           "--event", "Priya's wedding", "--on", "2026-11-21")
        self.assertEqual(code, 2)
        self.assertIn("error: unknown person 'Nobody'", err)

    def test_thank_before_gift_date_rejected(self):
        add_received(self.db)
        code, _, err = run(self.db, "thank", "--from", "Ramesh Chacha",
                           "--event", "Priya's wedding", "--on", "2026-11-01")
        self.assertEqual(code, 2)
        self.assertIn("before the gift date", err)

    def test_person_shows_both_directions(self):
        add_received(self.db)
        add_given(self.db)
        code, out, _ = run(self.db, "person", "Ramesh Chacha")
        self.assertEqual(code, 0)
        self.assertIn("received 5001.00 (cash) at Priya's wedding on 2026-11-14 [thank-you pending]", out)
        self.assertIn("given    2100.00 (cash) at Rohit's wedding on 2024-02-10", out)
        self.assertIn("net: 2901.00 more received than given", out)

    def test_person_net_given_more(self):
        add_given(self.db, amount="9000.00")
        _, out, _ = run(self.db, "person", "Ramesh Chacha")
        self.assertIn("net: 9000.00 more given than received", out)

    def test_person_unknown_rejected(self):
        code, _, err = run(self.db, "person", "Nobody")
        self.assertEqual(code, 2)
        self.assertIn("error: unknown person 'Nobody'", err)

    def test_persons_lists_sorted(self):
        add_received(self.db, giver="Zubair")
        add_received(self.db, giver="Asha")
        _, out, _ = run(self.db, "persons")
        self.assertLess(out.index("Asha"), out.index("Zubair"))

    def test_persons_empty(self):
        code, out, _ = run(self.db, "persons")
        self.assertEqual(code, 0)
        self.assertIn("no gifts recorded", out)

    def test_summary_per_event(self):
        add_received(self.db)
        add_received(self.db, giver="Meena Mausi", amount="1100.00")
        add_given(self.db)
        _, out, _ = run(self.db, "summary")
        self.assertIn("Priya's wedding", out)
        self.assertIn("6101.00 (2)", out)
        self.assertIn("Rohit's wedding", out)
        self.assertIn("2100.00 (1)", out)

    def test_summary_counts_unthanked(self):
        add_received(self.db)
        add_received(self.db, giver="Meena Mausi", amount="1100.00")
        run(self.db, "thank", "--from", "Meena Mausi",
            "--event", "Priya's wedding", "--on", "2026-11-20")
        _, out, _ = run(self.db, "summary", "--event", "Priya's wedding")
        line = [l for l in out.splitlines() if l.startswith("Priya")][0]
        self.assertTrue(line.rstrip().endswith("1"))

    def test_summary_empty(self):
        code, out, _ = run(self.db, "summary")
        self.assertEqual(code, 0)
        self.assertIn("no gifts recorded", out)

    def test_unthanked_lists_with_age(self):
        add_received(self.db)
        _, out, _ = run(self.db, "unthanked", "--as-of", "2026-11-24")
        self.assertIn("Ramesh Chacha", out)
        self.assertIn("10 days", out)

    def test_unthanked_none(self):
        add_received(self.db)
        run(self.db, "thank", "--from", "Ramesh Chacha",
            "--event", "Priya's wedding", "--on", "2026-11-20")
        code, out, _ = run(self.db, "unthanked", "--as-of", "2026-11-24")
        self.assertEqual(code, 0)
        self.assertIn("no pending thank-yous", out)

    def test_export_csv(self):
        add_received(self.db)
        run(self.db, "thank", "--from", "Ramesh Chacha",
            "--event", "Priya's wedding", "--on", "2026-11-20")
        code, out, _ = run(self.db, "export-csv")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], "id,direction,event,person,relation,amount,kind,on,thanked_on,note")
        self.assertEqual(lines[1], "1,received,Priya's wedding,Ramesh Chacha,,5001.00,cash,2026-11-14,2026-11-20,")

    def test_data_persists_across_runs(self):
        add_received(self.db)
        with open(self.db, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["gifts"][0]["amount_paise"], 500100)
        self.assertEqual(data["next_id"], 2)

    def test_failed_write_leaves_no_temp_files(self):
        add_received(self.db)
        code, _, _ = run(self.db, "received", "--event", "Priya's wedding",
                         "--from", "X", "--amount", "bad", "--on", "2026-11-14")
        self.assertEqual(code, 2)
        leftovers = [f for f in os.listdir(self.tmp.name) if f.startswith(".shagun-")]
        self.assertEqual(leftovers, [])

    def test_corrupt_file_rejected(self):
        with open(self.db, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        code, _, err = run(self.db, "summary")
        self.assertEqual(code, 2)
        self.assertIn("error: cannot read", err)

    def test_thank_picks_earliest_of_two(self):
        add_received(self.db, amount="1001.00", on="2026-11-10")
        add_received(self.db, amount="5001.00", on="2026-11-14")
        run(self.db, "thank", "--from", "Ramesh Chacha",
            "--event", "Priya's wedding", "--on", "2026-11-20")
        _, out, _ = run(self.db, "unthanked", "--as-of", "2026-11-21")
        self.assertIn("5001.00", out)
        self.assertNotIn("1001.00", out)

    def test_invalid_date_rejected(self):
        code, _, err = add_received(self.db, on="14-11-2026")
        self.assertEqual(code, 2)
        self.assertIn("invalid gift date '14-11-2026'", err)


if __name__ == "__main__":
    unittest.main()
