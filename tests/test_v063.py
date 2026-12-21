"""v0.6.3 new production contract: two attrs and one *real* core word."""
import unittest
from app.keywords import make_keyword
from app.title_v063 import (COPY_MODE_V063,banks_by_role,compile_title,
    validate_title,generate_local_candidates,get_verified_attribute_pool,get_core_pool)
from app.longtitle import validate_long_title
from app.locales import roots

FRONT='womens zip sweatshirt long sleeve pullover top'
ATTRS=[
    'Ribbed cuffs','Curved hem','Metal pull tab','Stand collar','Side pockets',
    'Soft surface','Relaxed fit','Button fastening','Collared neckline',
    'Tonal stitching','Smooth front panel','Straight cut','Waffle texture',
    'Loose silhouette','Solid colour','Decorative seam','Wide waistband',
    'Flat shoulder seam','Textured panel','Elastic cuffs']
CORES=['Activewear','Outdoorwear','Fashionwear','Sportswear','Clothing']


def sourced(phrase,kind,loc='词根属性!A2'):
    item=make_keyword(phrase,loc)
    item['kind']=kind
    item['sources']=[loc]
    return item

class V063SlotTests(unittest.TestCase):
    def test_roles_never_mix(self):
        rows=[sourced('Sweatshirt','core'),sourced('Cotton','attribute'),
              sourced('womens zip sweatshirt','traffic'),sourced('jumper women','hot'),
              sourced('long sleeve pullover top','longtail'),
              sourced('oversized casual sweatshirt','amazon_suggest')]
        bank=banks_by_role(rows)
        self.assertEqual([r['phrase'] for r in bank['core']],['Sweatshirt'])
        self.assertEqual([r['phrase'] for r in bank['attribute']],['Cotton'])
        self.assertEqual(len(bank['longtails']),4)
        self.assertEqual(bank['core'][0]['source'],['词根属性!A2'])

    def test_valid_two_attribute_cycles_187_range(self):
        groups=generate_local_candidates(FRONT,ATTRS,CORES,limit=300)
        self.assertTrue(groups)
        result=compile_title(FRONT,groups,ATTRS,CORES)
        self.assertIsNotNone(result)
        self.assertTrue(180<=len(result['title'])<=195)
        self.assertNotIn(',',result['title'])
        self.assertEqual(result['extension'], ' '.join(
            x for g in result['extension_groups'] for x in
            (g['attribute1'],g['attribute2'],g['keyword'])))
        self.assertTrue(result['title'].endswith(result['ending_keyword']))
        self.assertFalse(validate_title(result['mobile_title'],result['extension'],
            result['extension_groups'],ATTRS,CORES))
        self.assertGreaterEqual(len(result['extension_groups']),1)

    def test_refuse_hidden_extra_attribute_and_comma(self):
        groups=generate_local_candidates(FRONT,ATTRS,CORES,limit=300)
        result=compile_title(FRONT,groups,ATTRS,CORES)
        self.assertTrue(validate_title(FRONT,result['extension']+' Waffle texture',
            result['extension_groups'],ATTRS,CORES))
        self.assertTrue(validate_title(FRONT,result['extension']+',',
            result['extension_groups'],ATTRS,CORES))

    def test_traffic_must_not_enter_core_slot(self):
        real=sourced('Activewear','core');traffic=sourced('womens sportswear','traffic')
        group={'attribute1':'Ribbed cuffs','attribute2':'Curved hem','keyword':'womens sportswear'}
        from app.title_v063 import check_group
        self.assertIsNone(check_group(group,{x.lower() for x in ATTRS},{'activewear'},roots(FRONT),'en_GB'))

    def test_reject_repeated_root(self):
        group={'attribute1':'Ribbed cuffs','attribute2':'Curved hem','keyword':'Sweatshirt'}
        from app.title_v063 import check_group
        self.assertIsNone(check_group(group,{x.lower() for x in ATTRS},{'sweatshirt'},roots(FRONT),'en_GB'))

    def test_short_title_not_padded_or_approved(self):
        single={'attribute1':'Ribbed cuffs','attribute2':'Curved hem','keyword':'Activewear'}
        self.assertIsNone(compile_title(FRONT,[single],ATTRS,CORES))

    def test_current_validator_checks_order_and_source(self):
        result=compile_title(FRONT,generate_local_candidates(FRONT,ATTRS,CORES),ATTRS,CORES)
        product={'sku':'P','images':['photo'],'attributes':{'site_locale':'en_GB'}}
        selected=[{'phrase':'womens zip sweatshirt'},{'phrase':'long sleeve pullover top'}]
        assigned={'copy_mode':COPY_MODE_V063,'title_longtails':selected,
                  'hero_feature':'zip','extension_groups':result['extension_groups'],
                  'allowed_attributes':ATTRS,'allowed_keywords':CORES}
        issues=validate_long_title(product,result['title'],assigned,[],
            result['mobile_title'],result['extension'])
        self.assertEqual([x for x in issues if x.startswith('错误：')],[],issues)
        tampered=result['title'].replace(result['extension_groups'][0]['attribute1'], 'Fabric composition')
        issues=validate_long_title(product,tampered,assigned,[],
            result['mobile_title'],result['extension'])
        self.assertTrue(any(x.startswith('错误：') for x in issues))

    def test_real_xlsx_optional(self):
        from pathlib import Path
        file=Path('/mnt/data/UK女卫衣词表.xlsx')
        if not file.is_file():self.skipTest('Sample workbook absent')
        from app.excel_io import import_keywords
        rows=import_keywords(file)
        bank=banks_by_role(rows)
        self.assertGreater(len(bank['longtails']),100)
        self.assertGreater(len(bank['attribute']),100)
        self.assertEqual(len(bank['core']),20)
        self.assertEqual(bank['core'][0]['source'][0].split('!')[-1],'A2')

