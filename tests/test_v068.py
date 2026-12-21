"""v0.6.8 user regression: prohibit free-form image captions and overlength."""
import unittest
from unittest.mock import patch
from app.title_v068 import (COPY_MODE_V068,title_case_en,first_window,
    style_problems,bounded_groups,validate_bank_title)
from app.ai_title_v068 import (_make_evidence_attributes,_front,
    generate_listing_v068,_writer_prompt,_from_groups)
from app.longtitle import validate_long_title
from app.ai_title_v065 import TitleDraftError
from app.llm import AIConfig
from app.keywords import make_keyword


def kw(s,kind):
    row=make_keyword(s,'UK女卫衣词表/词根属性');row['kind']=kind
    return row

ATTRS=['Ribbed cuffs','Curved hem','Side pockets','Textured front panel',
        'Contrast decorative stitching','Smooth back finish','Raised fabric pattern',
        'Relaxed silhouette','Wide waistband','Dropped shoulders',
        'Decorative side seams','Short front closure','High stand collar',
        'Double stitched edging']
CORE=kw('Top','core')
SELECTION={'title_longtails':[{'phrase':'womens zip sweatshirt', 'sources':['bank!A63']},
                              {'phrase':'long sleeve pullover', 'sources':['bank!A28']}],
           'hero_feature':'short visible extent with contrast', 'uncertainties':[]}
EVIDENCE={'sku':'PARENT','locale':'en_GB',
          'verified_visual_observations':{'features':', '.join(ATTRS)},
          'documented_attributes':{}}
PRODUCT={'sku':'PARENT','member_skus':['PARENT','C1'],'variant_count':2,
         'category':'UK女卫衣','attributes':{'site_locale':'en_GB'},'images':['photo.jpg']}

