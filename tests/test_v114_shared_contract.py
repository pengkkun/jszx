import unittest
from app.universal_title_contract import validate_universal_title

TAILS=[
 {"phrase":"Womens High Stretch Leggings","sources":["uploaded.xlsx!A2"]},
 {"phrase":"High Waist Workout Bottoms","sources":["uploaded.xlsx!A3"]},
]
ATTRS=[
 {"phrase":"Four Way Stretch Fabric","sources":["uploaded.xlsx!B2"]},
 {"phrase":"Squat Proof Coverage","sources":["uploaded.xlsx!B3"]},
 {"phrase":"Supportive Compression Fit","sources":["uploaded.xlsx!B4"]},
 {"phrase":"Breathable Performance Fabric","sources":["uploaded.xlsx!B5"]},
]
CORES=[
 {"phrase":"Yoga Leggings","sources":["uploaded.xlsx!C2"]},
 {"phrase":"Activewear Bottoms","sources":["uploaded.xlsx!C3"]},
]
GROUPS=[
 {"attribute1":ATTRS[0]["phrase"],"attribute2":ATTRS[1]["phrase"],"keyword":CORES[0]["phrase"]},
 {"attribute1":ATTRS[2]["phrase"],"attribute2":ATTRS[3]["phrase"],"keyword":CORES[1]["phrase"]},
]
TITLE=" ".join([x["phrase"] for x in TAILS]+[
 ATTRS[0]["phrase"],ATTRS[1]["phrase"],CORES[0]["phrase"],
 ATTRS[2]["phrase"],ATTRS[3]["phrase"],CORES[1]["phrase"]])
ASSIGNED={
 "title_longtails":TAILS,
 "bank_longtail_terms":TAILS,
 "bank_attribute_terms":ATTRS,
 "bank_core_terms":CORES,
 "extension_groups":GROUPS,
}

class SharedContractTests(unittest.TestCase):
 def test_one_shared_mechanics_contract_runs_for_all_categories(self):
  self.assertTrue(180<=len(TITLE)<=195,(len(TITLE),TITLE))
  for category in ("普通服装","女士睡衣","保暖裤","紧身裤","连裤袜"):
   with self.subTest(category=category):
    self.assertEqual(validate_universal_title(TITLE,ASSIGNED),[])

 def test_swapping_attributes_is_rejected_by_order_reconstruction(self):
  bad=" ".join([x["phrase"] for x in TAILS]+[
   ATTRS[1]["phrase"],ATTRS[0]["phrase"],CORES[0]["phrase"],
   ATTRS[2]["phrase"],ATTRS[3]["phrase"],CORES[1]["phrase"]])
  errors=validate_universal_title(bad,ASSIGNED)
  self.assertTrue(any("顺序不一致" in x for x in errors),errors)

 def test_attribute_after_final_core_is_rejected(self):
  errors=validate_universal_title(TITLE+" "+ATTRS[0]["phrase"],ASSIGNED)
  self.assertTrue(any("最后一个词槽" in x or "结束" in x for x in errors),errors)

 def test_third_longtail_after_opening_is_rejected(self):
  bad=TITLE.replace(ATTRS[0]["phrase"],"Extra Longtail Phrase "+ATTRS[0]["phrase"])
  errors=validate_universal_title(bad,ASSIGNED)
  self.assertTrue(any("顺序不一致" in x or "未知词槽" in x for x in errors),errors)

 def test_sleepwear_factual_fallback_uses_exact_source_core_and_blocks_feature_reuse(self):
  from app.sleepwear_fact_copy_v097 import _opening,_has_reused_roots
  visual={"is_pyjamas_set":{"value":"yes","confidence":"high"}}
  sources=[{"phrase":"Pyjama Set","role":"core","sources":["pjs.xlsx!C2"]}]
  self.assertEqual(_opening(visual,sources),["Pyjama Set"])
  self.assertTrue(_has_reused_roots(
   [{"phrase":"Womens Long Sleeve Pyjama Set"}],
   [{"text":"Long Sleeve Button Front Top"}],"Pyjama Set"))
  self.assertFalse(_has_reused_roots(
   [{"phrase":"Womens Christmas Pyjama Set"}],
   [{"text":"Long Sleeve Button Front Top"}],"Pyjama Set"))

 def test_factual_category_rules_are_not_required_by_shared_contract(self):
  # No thermal, sleepwear, or hosiery-specific fields are imposed here.
  self.assertEqual(validate_universal_title(TITLE,ASSIGNED),[])

if __name__=="__main__":unittest.main()
