"""Contract tests: standard outranks exception; cores come from full roster.

Synthetic titles here test the mechanics only. A real product still needs
separate high-confidence visual and keyword-source validation.
"""
import copy
import unittest
from app.two_stage_format_v117 import audit, reconstruct, distinct_core_pool
from app.universal_title_contract import validate_universal_title
from app.winter_bottoms_v101 import _core_semantic_family, _verified_core_shortage

TAILS = ['Womens Outdoor Winter Trousers','Full Length Snow Pants']
GROUPS = [
    {'attributes':['Elastic Waist','Side Zip Hems'],'core':'Womens Trousers'},
    {'attributes':['Front Pockets','Rear Zip Pocket'],'core':'Snow Trousers'},
    {'attributes':['Straight Legs','Full Length Hem'],'core':'Outdoor Bottoms'},
]

# A simple abstract synonym policy for this isolated contract test.
def identity(text):
    return text.casefold().strip()

class TwoStageContractTests(unittest.TestCase):
    def test_n_equals_three_strict_structure_187_chars(self):
        title=reconstruct(TAILS,GROUPS)
        self.assertEqual(len(title),187)
        result=audit(title,TAILS,GROUPS,mode='standard',family=identity)
        self.assertTrue(result.ok,result.errors)
        self.assertEqual(result.core_count,3)

    def test_standard_never_allows_a_third_attribute_before_any_core(self):
        groups=copy.deepcopy(GROUPS)
        groups[0]['attributes'].append('Extra Verified Detail')
        result=audit(reconstruct(TAILS,groups),TAILS,groups,mode='standard')
        self.assertTrue(any('恰好两属性' in x for x in result.errors),result.errors)

    def test_second_group_cannot_be_exception(self):
        groups=copy.deepcopy(GROUPS)
        groups[1]['attributes'].append('Extra Verified Detail')
        result=audit(reconstruct(TAILS,groups),TAILS,groups,
                     mode='exception',family=identity,
                     available_cores=[g['core'] for g in GROUPS],
                     authoritative_roster=True,search_exhausted=True)
        self.assertTrue(any('第2组' in x for x in result.errors),result.errors)

    def test_exception_needs_all_usable_cores_and_completed_standard_search(self):
        groups=copy.deepcopy(GROUPS[:2])
        groups[-1]['attributes'].extend(['Visible Belt Loops','Secure Button Front','Full Length Seams'])
        title=reconstruct(TAILS,groups)
        # A writer cannot justify shortage just by writing a shorter draft.
        result=audit(title,TAILS,groups,mode='exception',family=identity,
            available_cores=[g['core'] for g in GROUPS],
            authoritative_roster=True,search_exhausted=True,standard_candidates=0)
        self.assertTrue(any('尚未使用' in x for x in result.errors),result.errors)
        result=audit(title,TAILS,groups,mode='exception',family=identity,
            available_cores=[g['core'] for g in groups],
            authoritative_roster=True,search_exhausted=False,standard_candidates=0)
        self.assertTrue(any('未全部穷尽' in x for x in result.errors),result.errors)
        result=audit(title,TAILS,groups,mode='exception',family=identity,
            available_cores=[g['core'] for g in groups],
            authoritative_roster=True,search_exhausted=True,standard_candidates=1)
        self.assertTrue(any('标准候选' in x for x in result.errors),result.errors)

    def test_synonyms_deduplicate_under_one_category_policy(self):
        cores=['Womens Trousers','Trousers for Women','Flared Trousers',
               'Bootcut Pants','Snow Trousers']
        unique=distinct_core_pool(cores,_core_semantic_family)
        self.assertEqual(len(unique),3,unique)
        self.assertFalse(_verified_core_shortage(['Short','Tail'],
            [{'phrase':'One'},{'phrase':'Two'},{'phrase':'Three'}],
            [{'phrase':'Womens Trousers'}],all_core_count=3,
            standard_search_exhausted=True))

    def test_universal_auditor_blocks_fake_exception_flag(self):
        # the universal path must independently count actual slots, too
        attrs=['Elastic Waist','Side Zip Hems','Front Pockets','Rear Zip Pocket',
               'Straight Legs','Full Length Hem']
        cores=[g['core'] for g in GROUPS]
        tails=[{'phrase':x,'sources':['file.xlsx!A1']} for x in TAILS]
        def bank_item(t):return {'phrase':t,'sources':['file.xlsx!A2']}
        selected={'tails':tails,'attributes':[bank_item(x) for x in attrs],
                  'cores':[bank_item(x) for x in cores],
                  'cycle_groups':[{'attributes':[bank_item(a) for a in g['attributes']],
                                   'core':bank_item(g['core'])} for g in GROUPS]}
        assigned={'selected_composition':selected}
        self.assertEqual(validate_universal_title(reconstruct(TAILS,GROUPS),assigned),[])
        selected['cycle_groups'][2]['attributes'].append(bank_item('Fabric Seam Detail'))
        selected['core_shortage_exception']=True
        title=' '.join(TAILS+sum(([a['phrase'] for a in g['attributes']]+[g['core']['phrase']]
                                  for g in selected['cycle_groups']),[]))
        errors=validate_universal_title(title,assigned)
        self.assertTrue(any('完整可用核心词' in x or '尚未穷尽' in x for x in errors),errors)

if __name__=='__main__':unittest.main()