if __name__=='__main__':unittest.main()

# Stage-level dry run with mocked API responses; no API key/real image is used.
class V063PipelineTests(unittest.TestCase):
    def test_generation_runs_new_core_only_pipeline(self):
        from unittest.mock import patch
        from app.copywriter import generate_listing_v063
        from app.llm import AIConfig
        product={'sku':'P01','category':'SWEATSHIRT','images':['photo'],
                 'attributes':{'site_locale':'en_GB'}}
        evidence={'locale':'en_GB','documented_attributes':{'item_type':'Sweatshirt'},
                  'verified_visual_observations':{'cuffs':'Ribbed cuffs'}}
        selected={'title_longtails':[{'phrase':'womens zip sweatshirt','sources':['a']},
                                    {'phrase':'long sleeve pullover top','sources':['b']}],
                  'hero_feature':'Zip','uncertainties':[]}
        fake_bank=[sourced('Activewear','core'),sourced('womens zip sweatshirt','longtail'),
                   sourced('long sleeve pullover top','traffic')]
        with patch('app.copywriter.collect_evidence',return_value=evidence),\
             patch('app.copywriter.select_terms',return_value=selected),\
             patch('app.title_v063.get_verified_attribute_pool',return_value=[{'phrase':x} for x in ATTRS]),\
             patch('app.title_v063.get_core_pool',return_value=[{'phrase':x} for x in CORES]),\
             patch('app.copywriter._prompt_cycle_v063',return_value={
                 'mobile_title':FRONT,'extension_groups':generate_local_candidates(FRONT,ATTRS,CORES),
                 'uncertainties':[]}) as call,\
             patch('app.copywriter._quality_review',return_value={'pass':True,'unsupported_claims':[]}):
            title,_,assigned,issues=generate_listing_v063(AIConfig(model='mock'),product,fake_bank)
        self.assertTrue(180<=len(title)<=195,title)
        self.assertEqual(assigned['copy_mode'],COPY_MODE_V063)
        self.assertFalse([i for i in issues if i.startswith('错误：')],issues)
        call.assert_called_once()
