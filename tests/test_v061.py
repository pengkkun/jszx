"""v0.6.1 regression: don't demand arbitrary necklines or erase all category terms."""
import unittest
from pathlib import Path
from unittest.mock import patch
from app.title_contract import keyword_inventory, observed_attribute_inventory, make_contract
from app.copywriter import generate_listing_v060
from app.llm import AIConfig, AIError
from app.keywords import make_keyword
from test_v060 import permitted, candidates
from test_v058 import FRONT, PRODUCT, EVIDENCE, SELECTION


class V061KeywordAndEvidenceTests(unittest.TestCase):
    def test_source_category_ignores_unrelated_coats_and_v_neck(self):
        product={'sku':'S','category':'SWEATSHIRT','attributes':{'site_locale':'en_GB'}}
        evidence={'locale':'en_GB','verified_visual_observations':{
            'collar':'Stand Collar','opening':'Upper Chest Zip','cuffs':'Ribbed Cuffs'},
            'documented_attributes':{'category':'Sweatshirt'}}
        pairs=[('Sweatshirt','core'),('Top','core'),('Pullover','attribute'),
               ('Hoodies','core'),('V Neck','attribute'),('Winter Coat','longtail'),
               ('blanket with sleeves','traffic'),('long sleeve sweatshirt','traffic')]
        rows=[]
        for phrase,kind in pairs:
            item=make_keyword(phrase,'UK 女卫衣词表 / 词根属性');item['kind']=kind;rows.append(item)
        result=keyword_inventory(product,rows,evidence,{})
        terms={x['phrase'] for x in result}
        self.assertTrue({'Sweatshirt','Top','Pullover'}.issubset(terms),terms)
        self.assertFalse({'Hoodies','V Neck','Winter Coat','blanket with sleeves'} & terms,terms)

    def test_no_v_neck_is_invented_from_other_bank_columns(self):
        evidence={'locale':'en_GB','verified_visual_observations':{
            'collar':'Stand Collar','opening':'Short Front Zip'},
            'documented_attributes':{'category':'Sweatshirt'}}
        attrs={x['phrase'] for x in observed_attribute_inventory(evidence)}
        self.assertIn('Stand Collar',attrs)
        self.assertNotIn('V Neck',attrs)
        self.assertNotIn('Hoodie',attrs)

    def test_long_specific_visual_phrase_is_not_discarded(self):
        e={'verified_visual_observations':{'placket':'Short Partial Front Zip With Visible Metal Puller'},
           'documented_attributes':{}}
        self.assertIn('Short Partial Front Zip With Visible Metal Puller',
                      {x['phrase'] for x in observed_attribute_inventory(e)})

    def test_reselection_when_first_longtails_exhaust_keywords(self):
        bad={'allowed_attributes':permitted()['allowed_attributes'], 'allowed_keywords':[]}
        good=permitted()
        response={'mobile_title':FRONT,'extension_groups':candidates(),'uncertainties':[]}
        with patch('app.copywriter.collect_evidence',return_value=EVIDENCE),\
             patch('app.copywriter.select_terms',return_value=SELECTION) as choose,\
             patch('app.title_contract.make_contract',side_effect=[bad,good]) as contract,\
             patch('app.copywriter._prompt_cycle_v060',return_value=response),\
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}):
            title,*_=generate_listing_v060(AIConfig(model='mock'),PRODUCT,[])
        self.assertEqual(len(title),187)
        self.assertEqual(choose.call_count,2)
        self.assertEqual(contract.call_count,2)

    def test_cache_versions_bump_when_visual_rule_changes(self):
        code=Path(__file__).parents[1].joinpath('app/ai_title_v073.py').read_text()
        self.assertIn('v077_single_main_photo_semantic_trimmed_bank_visual_fleece',code)
        self.assertIn('LONGTAIL_CATALOG',code)


if __name__=='__main__':unittest.main()
