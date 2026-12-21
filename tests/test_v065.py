"""Production-facing tests for v0.6.5 user-confirmed source rules."""
import unittest
from unittest.mock import patch
from app.llm import AIConfig
from app.ai_title_v065 import (
    COPY_MODE_V065, TitleDraftError, _exact_allowed, _candidate_from_response,
    _prompt_v065, generate_listing_v065)
from app.keywords import make_keyword
from app.longtitle import validate_long_title

FRONT = ['womens zip sweatshirt', 'long sleeve pullover top']
ATTRS = ['Ribbed cuffs','Curved hem','Side pockets','Flat shoulder seam',
         'Textured front panel','Contrast decorative stitching',
         'Smooth back finish','Raised fabric pattern','Relaxed silhouette',
         'Wide waistband']
CORES = ['Activewear','Outdoorwear','Clothing','Sportswear','Fashionwear']
GROUPS = [{'attribute1': ATTRS[2*i], 'attribute2': ATTRS[2*i+1],
           'keyword': CORES[i]} for i in range(5)]
EVIDENCE = {'sku': 'STYLE', 'locale':'en_GB',
            'documented_attributes': {'details':'Ribbed cuffs and curved hem'},
            'verified_visual_observations':{'fit':'Relaxed silhouette'}}
PRODUCT = {'sku':'STYLE', 'category':'Sweatshirt', 'attributes':{'site_locale':'en_GB'},
           'images':['test.jpg'], 'member_skus':['STYLE','CHILD']}
SELECTION = {'title_longtails':[{'phrase':t,'sources':['longtail!A1']}
                                 for t in FRONT], 'hero_feature':'', 'uncertainties':[]}


def kw(phrase, kind):
    row = make_keyword(phrase, 'UK女卫衣词表/词根属性')
    row['kind'] = kind
    return row


class V065ModelFirstTests(unittest.TestCase):
    def test_prompt_prohibits_custom_attributes(self):
        with patch('app.ai_title_v065._json_call',return_value={}) as call:
            _prompt_v065(AIConfig(model='mock'),EVIDENCE,SELECTION,
                         [kw(a,'attribute') for a in ATTRS],[kw(k,'core') for k in CORES])
        system, payload = call.call_args.args[1:3]
        self.assertIn('MUST NOT invent', system)
        self.assertTrue(payload['ban_custom_attribute_generation'])
        self.assertEqual(payload['ALLOWED_ATTRIBUTES'], ATTRS)
        self.assertEqual(payload['ALLOWED_CORE_WORDS'], CORES)

    def test_unknown_or_self_made_attribute_is_rejected(self):
        self.assertTrue(_exact_allowed([{'attribute1':'Cotton Softness',
                                         'attribute2':ATTRS[0], 'keyword':CORES[0]}],
                                       [kw(a,'attribute') for a in ATTRS],
                                       [kw(k,'core') for k in CORES]))

    def test_model_supplied_groups_can_be_trimmed_to_188_without_new_words(self):
        bank = [kw(a,'attribute') for a in ATTRS] + [kw(k,'core') for k in CORES] + [kw(t,'longtail') for t in FRONT]
        with patch('app.ai_title_v065.collect_evidence',return_value=EVIDENCE), \
             patch('app.ai_title_v065.select_terms',return_value=SELECTION), \
             patch('app.title_v063.get_core_pool',return_value=[kw(k,'core') for k in CORES]), \
             patch('app.ai_title_v065._prompt_v065',return_value={
                 'mobile_title':' '.join(FRONT), 'extension_groups':GROUPS}) as model, \
             patch('app.ai_title_v065._quality_review',return_value={'pass':True,'unsupported_claims':[]}):
            title, _, assigned, errors = generate_listing_v065(AIConfig(model='mock'),PRODUCT,bank)
        self.assertEqual(len(title),188)
        self.assertFalse([x for x in errors if x.startswith('错误：')])
        self.assertEqual(assigned['copy_mode'],COPY_MODE_V065)
        self.assertEqual(assigned['custom_attributes'],[])
        self.assertEqual(title.split()[-1], 'Fashionwear')
        model.assert_called_once()
        self.assertTrue(all(item['attribute1'] in ATTRS for item in assigned['extension_groups']))

    def test_source_pool_exhaustion_does_not_skip_model_and_keeps_draft(self):
        bank = [kw(t,'longtail') for t in FRONT] + [kw('Side pockets','attribute'),
               kw('Ribbed cuffs','attribute'),kw('Activewear','core')]
        one = {'mobile_title':' '.join(FRONT), 'extension_groups':[
            {'attribute1':'Side pockets','attribute2':'Ribbed cuffs','keyword':'Activewear'}]}
        with patch('app.ai_title_v065.collect_evidence',return_value=EVIDENCE), \
             patch('app.ai_title_v065.select_terms',return_value=SELECTION), \
             patch('app.title_v063.get_core_pool',return_value=[kw('Activewear','core')]), \
             patch('app.ai_title_v065._prompt_v065',return_value=one) as model:
            with self.assertRaises(TitleDraftError) as cm:
                generate_listing_v065(AIConfig(model='mock'),PRODUCT,bank)
        self.assertGreaterEqual(model.call_count,1)
        self.assertIn('Side pockets',cm.exception.candidate['title'])
        self.assertFalse(cm.exception.candidate['assigned']['custom_attributes'])
        self.assertTrue(any('错误：' in x for x in cm.exception.candidate['issues']))

    def test_v065_manual_draft_is_checked_as_strict_slots(self):
        bank_attrs=[kw(a,'attribute') for a in ATTRS]
        bank_cores=[kw(k,'core') for k in CORES]
        result, _ = _candidate_from_response(
            {'mobile_title':' '.join(FRONT),'extension_groups':GROUPS},
            SELECTION,EVIDENCE,bank_attrs,bank_cores,PRODUCT,[])
        self.assertTrue(any('180–195' in x for x in result['issues']))
        self.assertEqual(result['assigned']['copy_mode'],COPY_MODE_V065)

