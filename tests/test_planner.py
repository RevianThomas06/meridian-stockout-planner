import json
import sqlite3
import unittest
import planner as p

class Models(unittest.TestCase):
    def test_future_sales_do_not_change_same_origin_forecast(self):
        series={i:(10+i%7,0,False) for i in range(28)}
        modified={**series,28:(5000,0,False),29:(10000,0,False)}
        for m in p.MODELS:
            self.assertEqual(p.forecasts(series,28,[0]*14,False,m),p.forecasts(modified,28,[0]*14,False,m))

    def test_capped_record_and_missing_day_not_used_as_zeros(self):
        rows={1:(3,0,False),3:(0,0,True),4:(0,0,False),9:(22,0,False)}
        self.assertEqual(p.history(rows,9),[(1,3,0),(4,0,0)])

    def test_no_labels_has_zero_forecast_not_nan(self):
        for model in p.MODELS:
            self.assertEqual(p.forecasts({},0,[0,1],False,model),[0.,0.])

    def test_sparse_model_uses_zero_periods(self):
        sparse={i:(6 if i in (4,14) else 0,0,False) for i in range(20)}
        values=p.forecasts(sparse,20,[0]*3,True,"adaptive")
        self.assertTrue(all(0<x<2 for x in values))

    def test_wape_undefined_without_positive_units_and_bias_sign(self):
        self.assertIsNone(p.metrics([(0,2)])["wape"])
        self.assertEqual(p.metrics([(3,2),(1,1)])["bias"],-25)
        self.assertEqual(p.metrics([(3,2),(1,1)])["mae"],.5)

    def test_origins_and_labels_do_not_overlap(self):
        self.assertLessEqual(max(p.DEV)+14,min(p.TEST))
        self.assertEqual(list(p.TEST),[168,182,196])

    def test_naive_stays_fixed_for_two_predicted_weeks(self):
        rows={i:(i,0,False) for i in range(14)}
        forecast=p.forecasts(rows,14,[0]*14,False,"seasonal_naive")
        self.assertEqual(forecast[:7],forecast[7:])

class Inventory(unittest.TestCase):
    def setUp(self):
        self.k={"on_hand":10,"inbound":0,"eta_days":2,"lead_days":2,"pack":6}

    def test_exact_exhaustion_not_lost_sale(self):
        self.assertIsNone(p.daily_balance([5,5],10,0,1)[0])
        self.assertEqual(p.daily_balance([5,5,1],10,0,1)[0],3)

    def test_inbound_arrives_before_demand_on_eta(self):
        self.assertEqual(p.daily_balance([5,5],5,5,2),(None,0,[0,0]))

    def test_urgent_boundary_includes_last_lead_day(self):
        v=p.plan([6]*21,[6]*21,self.k,0,0,0)
        self.assertEqual((v["first"],v["risk"]),(2,"Urgent"))
        w=p.plan([5]*21,[5]*21,self.k,0,0,0)
        self.assertEqual((w["first"],w["risk"]),(3,"Watch"))

    def test_order_rounded_to_pack_and_promotion_changes_shortfall(self):
        v=p.plan([5]*21,[5]*21,self.k,0,0,2)
        stress=p.plan([5]*21,[5]*21,self.k,4,40,5)
        self.assertEqual(v["order"],48)
        self.assertGreater(stress["order"],v["order"])
        self.assertGreater(stress["short"],v["short"])

    def test_inbound_after_cover_not_counted_in_position(self):
        k={**self.k,"inbound":200,"eta_days":10}
        self.assertEqual(p.plan([5]*21,[5]*21,k,0,0,0)["position"],10)
        self.assertEqual(p.plan([5]*21,[5]*21,k,2,0,0)["position"],210)

class Pipeline(unittest.TestCase):
    def setUp(self):
        self.db=p.database()
        p.seed(self.db)
        self.addCleanup(self.db.close)

    def test_impossible_sales_rejected_by_sql(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO daily_stock VALUES('S1','P01','2026-01-01',3,5,0)")

    def test_invalid_foreign_keys_and_duplicate_row_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO daily_stock VALUES('unknown','P01','2026-01-01',3,2,0)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO daily_stock SELECT * FROM daily_stock LIMIT 1")

    def test_missing_snapshot_fails_closed(self):
        self.db.execute("DELETE FROM snapshot WHERE store_id='S1' AND sku_id='P01'")
        with self.assertRaisesRegex(ValueError,"Missing assortment"):
            p.build(self.db,360)

    def test_full_pipeline_is_deterministic_and_complete(self):
        a=p.build(self.db,360)
        other=p.database()
        self.addCleanup(other.close)
        p.seed(other)
        b=p.build(other,360)
        self.assertEqual(json.dumps(a),json.dumps(b))
        self.assertEqual(len(a["rows"]),24)
        self.assertTrue(all(len(r["scenarios"])==27 for r in a["rows"]))
        self.assertTrue(any(r["censored"] and r["missing"] for r in a["rows"]))
        self.assertEqual(a["metrics"]["seasonal_naive"]["n"],a["metrics"]["adaptive"]["n"])
        self.assertTrue(all(all(0<=lo<=m<=hi for lo,m,hi in zip(r["low"],r["mid"],r["high"])) for r in a["rows"]))

if __name__=="__main__":
    unittest.main()