class V068NoFakeHeroTests(unittest.TestCase):
    def test_custom_visual_description_never_becomes_hero(self):
        opening=_front(SELECTION,'en_GB',EVIDENCE,[])
        self.assertNotIn('Visible',opening)
        self.assertNotIn('Contrast',opening)
        self.assertEqual(opening,title_case_en('womens zip sweatshirt long sleeve pullover'))

    def test_hero_is_whole_bank_phrase_and_never_cut(self):
        bank=[kw('High stand collar','attribute')]
        first=first_window('womens zip sweatshirt long sleeve pullover',bank)
        self.assertTrue(first.endswith('High stand collar'))
        short_room='A'*71
        self.assertEqual(first_window(short_room,bank),short_room)

    def test_no_custom_attributes_api_or_cache(self):
        with patch('app.ai_title_v068.support_bank_attributes',return_value=[kw('Ribbed cuffs','attribute')]) as verify:
            with patch('app.copywriter._prompt_custom_attributes_v064',side_effect=AssertionError('should never run')):
                items,custom=_make_evidence_attributes(AIConfig(model='mock'),EVIDENCE,
                                [kw('Ribbed cuffs','attribute')],[CORE],SELECTION,None)
        self.assertEqual([x['phrase'] for x in items],['Ribbed cuffs'])
        self.assertEqual(custom,[])

    def test_observational_notes_and_dangling_hero_rejected(self):
        g=[{'attributes':['Short visible extent','Soft'],'keyword':'Top'}]
        self.assertTrue(style_problems('Womens Zip Sweatshirt With Contrast',g,
                    'Womens Zip Sweatshirt With Contrast Short Visible Extent Soft Top'))

    def test_title_case_is_consistent_and_apostrophe_safe(self):
        self.assertEqual(title_case_en("women's ribbed sweatshirt with pockets"),
                         "Women's Ribbed Sweatshirt With Pockets")

    def test_no_four_adjectives_piled_up(self):
        g=[{'attributes':['Casual','Comfortable','Soft','Loose','Solid'],'keyword':'Top'}]
        self.assertTrue(any('连续堆叠' in x or '孤立形容词' in x for x in
             style_problems('Womens Zip Sweatshirt',g,'Womens Zip Sweatshirt Casual Comfortable Soft Loose Solid Top')))

    def test_forged_attribute_rejected_even_if_evidence_claims_it(self):
        g=[{'attributes':['Ribbed cuffs','short visible extent'],'keyword':'Top'}]
        p,_=validate_bank_title('Womens Zip Sweatshirt','Ribbed cuffs short visible extent Top',
                        g,[kw(x,'attribute') for x in ATTRS],[CORE],
                        [kw(x,'attribute') for x in ATTRS])
        self.assertTrue(any('不在当前品类词库' in x for x in p),p)

    def test_187_char_keyword_pile_is_rejected_even_if_bank_words(self):
        from app.title_v067 import plan_title
        bank=[kw(x,'attribute') for x in ATTRS]
        front=_front(SELECTION,'en_GB',EVIDENCE,bank)
        plan=plan_title(front,bank,[CORE],'en_GB')
        self.assertIsNotNone(plan)
        self.assertEqual(len(plan['title']),187)
        d=_from_groups(plan['extension_groups'],SELECTION,PRODUCT,EVIDENCE,
                       bank,[CORE],source_attrs=bank)
        self.assertTrue(any('超过6个属性' in x for x in d['issues'] if x.startswith('错误：')),d['issues'])

    def test_six_verified_bank_attributes_can_form_in_range_draft(self):
        from app.title_v067 import canonical
        bank=[kw(x,'attribute') for x in ATTRS]
        g=[{'attributes':['Ribbed cuffs','Textured front panel',
             'Contrast decorative stitching','Smooth back finish',
             'Raised fabric pattern','Relaxed silhouette'], 'keyword':'Top'}]
        d=_from_groups(g,SELECTION,PRODUCT,EVIDENCE,bank,[CORE],source_attrs=bank)
        self.assertEqual(len(d['title']),181)
        self.assertFalse([x for x in d['issues'] if x.startswith('错误：')],d['issues'])
        self.assertEqual(d['title'],title_case_en(d['title']))

    def test_new_mode_export_parent_and_child_but_not_legacy(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from openpyxl import Workbook,load_workbook
        from app.excel_io import export_template
        bank=[kw(x,'attribute') for x in ATTRS]
        g=[{'attributes':['Ribbed cuffs','Textured front panel',
             'Contrast decorative stitching','Smooth back finish',
             'Raised fabric pattern','Relaxed silhouette'],'keyword':'Top'}]
        d=_from_groups(g,SELECTION,PRODUCT,EVIDENCE,bank,[CORE],source_attrs=bank)
        self.assertFalse([x for x in d['issues'] if x.startswith('错误：')])
        d['assigned']['semantic_review']={'pass':True,'unsupported_claims':[],'problems':[]}
        with TemporaryDirectory() as directory:
            source=Path(directory)/'original.xlsx';output=Path(directory)/'new.xlsx'
            w=Workbook();tab=w.active;tab.title='Template'
            tab.append(['settings=contentLanguageTag=en_GB']);tab.append([]);tab.append([])
            tab.append(['SKU','Parent SKU','Item Name','Item Highlight'])
            tab.append(['contribution_sku#1.value','child_parent_sku_relationship#1.parent_sku',
                        'item_name#1.value','item_highlight#1.value'])
            tab.append(['SAMPLE','','Example','Example H'])
            tab.append(['PARENT','','Old title','Keep parent H'])
            tab.append(['C1','PARENT','Old child','Keep child H'])
            w.save(source);w.close()
            # v0.7.0 intentionally blocks ALL old v0.6.8 approvals.
            # A passing historical semantic flag does not certify new rules.
            with self.assertRaises(ValueError):
                export_template(source,output,[{'sku':'PARENT','title':d['title'],
                                  'assigned':d['assigned'],'issues':d['issues'],
                                  'approved':True}],copy_mode='long_title',sync_variations=True)

    def test_no_overlimit_title_emitted_even_as_draft(self):
        front='Womens Zip Sweatshirt Long Sleeve Pullover'
        g=[{'attributes':ATTRS,'keyword':'Top'}]
        trimmed=bounded_groups(g,front)
        from app.title_v067 import canonical
        self.assertTrue(trimmed)
        self.assertLessEqual(len(front+' '+canonical(trimmed)),195)
        self.assertEqual(trimmed[-1]['keyword'],'Top')

    def test_real_title_rechecks_hard_limit_and_source(self):
        groups=[{'attributes':['Ribbed cuffs','Curved hem'],'keyword':'Top'}]
        d=_from_groups(groups,SELECTION,PRODUCT,EVIDENCE,
                     [kw(x,'attribute') for x in ATTRS],[CORE],
                     source_attrs=[kw(x,'attribute') for x in ATTRS])
        self.assertIsNotNone(d)
        self.assertTrue(any('180' in x for x in d['issues'] if x.startswith('错误：')))
        self.assertEqual(d['assigned']['copy_mode'],COPY_MODE_V068)

    def test_model_short_or_long_cannot_bypass_validator(self):
        attrs=[kw(x,'attribute') for x in ATTRS]
        invalid={'extension_groups':[{'attributes':['short visible extent','Soft'], 'keyword':'Top'}]}
        with patch('app.ai_title_v068.collect_evidence',return_value=EVIDENCE),\
             patch('app.ai_title_v068.select_terms',return_value=SELECTION),\
             patch('app.ai_title_v068._writer_prompt',return_value=invalid),\
             patch('app.ai_title_v068._quality_review_v068',return_value={'pass':False,'problems':['Keyword soup'],'unsupported_claims':[]}):
            with self.assertRaises(TitleDraftError) as ex:
                generate_listing_v068(AIConfig(model='mock'),PRODUCT,attrs+[CORE,
                                  kw('womens zip sweatshirt','longtail'),
                                  kw('long sleeve pullover','longtail')])
        self.assertTrue(any(x.startswith('错误：') for x in ex.exception.candidate['issues']))

if __name__=='__main__':unittest.main()
