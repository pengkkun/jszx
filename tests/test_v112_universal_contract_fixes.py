import unittest
from app.category_scope import scope_product
from app.category_engine_v091 import PYJAMAS_CATEGORY
from app.compose_v076 import plan_single_pair
from app.title_rules_v095 import compose
from app.sleepwear_v089 import validate_pyjamas_title

class SelectedCategoryAuthority(unittest.TestCase):
    def test_selected_sleepwear_category_overrides_broad_marketplace_type(self):
        product={'sku':'SKU-1','category':'PANTS','attributes':{},'images':['https://example.invalid/a.jpg']}
        rows=[
            {'phrase':'Womens Christmas Pyjama Set','kind':'longtail','placements':[{'category':PYJAMAS_CATEGORY,'major':'longtail'}]},
            {'phrase':'Two Piece Pyjamas','kind':'longtail','placements':[{'category':PYJAMAS_CATEGORY,'major':'longtail'}]},
        ]
        item,scoped=scope_product(product,rows,[PYJAMAS_CATEGORY],'en_GB')
        self.assertEqual(item['selected_keyword_category'],PYJAMAS_CATEGORY)
        self.assertEqual(item['category_selection_source'],'user_selected_keyword_category')
        self.assertEqual(len(scoped),2)

class StrictCycle(unittest.TestCase):
    def test_supporting_longtails_cannot_occupy_cycle_slots(self):
        primary=[{'phrase':'Womens Ribbed Knit Set'},{'phrase':'Wide Leg Lounge Trousers'}]
        attrs=[{'phrase':'Long Sleeves','priority':1},{'phrase':'Front Zip','priority':1}]
        cores=[{'phrase':'Pyjama Set','priority':1}]
        supports=[{'phrase':'Side Pockets Lounge Wear','priority':1}]
        title,front,selected,parts,hero,stats=plan_single_pair(
            primary,attrs,cores,supports,locale='en_GB',verified_evidence=None,
            dynamic_core_count=True,v085=True)
        self.assertFalse(any(x['type']=='longtail' for x in parts))

    def test_sleepwear_composer_rejects_comma_separator(self):
        bank=[
            {'phrase':'Womens Christmas Pyjama Set','role':'longtail'},
            {'phrase':'Two Piece Pyjamas','role':'longtail'},
            {'phrase':'Long Sleeves','role':'attribute'},
            {'phrase':'Button Front','role':'attribute'},
            {'phrase':'Pyjama Set','role':'core'},
        ]
        evidence={'verified_visual_observations':{'theme':'Christmas print','piece_count':'two pieces'}}
        title,issues=compose(['Womens Christmas Pyjama Set','Two Piece Pyjamas'],
            [{'attributes':['Long Sleeves','Button Front'],'keyword':'Pyjama Set'}],bank,evidence,
            tail_separator=', ')
        self.assertTrue(any('空格' in x for x in issues))

    def test_sleepwear_validator_flags_punctuation_and_keeps_length_gate(self):
        title='Womens Christmas Two Piece Pyjama Set, Long Sleeves Button Front ' + ' '.join(['Soft Lounge Trousers']*8)
        assigned={'vision_facts':{},'documented_facts':{},'v098_category_review_required':True}
        issues=validate_pyjamas_title(title,assigned)
        self.assertTrue(any('空格连接' in x for x in issues))

if __name__=='__main__':unittest.main()
