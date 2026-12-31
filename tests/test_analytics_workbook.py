"""Check workbook content, independent cached metrics, and no overwrite behavior."""
from pathlib import Path
import importlib.util
import unittest
from tempfile import TemporaryDirectory
import pandas as pd
from openpyxl import load_workbook

ROOT=Path(__file__).resolve().parents[1]
BOOK=ROOT/"analytics/excel/Power_Quality_Engineering_Analytics.xlsx"

class AnalyticsWorkbookTests(unittest.TestCase):
    def test_snapshot(self):
        if not BOOK.exists():
            self.skipTest("Generated workbook not included")
        s=pd.read_csv(ROOT/"analytics/datasets/scenarios.csv")
        f=load_workbook(BOOK, data_only=False)
        v=load_workbook(BOOK, data_only=True)
        try:
            d=v["Detection Performance"]
            self.assertEqual(d["C7"].value,len(s))
            self.assertEqual(d["C9"].value,s.tp.sum())
            self.assertEqual(d["C18"].value,s.matched.sum())
            self.assertAlmostEqual(d["C24"].value,s.latency_ms.mean(),places=8)
            self.assertAlmostEqual(d["C25"].value,s.latency_ms.std(),places=8)
            self.assertIn("STDEV.S",f["Detection Performance"]["C25"].value)
            self.assertEqual(v["Data Validation"]["C5"].value,"PASS")
            self.assertEqual(len(f["Executive Dashboard"]._charts),6)
            tables={t for ws in f for t in ws.tables}
            self.assertEqual(tables,{"tblScenarios","tblEvents","tblMeasurements","tblDisturbanceTypes","tblReference","tblPairedADC"})
            self.assertIn("VoltageLimit",f.defined_names)
            for ws in v:
                for row in ws.iter_rows():
                    self.assertFalse(any(cell.data_type=="e" for cell in row),ws.title)
        finally:
            f.close(); v.close()

    @unittest.skipUnless(importlib.util.find_spec("xlsxwriter"),"optional analytics dependency")
    def test_generator_and_no_overwrite(self):
        from scripts.build_analytics_workbook import build
        with TemporaryDirectory() as td:
            out=Path(td)/"snapshot.xlsx"; build(ROOT/"analytics/datasets",out)
            self.assertTrue(out.exists())
            with self.assertRaises(FileExistsError): build(ROOT/"analytics/datasets",out)
            with TemporaryDirectory() as broken:
                # validation catches source divergence before generating
                import shutil
                for src in (ROOT/"analytics/datasets").glob("*.csv"): shutil.copy(src,broken)
                p=Path(broken)/"scenarios.csv"
                s=pd.read_csv(p); s.loc[0,"tp"]=0; s.to_csv(p,index=False)
                with self.assertRaises(ValueError): build(broken,Path(td)/"bad.xlsx")
