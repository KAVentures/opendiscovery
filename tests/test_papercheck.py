import csv, random, tempfile, unittest, zipfile
from pathlib import Path
from opendiscovery import papercheck as p


class Numbers(unittest.TestCase):
    def status(self, out): return out["status"]

    def test_mean_and_sd(self):
        self.assertEqual(self.status(p.check_mean(25, "3.44")), "consistent")
        self.assertEqual(self.status(p.check_mean(25, "3.45")), "inconsistent")
        self.assertEqual(self.status(p.check_mean(12, "7.3", "2.51")), "inconsistent")
        self.assertEqual(self.status(p.check_mean(4, "2.50", "1.29")), "consistent")  # 1, 2, 3, 4
        # Trailing zeros matter.
        self.assertEqual(self.status(p.check_mean(7, "2.3")), "consistent")
        self.assertEqual(self.status(p.check_mean(7, "2.30")), "inconsistent")

    def test_real_samples_are_never_rejected(self):
        r = random.Random(2)
        for _ in range(500):
            n = r.randint(2, 30); xs = [r.randint(-3, 9) for _ in range(n)]
            mean = sum(xs) / n; sd = (sum((x - mean) ** 2 for x in xs) / (n - 1)) ** .5
            self.assertEqual(self.status(p.check_mean(n, f"{mean:.2f}", f"{sd:.2f}")), "consistent", xs)

    def test_p_values_match_reference_values(self):
        for test, stat, df, df2, want in (("t", 2.0, 10, None, 0.0733880348), ("z", 1.959963985, None, None, 0.05),
                                          ("chi2", 3.841458821, 1, None, 0.05), ("f", 4.0, 2, 20, 0.0345715), ("chi2", 30, 20, None, 0.0698536607)):
            self.assertAlmostEqual(p.p_value(test, stat, df, df2), want, places=6)

    def test_reported_p(self):
        self.assertEqual(self.status(p.check_p("t", "2.10", "0.045", 28)), "consistent")
        self.assertEqual(self.status(p.check_p("t", "2.10", "<.05", 28)), "consistent")
        out = p.check_p("t", "1.20", "0.03", 28)
        self.assertEqual(out["status"], "inconsistent"); self.assertTrue(out["crosses_0.05"])
        self.assertTrue(p.check_p("t", "1.80", "0.041", 28)["one_sided_matches"])
        for bad in (("t", "2", "0.05"), ("r", "1.4", "0.05", 9), ("t", "x", "0.05", 9), ("t", "2", "ns", 9), ("t", "2", "1.4", 9)):
            with self.assertRaises(p.CheckError): p.check_p(*bad)

    def test_counts_and_rates(self):
        self.assertEqual(self.status(p.check_percent(55, "40.0%", 22)), "consistent")
        self.assertEqual(self.status(p.check_percent(55, "41.0", 22)), "inconsistent")
        self.assertEqual(self.status(p.check_auc(7, 10, "0.762")), "inconsistent")
        self.assertEqual(self.status(p.check_auc(7, 10, "0.757")), "consistent")
        self.assertIn({"tp": 15, "fn": 5, "tn": 26, "fp": 4}, p.check_confusion(20, 30, sensitivity="0.75", accuracy="0.82")["examples"])
        self.assertEqual(self.status(p.check_confusion(20, 30, sensitivity="0.75", specificity="0.50", accuracy="0.82")), "inconsistent")
        with self.assertRaises(p.CheckError): p.check_confusion(20, 30)


