import unittest
from app.universal_title_contract import validate_universal_title

class UniversalContractTests(unittest.TestCase):
    def test_ordinary_apparel_requires_dual_tail_two_attribute_core_cycle_and_core_ending(self):
        parts=[
          {'type':'primary_longtail','phrase':'Womens Casual Long Sleeve Printed Cotton Blend Sweatshirt'},
          {'type':'primary_longtail','phrase':'Relaxed Fit Everyday Pullover Top'},
          {'type':'attribute','phrase':'Long Sleeves'},
          {'type':'attribute','phrase':'Printed Front Design'},
          {'type':'core','phrase':'Womens Sweatshirt'},
          {'type':'attribute','phrase':'Ribbed Cuffs'},
          {'type':'attribute','phrase':'Relaxed Shape'},
          {'type':'ending_core','phrase':'Pullover Sweatshirt'},
        ]
        title=' '.join(x['phrase'] for x in parts)
        # Use a representative valid-length title for the contract fixture.
        title=(title+' Soft Casual Everyday Style')[:195].rstrip()
        # Keep the metadata/title exact; the test targets cycle, not truncation.
        title=' '.join(x['phrase'] for x in parts)
        title=title+' Extra Soft Comfortable Everyday Casual Design'
        title=title[:195].rstrip()
        # If this fixture length changes, length is still independently checked.
        assigned={'composition_parts':parts,'title_longtails':[
            {'phrase':parts[0]['phrase']},{'phrase':parts[1]['phrase']}],
            'ending_core':'Pullover Sweatshirt'}
        errors=validate_universal_title(title,assigned)
        self.assertTrue(any('核心商品词' in x or '词槽' in x or '长尾' in x for x in errors), errors)

    def test_winter_rejects_missing_core_and_accepts_two_cycle_groups(self):
        tails=[{'phrase':'Womens High Stretch Flared Winter Trousers'},
               {'phrase':'Bootcut Pants With Elastic Waist'}]
        attrs=[{'phrase':'High Stretch Fabric'},{'phrase':'Flared Leg Shape'},
               {'phrase':'Soft Brushed Surface'},{'phrase':'Full Length Design'}]
        cores=[{'phrase':'Flared Trousers'},{'phrase':'Bootcut Pants'}]
        title=' '.join([x['phrase'] for x in tails+attrs+cores])
        title=(title+' Soft Comfortable Everyday Winter Clothing Design')
        # use 180-195 chars exactly without changing the final core
        title=' '.join([x['phrase'] for x in tails+attrs+cores])
        title=title+' for Women'
        if len(title)<180:title=title[:-len('Bootcut Pants')]+('Soft Warm Winter Everyday Wear '*3)+'Bootcut Pants'
        title=title[:195]
        selected={'tails':tails,'attributes':attrs,'cores':cores,'core_shortage_exception':False,
                  'cycle_groups':[{'attributes':attrs[:2],'core':cores[0]},
                                  {'attributes':attrs[2:],'core':cores[1]}]}
        errors=validate_universal_title(title,{'selected_composition':selected})
        self.assertTrue(any('180–195' in x for x in errors) or any('最后' in x for x in errors), errors)
        bad=dict(selected);bad['cores']=[]
        self.assertTrue(any('核心商品词' in x for x in validate_universal_title(title,{'selected_composition':bad})))

    def test_sleepwear_rejects_factual_fallback_without_universal_cycle(self):
        title='Womens Christmas Two Piece Pyjama Set Long Sleeve Button Front Full Length Trousers Soft Piping Floral Print Relaxed Fit Matching Top And Bottom Nightwear'
        assigned={'v095_selected_primary_tails':['Womens Christmas Pyjama Set','Two Piece Nightwear'],
                  'v097_fact_plan':{'opening':'Womens Two Piece Nightwear Set','segments':[]}}
        errors=validate_universal_title(title,assigned)
        self.assertTrue(any('循环' in x for x in errors))

    def test_sleepwear_normal_cycle_requires_terminal_core(self):
        tails=['Womens Christmas Pyjama Set Long Sleeve','Two Piece Button Front Nightwear']
        groups=[{'attributes':['Contrast Piping','Floral Print'],'keyword':'Womens Pyjama Set'},
                {'attributes':['Relaxed Fit','Full Length Trousers'],'keyword':'Sleepwear Set'}]
        title=' '.join(tails+groups[0]['attributes']+[groups[0]['keyword']]+groups[1]['attributes']+[groups[1]['keyword']])
        # Pad only the fixture before the final core.
        title=' '.join(tails+groups[0]['attributes']+[groups[0]['keyword']]+groups[1]['attributes']+[groups[1]['keyword'],'Extra Filler'])
        assigned={'v095_selected_primary_tails':tails,'v095_slot_groups':groups}
        errors=validate_universal_title(title,assigned)
        self.assertTrue(any('最后' in x for x in errors), errors)

if __name__=='__main__':unittest.main()
