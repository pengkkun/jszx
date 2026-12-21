"""v0.7.6: real regressions for keyword soup and 128/152-character failures."""
import unittest
from app.ai_title_v073 import _build_candidates, _plan_all_pairs
from app.compose_v076 import plan_single_pair, phrase_roots
from app.longtail_selection import longtail_pair_errors
from app.title_v073 import _canonical_roots, validate_v073_title
from app.title_v063 import banks_by_role
from app.keywords import make_keyword
from app.ai_title_v065 import TitleDraftError


def item(p,kind='attribute',cat='style'):
    row=make_keyword(p,'UK女卫衣词表.xlsx / 词根属性 / '+cat)
    row.update(phrase=p,kind=kind,subcategory=cat,
               source=['UK女卫衣词表.xlsx / 词根属性 / '+cat+'!A12'])
    return row


class GlobalPlannerRegression(unittest.TestCase):
    def setUp(self):
        self.primary=[item('womens zip sweatshirt','traffic'),item('long sleeve pullover','traffic')]

    def test_hoodies_and_hoodie_share_one_root(self):
        self.assertEqual(_canonical_roots('Hoodie'),_canonical_roots('Hoodies'))
        self.assertIn('hoodie',_canonical_roots('Hoodies'))
        self.assertEqual(_canonical_roots('Women Womens'),{'woman'})
        self.assertIn('sweatshirt',_canonical_roots('Sweatshirts Sweatshirt'))

    def test_pair_cannot_have_consecutive_gender_mentions(self):
        self.assertTrue(longtail_pair_errors('half zip hoodie women',
                                             'womens sweatshirt long sleeve'))
        self.assertEqual(longtail_pair_errors('womens zip sweatshirt',
                                               'long sleeve pullover'),[])

    def test_nonselected_attribute_does_not_lock_roots(self):
        attrs=[item(x) for x in ['Ribbed','Ribbed Collar','Stand Collar','Contrast Piping']]
        cores=[item('Top','core')]
        seq,available,ending=_build_candidates(attrs,cores,[],self.primary,'','en_GB')
        self.assertEqual(ending,'Top')
        self.assertIn('Ribbed Collar',[x['phrase'] for x in available])
        self.assertIn('Ribbed',[x['phrase'] for x in available])
        self.assertIn('Ribbed Collar',[x['phrase'] for x in seq])

    def test_compose_can_find_187ish_without_reusing_keywords(self):
        attrs=[item(x) for x in [
          'Stand Collar','Contrast Piping','Ribbed Cuffs','Curved Hem','Drop Shoulder',
          'Button Placket','Plain Design','Relaxed Fit','Front Pockets','Embroidered Detail',
          'Shirttail Finish','Streetwear Style','Metal Pull Tab','Casual Outings',
          'Thumbhole Detail','Cropped Shape','Buckle Trim','Vintage Inspired']]
        title,front,selected,parts,hero,diagnostic=plan_single_pair(
            self.primary,attrs,[item('Top','core')],[],'','en_GB')
        self.assertTrue(180<=len(title)<=195,(title,diagnostic))
        self.assertTrue(title.endswith('Top'))
        self.assertTrue(diagnostic['valid_length'])
        seen=set(phrase_roots(front))
        for x in parts[2:]:
            r=phrase_roots(x['phrase'])
            self.assertFalse(r&seen,(x,r&seen))
            seen.update(r)
        self.assertEqual(title.casefold().count('womens'),1)

    def test_positive_visual_exact_bank_phrase_is_not_lost_if_ai_omits_it(self):
        from app.ai_title_v073 import _validate_match
        attrs=[item('Ribbed'),item('Half Zip'),item('Pockets')]
        cores=[item('Top','core')]
        tails=[item('womens sweatshirt','traffic'),item('long sleeve pullover','traffic')]
        evidence={'locale':'en_GB','verified_visual_observations':{
            'cuffs':'Ribbed cuffs','closure':'Half Zip front','pockets':'no visible pockets'},
            'documented_attributes':{},'old_title_hints_not_verified':[],
            'seller_description':'','evidence_conflicts':[]}
        answer={'primary_longtails':['womens sweatshirt','long sleeve pullover'],
                'matched_attributes':[], 'matched_core_terms':[{'phrase':'Top'}],
                'supporting_longtails':[]}
        p,a,c,s,h=_validate_match(answer,attrs,cores,tails,evidence,
                                  {'category':'SWEATSHIRT','variant_count':2})
        self.assertIn('Ribbed',[x['phrase'] for x in a])
        self.assertIn('Half Zip',[x['phrase'] for x in a])
        self.assertNotIn('Pockets',[x['phrase'] for x in a])

    def test_negative_quote_cannot_approve_positive_attribute(self):
        from app.ai_title_v073 import _verify_v073_bank_choice
        attrs={ 'pockets':item('Pockets') }
        evidence={'locale':'en_GB', 'verified_visual_observations':{
            'pockets':'no visible pockets'}, 'documented_attributes':{},
            'old_title_hints_not_verified':[], 'seller_description':''}
        self.assertIsNone(_verify_v073_bank_choice('Pockets','no visible pockets',
                                                  attrs,evidence,'en_GB'))

    def test_128_char_candidate_is_never_reported_as_success(self):
        attrs=[item(x) for x in ['Ribbed','Loose','Solid','Casual','Collar','Trendy','Pockets']]
        core=[item(x,'core') for x in ['Sweatshirt','Top','Jumper','Hoodies']]
        title,front,selected,parts,hero,info=plan_single_pair(
            self.primary,attrs,core,[],'','en_GB')
        self.assertFalse(info['valid_length'],(len(title),title,info))
        self.assertLess(len(title),180)
        self.assertNotIn('Sweatshirt',title[len(front):])
        self.assertFalse(title.endswith('Sweatshirt'))

    def test_opening_core_conflict_is_not_ignored(self):
        # The opening already used Sweatshirt; the only final core repeats it.
        attrs=[item(x) for x in ['Ribbed','Solid','Casual','Loose']]
        title,front,selected,parts,hero,stats=plan_single_pair(
            self.primary,attrs,[item('Sweatshirt','core')],[])
        self.assertEqual(title,'')
        self.assertEqual(stats['core_after_opening'],0)
        self.assertFalse(stats['valid_length'])

    def test_pair_alternatives_are_planned_by_feasibility_not_lexical_coverage(self):
        # A longtail pair which consumes 'Top' cannot use it as the ending.
        attrs=[item(x) for x in ['Stand Collar','Contrast Piping','Ribbed Cuffs',
            'Curved Hem','Drop Shoulder','Button Placket','Plain Design',
            'Relaxed Fit','Front Pockets','Embroidered Detail','Shirttail Finish',
            'Streetwear Style','Metal Pull Tab','Casual Outings','Thumbhole Detail']]
        core=[item('Top','core')]
        tails=[item(x,'traffic') for x in ('womens zip sweatshirt','long sleeve pullover',
                                          'womens zip sweatshirt top','long sleeve tops')]
        evidence={'locale':'en_GB','verified_visual_observations':{'visual':'stand collar contrast piping ribbed cuffs'},
                  'documented_attributes':{},'old_title_hints_not_verified':[],
                  'seller_description':'','evidence_conflicts':[]}
        # Bypass evidence filtering here: use the planner itself to prove that
        # an opening containing the ONLY core will not be selected.
        bad=[tails[2],tails[3]]
        b=plan_single_pair(bad,attrs,core,[])
        good=plan_single_pair(tails[:2],attrs,core,[])
        self.assertEqual(b[-1]['core_after_opening'],0)
        self.assertGreater(good[-1]['best_length'],b[-1]['best_length'])


if __name__=='__main__':unittest.main()
