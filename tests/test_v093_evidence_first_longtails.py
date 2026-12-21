"""v093: prioritise distinctive verified features, not the first generic pair."""
import copy
import json
import unittest
from pathlib import Path
from app.longtail_rank_v093 import pair_quality, prioritize_pairs, recall_specific_tails
from app.longtail_attribute_v093 import extract_attribute_rows,validate_used_extractions
from app.sleepwear_v089 import validate_pyjamas_title, rank_sleepwear_tail_pairs
from app.title_global_v093 import TITLE_MIN,TITLE_MAX,global_title_spec
from app.longtitle import TITLE_MIN as LONGTITLE_MIN,TITLE_MAX as LONGTITLE_MAX
from app.title_v073 import validate_source_provenance

EVIDENCE={'product_type':'UK女卫衣','locale':'en_GB','verified_visual_observations':
          {'sleeves':'Long sleeves','fastening':'Front zip','pockets':'Two front pockets',
           'cuffs':'Ribbed cuffs'},'documented_attributes':{}}
SOURCE='UK女卫衣词表.xlsx / Sheet1!D8'

def bank(phrases):
    return [{'phrase':p,'kind':'longtail','source':[SOURCE],'sources':[SOURCE]} for p in phrases]

class V093DualTailRank(unittest.TestCase):
    def test_late_specific_pair_beats_early_generic_pair(self):
        candidates=[['Womens Casual Sweatshirt','Everyday Trendy Fashion Top'],
                    ['Womens Long Sleeve Sweatshirt','Front Zip Sweatshirt']]
        ordered,diag=prioritize_pairs(candidates,EVIDENCE)
        self.assertEqual(ordered[0],candidates[1])
        self.assertGreater(diag['candidate_pairs_ranked'],1)
        self.assertEqual(pair_quality(candidates[1],EVIDENCE)['coverage'],2)
    def test_reversing_workbook_order_cannot_change_best_pair(self):
        pairs=[['Womens Casual Sweatshirt','Everyday Fashion Top'],
               ['Womens Front Pockets Top','Zip Up Sweatshirt'],
               ['Womens Long Sleeve Top','Ribbed Cuffs Sweatshirt']]
        a,_=prioritize_pairs(pairs,EVIDENCE)
        b,_=prioritize_pairs(list(reversed(pairs)),EVIDENCE)
        self.assertEqual(a[0],b[0]);self.assertGreater(pair_quality(a[0],EVIDENCE)['score'],0)
    def test_unsupported_feature_does_not_outscore_verified_feature(self):
        good=['Long Sleeve Tops','Front Zip Sweatshirt']
        bad=['Silk Hooded Pullover','Everyday Holiday Tops']
        self.assertGreater(pair_quality(good,EVIDENCE)['score'],pair_quality(bad,EVIDENCE)['score'])
    def test_full_bank_recall_finds_distinctive_terms_placed_late(self):
        rows=bank([f'Womens Fashion Everyday Casual Top {i}' for i in range(150)]
                  + ['Womens Long Sleeve Sweatshirt','Front Zip Sweatshirt'])
        hits,audit=recall_specific_tails(rows,EVIDENCE,{'category':'UK女卫衣'},limit=15)
        matched={x['phrase'] for x in hits}
        self.assertIn('Womens Long Sleeve Sweatshirt',matched)
        self.assertIn('Front Zip Sweatshirt',matched)
        self.assertEqual(audit['full_bank_scanned'],152)
    def test_negative_image_evidence_does_not_count_as_support(self):
        facts={'verified_visual_observations':{'hood':'No hood visible','zip':'Front zip'},'documented_attributes':{}}
        self.assertNotIn('hood',pair_quality(['Hooded Sweatshirt','Front Zip Top'],facts)['supported'])

class V093SleepwearTailRanking(unittest.TestCase):
    def test_sleepwear_pair_is_picture_specific(self):
        visual={'sleeves':{'confidence':'high','value':'Long sleeves'},
                'closure':{'confidence':'high','value':'Button down front'},
                'is_pyjamas_set':{'confidence':'high','value':'yes'}}
        rows=[{'role':'longtail','phrase':p} for p in
             ('Womens Casual Pyjamas','Ladies Everyday Pjs',
              'Womens Long Sleeve Pyjama Set','Button Down Pyjamas Women')]
        options,stats=rank_sleepwear_tail_pairs(visual,rows)
        self.assertTrue(options)
        self.assertTrue({'long sleeve','button'}.issubset(set(options[0]['matched_photo_facts'])))
        self.assertEqual(stats['compatible_longtails_scanned'],4)
    def test_low_confidence_cannot_add_visual_facts(self):
        visual={'pattern':{'confidence':'uncertain','value':'Floral print'}}
        rows=[{'role':'longtail','phrase':'Floral Print Nightwear'},
              {'role':'longtail','phrase':'Womens Casual Pyjamas'}]
        options,_=rank_sleepwear_tail_pairs(visual,rows)
        self.assertFalse(options)

