"""Task67/68 4-real-record regression; visual text is archived, NO API calls."""
import unittest,random,json,re
from pathlib import Path
from app.keyword_library_v102 import winter_workbook_rows,WINTER_CATEGORY
from app.winter_bottoms_v101 import (generate_winter_listing,validate_winter_title,
    _verified,_conflicts_with_verified_construction,_candidate_claims_valid,
    _yoga_compatible_from_product,_core_semantic_family)
from app.winter_visual_signature_v103 import observed_signature,visual_claim_errors
from app.layout import recognize_layout

ROOT=Path(__file__).resolve().parents[1]
VISUALS=json.loads((ROOT/'tests/fixtures/task67_68_confirmed_photo_words.json').read_text())
def high(v):return {'value':v,'confidence':'high','evidence':'Task 67/68 documented image observation: '+v}
class FourProductGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bank={}
        for p in (ROOT/'data/uk_winter_bottoms/sources').glob('*.xlsx'):
            rows,_=winter_workbook_rows(p)
            for x in rows:
                it=bank.setdefault(x['normalized'],{'phrase':x['phrase'],'role':x['kind'],'sources':[]})
                it['sources']+=x['sources']
        cls.bank=list(bank.values())
        assert len(cls.bank)>2900

    def test_all_four_replay_not_only_character_count(self):
        for sku,original in VISUALS.items():
            with self.subTest(sku=sku):
                raw={k:high(v) for k,v in original.items()}
                title,assigned,issues=generate_winter_listing(None,{'attributes':{}},self.bank,
                          WINTER_CATEGORY,vision_facts=raw,rng=random.Random(42))
                self.assertFalse(issues,(sku,title,issues))
                self.assertTrue(180<=len(title)<=195,(sku,len(title),title))
                self.assertEqual(validate_winter_title(title,assigned),[],(sku,title))
                selected=assigned['selected_composition']
                self.assertEqual(len(selected['tails']),2)
                if len(selected['cores'])<2:
                    self.assertTrue(selected.get('core_shortage_exception'),(sku,title,selected))
                    self.assertTrue(title.endswith(selected['cores'][-1]['phrase']),(sku,title,selected['cores'][-1]))
                else:
                    self.assertGreaterEqual(len(selected['cores']),2,(sku,title))
                self.assertGreaterEqual(len(selected['cycle_groups']),1 if selected.get('core_shortage_exception') else 2)
                self.assertTrue(all(len(g['attributes'])>=2 for g in selected['cycle_groups']))
                self.assertTrue(title.endswith(selected['cores'][-1]['phrase']))
                self.assertNotIn(',',title)
                self.assertNotRegex(title,r'(?i)butterlift|casual the back|\bplus\s*$')
                if sku.endswith('13502'):
                    self.assertRegex(title,r'(?i)flared?|boot\s?cut')
                    self.assertNotRegex(title,r'(?i)fluffy inner lining|joggers|sweatpants')
                elif sku.endswith('14504'):
                    self.assertRegex(title,r'(?i)joggers|sweatpants')
                    self.assertRegex(title,r'(?i)christmas|ho ho')
                    self.assertRegex(title,r'(?i)fluffy inner lining')
                    self.assertNotRegex(title,r'(?i)fluffy joggers|plaid|cheetah')
                elif sku.endswith('9503'):
                    self.assertRegex(title,r'(?i)plaid|check')
                    self.assertNotRegex(title,r'(?i)sweatpants|joggers|fluffy inner lining')
                elif sku.endswith('5512'):
                    self.assertRegex(title,r'(?i)fluffy|plush|cloud')
                    self.assertRegex(title,r'(?i)lounge trousers')
                    self.assertNotRegex(title,r'(?i)sweatpants|joggers|plaid')

    def test_marketing_inset_is_not_the_actual_fleece_lining(self):
        original=next(v for k,v in VISUALS.items() if k.endswith('13502'))
        facts=_verified({k:high(v) for k,v in original.items()})
        self.assertNotIn('inner_lining_visible',facts)
        self.assertFalse(any(x['signature_key']=='lining_fluffy' for x in observed_signature(facts)))
        self.assertTrue(visual_claim_errors('Visible Fluffy Inner Lining',facts))

    def test_outer_fluffy_is_not_implied_by_lined_cuff(self):
        original=next(v for k,v in VISUALS.items() if k.endswith('14504'))
        facts=_verified({k:high(v) for k,v in original.items()})
        self.assertFalse(any(x['signature_key']=='texture_plush' for x in observed_signature(facts)))
        self.assertTrue(any(x['signature_key']=='lining_fluffy' for x in observed_signature(facts)))
        self.assertTrue(visual_claim_errors('Fluffy Joggers',facts))

    def test_no_sweatpants_from_plain_fleece_lounge_trousers(self):
        original=next(v for k,v in VISUALS.items() if k.endswith('5512'))
        facts=_verified({k:high(v) for k,v in original.items()})
        self.assertTrue(_conflicts_with_verified_construction('Sweatpants',facts))
        self.assertFalse(_conflicts_with_verified_construction('Lounge Trousers',facts))

    def test_distinct_real_source_core_search_intents(self):
        self.assertNotEqual(_core_semantic_family('Flared Trousers'),_core_semantic_family('Womens Trousers'))
        self.assertNotEqual(_core_semantic_family('Sweatpants'),_core_semantic_family('Joggers'))
        self.assertEqual(_core_semantic_family('Flared Trousers'),_core_semantic_family('Bootcut Pants'))
        self.assertEqual(_core_semantic_family('Womens Trousers'),_core_semantic_family('Trousers for Women'))

    def test_high_stretch_or_verified_compression_enables_yoga_not_waistband(self):
        highstretch={'attributes':{'apparel_fabric_stretch':'High Stretch'}}
        compression={'attributes':{'verified_compression':'High Compression'}}
        just_waist={'attributes':{'fabric_stretchability':'Stretchable','waistband':'Elastic waistband'}}
        self.assertTrue(_yoga_compatible_from_product(highstretch))
        self.assertTrue(_yoga_compatible_from_product(compression))
        self.assertFalse(_yoga_compatible_from_product(just_waist))
        self.assertFalse(_yoga_compatible_from_product({'original_title':'Yoga Stretch Trousers'}))
        self.assertTrue(_candidate_claims_valid('Yoga Pants','UK女士保暖长裤',[],
                         {'thermal','sport_activity','yoga_compatible'},{}))
        self.assertFalse(_candidate_claims_valid('Yoga Pants','UK女士保暖长裤',[],{'thermal'},{}))

    def test_original_amazon_fabric_stretch_columns_are_mapped(self):
        rows=[['Seller SKU','Item Name','Apparel Fabric Stretch','Fabric Stretchability'],
              ['FOO','Example Joggers','High Stretch','Stretchable']]
        layout=recognize_layout(rows,'Template')
        self.assertEqual(layout['columns']['apparel_fabric_stretch'],2)
        self.assertEqual(layout['columns']['fabric_stretchability'],3)

if __name__=='__main__':unittest.main()
