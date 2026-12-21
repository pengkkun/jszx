"""Tests for hidden/full vocabulary passing and semantic source evidence."""
import unittest
from unittest.mock import patch
from app.ai_title_v071 import (_approve_bank_attributes, _expand_writer_attributes,
                                  _writer, _verify_bank_choice)
from app.title_v063 import banks_by_role
from app.keywords import make_keyword
from app.llm import AIConfig
from app.stage_cache import CACHE_VERSION


def word(p, kind='attribute'):
    row=make_keyword(p,'UK女卫衣词表.xlsx / 词根属性')
    row['kind']=kind
    return row


class BankVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.cfg=AIConfig(model='mock')
        self.facts={'locale':'en_GB','verified_visual_observations':{
            'texture':'raised vertical ridges on the front',
            'neckline':'stand-up high neckline',
            'pocket':'no visible pockets',
            'material_guess':'Cotton fabric',
        },'documented_attributes':{}}

    def test_semantic_synonym_is_not_blocked_by_different_spelling(self):
        with patch('app.ai_title_v071._json_call',return_value={
            'supported':[{'phrase':'Ribbed','evidence_quote':'raised vertical ridges'}]}):
            rows=_approve_bank_attributes(self.cfg,self.facts,[word('Ribbed')],'en_GB')
        self.assertEqual([r['phrase'] for r in rows],['Ribbed'])

    def test_visual_cotton_does_not_prove_fibre_content(self):
        with patch('app.ai_title_v071._json_call',return_value={
            'supported':[{'phrase':'Cotton','evidence_quote':'Cotton fabric'}]}):
            rows=_approve_bank_attributes(self.cfg,self.facts,[word('Cotton')],'en_GB')
        self.assertEqual(rows,[])

    def test_negative_visual_notes_do_not_prove_product_feature(self):
        with patch('app.ai_title_v071._json_call',return_value={
            'supported':[{'phrase':'Pockets','evidence_quote':'pockets'}]}):
            rows=_approve_bank_attributes(self.cfg,self.facts,[word('Pockets')],'en_GB')
        self.assertEqual(rows,[])

    def test_writer_receives_full_attribute_catalog_not_only_six_approved(self):
        bank=[word('Ribbed'),word('Collar'),word('Solid'),word('Casual'),word('Loose'),
              word('Button Down'),word('Pockets'),word('Half Zip'),word('Curved Hem')]
        selected=[bank[0],bank[1]]
        selection={'title_longtails':[{'phrase':'womens zip sweatshirt'},
                                      {'phrase':'long sleeve pullover'}]}
        with patch('app.ai_title_v071._json_call',return_value={'feasible':False}) as mock:
            _writer(self.cfg,selection,self.facts,selected,[word('Top','core')],[], '',None,
                    attribute_catalog=bank)
        payload=mock.call_args.args[2]
        self.assertEqual(len(payload['ATTRIBUTE_BANK']),2)
        self.assertEqual(len(payload['FULL_ATTRIBUTE_CATALOG']),9)
        self.assertIn('Curved Hem',payload['FULL_ATTRIBUTE_CATALOG'])

    def test_writer_rescue_can_add_catalog_original_with_positive_quote(self):
        bank=[word('Ribbed'),word('Collar')]
        res={'attribute_evidence':[{'phrase':'Ribbed','evidence_quote':'raised vertical ridges'}]}
        approved=[]
        matched=_expand_writer_attributes(self.facts,bank,approved,res,'en_GB')
        self.assertEqual([x['phrase'] for x in matched],['Ribbed'])

    def test_writer_rescue_refuses_fictitious_or_uncited_terms(self):
        bank=[word('Ribbed'),word('Cotton'),word('Pockets')]
        res={'attribute_evidence':[{'phrase':'Imaginary Neckline','evidence_quote':'stand-up high neckline'},
            {'phrase':'Cotton','evidence_quote':'Cotton fabric'},
            {'phrase':'Pockets','evidence_quote':'pockets'}]}
        matched=_expand_writer_attributes(self.facts,bank,[],res,'en_GB')
        self.assertEqual(matched,[])

    def test_roles_are_preserved_and_cache_is_versioned(self):
        bank=banks_by_role([word('Ribbed'),word('Top','core'),word('long sleeve pullover','traffic')])
        self.assertEqual(len(bank['attribute']),1)
        self.assertEqual(len(bank['core']),1)
        self.assertEqual(len(bank['longtails']),1)
        self.assertIn('v073',CACHE_VERSION)

if __name__=='__main__':unittest.main()

class SelectorVisibilityTests(unittest.TestCase):
    def test_selection_can_expose_more_than_48_longtails_and_all_attributes(self):
        from unittest.mock import patch
        from app.copywriter import select_terms
        longtails=[word('womens zip sweatshirt','traffic'),
                   word('long sleeve sweatshirt','traffic')]
        longtails += [word(f'womens sweatshirt style {i} long sleeve','traffic') for i in range(90)]
        attrs=[word(f'Attribute {i}','attribute') for i in range(60)]
        cores=[word('Top','core')]
        evidence={'sku':'P5','locale':'en_GB','vision_product_name':'Zip Sweatshirt Women',
                  'verified_visual_observations':{'neck':'zip collar'},
                  'documented_attributes':{}}
        product={'sku':'P5','category':'UK女卫衣','attributes':{'site_locale':'en_GB'},'images':[]}
        return_data={'title_longtails':[{'phrase':'womens zip sweatshirt'},
                                        {'phrase':'long sleeve sweatshirt'}]}
        with patch('app.copywriter._json_call',return_value=return_data) as request:
            select_terms(AIConfig(model='mock'),product,longtails+attrs+cores,
                         evidence,relaxed_core_planning=True)
        payload=request.call_args.args[2]
        self.assertGreater(len(payload['longtail_shortlist']),48)
        self.assertEqual(len(payload['attribute_shortlist']),60)
        self.assertEqual(payload['bank_role_counts']['attributes'],60)

    def test_chinese_sweatshirt_bank_rejects_raincoat_longtail(self):
        from app.title_contract import _keyword_matches_confirmed_product
        product={'category':'UK女卫衣'}
        evidence={'verified_visual_observations':{'name':'Half Zip Sweatshirt'},
                  'documented_attributes':{}}
        self.assertFalse(_keyword_matches_confirmed_product(product,evidence,'Womens Raincoat Long Sleeve'))
        self.assertTrue(_keyword_matches_confirmed_product(product,evidence,'Womens Sweatshirt Long Sleeve'))