class V093ExtractedAttribute(unittest.TestCase):
    def test_exact_multiword_source_fragment_positive_fact(self):
        terms=bank(['Womens Long Sleeve Sweatshirt','Front Pockets Casual Top','Everyday Fashion Sweatshirt'])
        rows=extract_attribute_rows(terms,EVIDENCE,{'category':'UK女卫衣'})
        got={x['phrase'].casefold():x for x in rows}
        self.assertIn('long sleeve',got);self.assertIn('front pockets',got)
        self.assertEqual(got['long sleeve']['derived_from'],terms[0]['phrase'])
        self.assertEqual(got['long sleeve']['source'],[SOURCE])
        self.assertNotIn('everyday',got)
    def test_no_evidence_no_extraction(self):
        terms=bank(['Womens Long Sleeve Sweatshirt'])
        self.assertEqual(extract_attribute_rows(terms,{'verified_visual_observations':{},'documented_attributes':{}},{}),[])
    def test_cannot_reuse_primary_longtail_fragment(self):
        source=bank(['Womens Long Sleeve Sweatshirt'])
        row=extract_attribute_rows(source,EVIDENCE,{'category':'UK女卫衣'})[0]
        assigned={'bank_attribute_terms':[row],'original_longtail_terms':source,
                  'used_bank_attributes':['Long Sleeve'],'evidence':EVIDENCE,
                  'composition_parts':[{'type':'primary_longtail','phrase':'Womens Long Sleeve Sweatshirt'},
                                       {'type':'attribute','phrase':'Long Sleeve'}]}
        self.assertTrue(any('重复占用' in e for e in validate_used_extractions(assigned)))
    def test_source_audit_detects_tampered_derivative(self):
        original=bank(['Womens Long Sleeve Sweatshirt'])
        derived=extract_attribute_rows(original,EVIDENCE,{'category':'UK女卫衣'})[0]
        assigned={'bank_attribute_terms':[copy.deepcopy(derived)],'original_longtail_terms':original,
                  'used_bank_attributes':['Long Sleeve'],'evidence':EVIDENCE,
                  'composition_parts':[{'type':'attribute','phrase':'Long Sleeve'}]}
        self.assertEqual(validate_used_extractions(assigned),[])
        assigned['bank_attribute_terms'][0]['derived_from']='Fabricated Long Sleeve Coat'
        self.assertTrue(validate_used_extractions(assigned))
    def test_source_audit_needs_positive_evidence_for_exact_fragment(self):
        original=bank(['Womens Long Sleeve Sweatshirt'])
        derived=extract_attribute_rows(original,EVIDENCE,{'category':'UK女卫衣'})[0]
        assigned={'bank_attribute_terms':[derived],'original_longtail_terms':original,
                  'used_bank_attributes':['Long Sleeve'],
                  'evidence':{'verified_visual_observations':{'sleeves':'Not visible'},'documented_attributes':{}},
                  'composition_parts':[{'type':'attribute','phrase':'Long Sleeve'}]}
        self.assertTrue(validate_used_extractions(assigned))

class V093GlobalLength(unittest.TestCase):
    def test_unified_min_max(self):
        self.assertEqual((TITLE_MIN,TITLE_MAX),(180,195))
        self.assertEqual((TITLE_MIN,TITLE_MAX),(LONGTITLE_MIN,LONGTITLE_MAX))
        self.assertTrue(global_title_spec()['length_is_global_for_all_categories'])
    def test_sleepwear_checks_same_exact_limits(self):
        facts={'vision_facts':{'is_pyjamas_set':{'value':'yes'}}}
        name='Womens Pyjamas '
        for length,should_error in [(179,True),(180,False),(195,False),(196,True)]:
            title=name+'X'*(length-len(name))
            issues=validate_pyjamas_title(title,facts)
            self.assertEqual(any('统一要求' in x for x in issues),should_error)

if __name__=='__main__':unittest.main()