class Tables(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        r = random.Random(3)
        self.columns = [[round(r.gauss(50, 12), 2) for _ in range(20)] for _ in range(5)]

    def scan(self, columns, **options):
        path = Path(self.dir.name) / "data.csv"
        with path.open("w", newline="") as f:
            w = csv.writer(f); w.writerow([f"c{i}" for i in range(len(columns))]); w.writerows(zip(*columns))
        return p.scan([path], **options)

    def test_unrelated_columns_give_nothing(self):
        out = self.scan(self.columns)
        self.assertEqual(out["matches"], []); self.assertEqual(out["scanned"]["pairs_compared"], 10)

    def test_finds_copy_shift_and_scale(self):
        x = self.columns[0]
        for rule, y in (("copy", x), ("shift", [round(v + 3.7, 2) for v in x]), ("scale", [round(v * 1.37, 2) for v in x])):
            m = self.scan(self.columns + [list(y)])["matches"][0]
            self.assertEqual((m["rule"], m["matching"], m["matching_in_held_out_rows"]), (rule, 20, [10, 10]))
            self.assertEqual((m["a"]["cells"], m["b"]["cells"]), ("A2:A21", "F2:F21"))
            self.assertEqual(m["as_long_when_shuffled"], "0 of 99")

    def test_lists_changed_cells(self):
        y = list(self.columns[0]); y[4] = 1.5; y[9] = 2.5
        m = self.scan(self.columns + [y])["matches"][0]
        self.assertEqual((m["matching"], m["compared"]), (18, 20))
        self.assertEqual([e["at"] for e in m["exceptions"]], [6, 11])

    def test_finds_moved_and_reversed_sequences(self):
        for step in (1, -1):
            y = list(self.columns[4]); y[10:18] = self.columns[0][2:10][::step]
            m = self.scan(self.columns[:4] + [y])["matches"][0]
            self.assertEqual((m["rule"], m["reversed"], m["matching"]), ("repeated_sequence", step == -1, 8))
            self.assertEqual((m["a"]["cells"], m["b"]["cells"]), ("A4:A11", "E12:E19"))

    def test_counters_and_short_columns_are_skipped_and_reported(self):
        out = self.scan([list(range(1, 21)), list(range(2, 22)), [0, 1] * 10])
        self.assertEqual((out["matches"], out["scanned"]["skipped_total"]), ([], 3))

    def test_chance_matches_in_coarse_data_are_shown_as_chance(self):
        r = random.Random(1)
        out = self.scan([[r.randint(1, 5) for _ in range(300)] for _ in range(6)], rounds=20)
        self.assertTrue(out["matches"])
        self.assertGreater(int(out["matches"][0]["as_long_when_shuffled"].split()[0]), 0)

    def test_repeating_labels_are_one_match_not_hundreds(self):
        doses = [0, 1.5, 3, 7, 12, 30, 55] * 12
        m = self.scan([doses, [v * 1.01 + i for i, v in enumerate(doses)]], rounds=2)["matches"]
        self.assertLessEqual(len(m), 1)

    def test_coarse_whole_numbers_do_not_make_a_scale_match(self):
        out = self.scan([[i + (i % 3 == 0) for i in range(1, 41)], [round((i + (i % 3 == 0)) / 10 + (i % 5) * .1) for i in range(1, 41)]])
        self.assertFalse([m for m in out["matches"] if m["rule"] == "scale"])

    def test_by_row(self):
        rows = self.columns + [[round(v + 1, 2) for v in self.columns[0]]]
        m = self.scan(list(zip(*rows)), by_row=True)["matches"][0]
        self.assertEqual((m["rule"], m["a"]["cells"], m["b"]["cells"]), ("shift", "A2:T2", "A7:T7"))

    def workbook(self, extra=""):
        x = self.columns[0]
        main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        rows = "".join(f'<row r="{i}"><c r="A{i}"><v>{v}</v></c><c r="C{i}"><f>A{i}+2</f><v>{v + 2}</v></c></row>' for i, v in enumerate(x, 1))
        path = Path(self.dir.name) / "book.xlsx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("xl/workbook.xml", f'<workbook {main} {rel}><sheets><sheet name="Fig 1" sheetId="1" r:id="q"/></sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="q" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr("xl/worksheets/sheet1.xml", f"{extra}<worksheet {main}><sheetData>{rows}</sheetData></worksheet>")
        return path

    def test_reads_excel_and_notes_formulas(self):
        m = p.scan([self.workbook()])["matches"][0]
        self.assertEqual((m["rule"], m["constant"], m["b"]["sheet"], m["b"]["cells"]), ("shift", 2.0, "book.xlsx:Fig 1", "C1:C20"))
        self.assertTrue(m["has_formulas"])

    def test_refuses_unsafe_or_broken_files(self):
        with self.assertRaises(p.CheckError): p.scan([self.workbook('<!DOCTYPE a [<!ENTITY b "c">]>')])
        broken = Path(self.dir.name) / "x.xlsx"; broken.write_bytes(b"not a workbook")
        with self.assertRaises(p.CheckError): p.scan([broken])


if __name__ == "__main__":
    unittest.main()
