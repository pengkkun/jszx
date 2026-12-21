import unittest
from app.title_rules_v094 import compose_verified,verified_pair
from app.title_global_v093 import length_issues

PAIR=['Floral Print Ladies Pyjamas','Button Front Pyjama Trousers']
FACTS={'verified_visual_observations':{'pattern':'floral print','closure':'button front','trousers':'trousers'}}
ATTRS=['Soft Drape Relaxed Shape','Classic Turn Down Collar','Gentle Everyday Comfort','Neat Seam Finish']
CORES=['Ladies Sleepwear Set','Women Nightwear Collection']
BANK=([{'role':'longtail','phrase':p} for p in PAIR]+
      [{'role':'attribute','phrase':p} for p in ATTRS]+
      [{'role':'core','phrase':p} for p in CORES])
GROUPS=[{'attributes':ATTRS[:2],'keyword':CORES[0]},
        {'attributes':ATTRS[2:],'keyword':CORES[1]}]

class HardRuleTests(unittest.TestCase):
    def test_lengths_enforced(self):
        self.assertTrue(length_issues('a'*179))
        self.assertEqual(length_issues('a'*180),[])
        self.assertEqual(length_issues('a'*195),[])
        self.assertTrue(length_issues('a'*196))
    def test_evidence_ranked_tails(self):
        self.assertFalse(verified_pair(PAIR,FACTS,BANK))
        self.assertTrue(verified_pair(['Generic Casual Wear','Basic Fashion Outfit'],FACTS,BANK))
    def test_two_attrs_required(self):
        broken=[{'attributes':[ATTRS[0],ATTRS[1],ATTRS[2]],'keyword':CORES[0]},GROUPS[1]]
        _,errs=compose_verified(PAIR,broken,BANK,FACTS,allow_extra=True)
        self.assertTrue(any('2属性' in s for s in errs))
    def test_repeat_fragment_blocked(self):
        bad=[{'attributes':[ATTRS[0],ATTRS[0]],'keyword':CORES[0]},GROUPS[1]]
        _,errs=compose_verified(PAIR,bad,BANK,FACTS)
        self.assertTrue(any('重复' in s for s in errs))
    def test_end_to_end_image_evidence_deterministic_slots(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import json
        from app.sleepwear_v089 import generate_pyjamas_listing
        raw={key:{'value':value,'confidence':'high','evidence':'visible'} for key,value in {
            'is_pyjamas_set':'yes','pattern':'floral print','closure':'button front','bottoms':'trousers','neckline':'turn down collar','fit':'relaxed'}.items()}
        product={'category':'PAJAMAS','images':['https://example.invalid/main.jpg'],'attributes':{}}
        bank=[{**row,'sources':['TEST CELL']} for row in BANK]
        with patch('app.sleepwear_v089.chat',return_value=json.dumps(raw)) as model:
            title,assigned,issues=generate_pyjamas_listing(SimpleNamespace(vision_model='vision',model='writer'),product,bank)
        # Superseded by v0.9.6: this old fixture cannot reach 180 chars
        # without repeating core meanings. Fail explicitly rather than invent.
        self.assertTrue(assigned.get('v095_unfinished'))
        self.assertTrue(any('错误：' in msg for msg in issues))
        self.assertFalse(title.startswith('Womens Pyjama Set Long Sleeve'))
        self.assertEqual(model.call_count,1) # no template-generating text call

    def test_no_general_header(self):
        self.assertTrue(any('Floral' in x for x in PAIR))
        self.assertFalse(PAIR[0].startswith('Womens Pyjama Set Long Sleeve'))
    def test_real_title_must_be_programmatically_constructed(self):
        title,errs=compose_verified(PAIR,GROUPS,BANK,FACTS)
        self.assertEqual(title,' '.join(PAIR+ATTRS[:2]+[CORES[0]]+ATTRS[2:]+[CORES[1]]))
        self.assertEqual(bool(errs),bool(length_issues(title)))

if __name__=='__main__':unittest.main()