if __name__ == '__main__': unittest.main()

class V065ExportIntegrationTests(unittest.TestCase):
    def test_new_mode_writes_only_g_equivalent_title_and_preserves_h(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from openpyxl import Workbook, load_workbook
        from app.excel_io import export_template
        from app.title_v063 import compile_title
        attrs=[kw(a,'attribute') for a in ATTRS]
        cores=[kw(c,'core') for c in CORES]
        compiled=compile_title(' '.join(FRONT),GROUPS,attrs,cores)
        assert compiled is not None
        assigned={**SELECTION,'copy_mode':COPY_MODE_V065,
                  'mobile_title':compiled['mobile_title'],
                  'extension':compiled['extension'],
                  'extension_groups':compiled['extension_groups'],
                  'allowed_attributes':attrs,'allowed_keywords':cores,
                  'hero_feature':'','evidence':EVIDENCE,'uncertainties':[]}
        with TemporaryDirectory() as d:
            source=Path(d)/'orig.xlsx';target=Path(d)/'done.xlsx'
            book=Workbook();tab=book.active;tab.title='Template'
            tab.append(['settings=contentLanguageTag=en_GB'])
            tab.append([]);tab.append([])
            tab.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            tab.append(['contribution_sku#1.value',
                        'child_parent_sku_relationship#1.parent_sku',
                        'item_name#1.value','item_highlight#1.value'])
            tab.append(['SAMPLE','','Sample title','Sample H'])
            tab.append(['STYLE','','Old parent title','Keep H parent'])
            tab.append(['CHILD','STYLE','Old child title','Keep H child'])
            book.save(source);book.close()
            doc={'sku':'STYLE','title':compiled['title'],'approved':True,
                 'assigned':assigned,'issues':[]}
            with self.assertRaises(ValueError):
                export_template(source,target,[doc],copy_mode='long_title',sync_variations=True)
            out=load_workbook(source)
            self.assertEqual(out.active['D7'].value,'Keep H parent')
            self.assertEqual(out.active['D8'].value,'Keep H child')
            out.close()

class V065SemanticGateTests(unittest.TestCase):
    def test_semantic_failure_never_becomes_clean_approved_title(self):
        from app.title_v063 import compile_title
        attrs=[kw(a,'attribute') for a in ATTRS]
        cores=[kw(c,'core') for c in CORES]
        bank=attrs+cores+[kw(t,'longtail') for t in FRONT]
        composed=compile_title(' '.join(FRONT),GROUPS,attrs,cores)
        selected={**SELECTION}
        with patch('app.ai_title_v065.collect_evidence',return_value=EVIDENCE), \
             patch('app.ai_title_v065.select_terms',return_value=selected), \
             patch('app.title_v063.get_core_pool',return_value=cores), \
             patch('app.ai_title_v065._prompt_v065',return_value={
                 'mobile_title':composed['mobile_title'],
                 'extension_groups':composed['extension_groups']}), \
             patch('app.ai_title_v065._quality_review',return_value={
                 'pass':False,'problems':['Unsupported claim'],
                 'unsupported_claims':['Fabric unsupported']}):
            with self.assertRaises(TitleDraftError) as ctx:
                generate_listing_v065(AIConfig(model='mock'),PRODUCT,bank)
        self.assertTrue(any('错误：AI 语义审校未通过' in x
                            for x in ctx.exception.candidate['issues']))
