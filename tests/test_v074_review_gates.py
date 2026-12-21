import tempfile
import unittest
from pathlib import Path

from app.store import Store
from app.title_v073 import validate_source_provenance


class V074ReviewGateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=Store(Path(self.temp.name)/'studio.sqlite')
        self.store.upsert_products([{'sku':'PARENT-1','name':'Example sweatshirt'}])

    def test_delete_draft_removes_only_copy_and_preserves_product_and_task_history(self):
        task_id=self.store.create_task(['PARENT-1'],'test task')
        self.store.save_draft('PARENT-1','A generated title',[],{'copy_mode':'test'},[],approved=False)
        self.assertTrue(self.store.delete_draft('PARENT-1'))
        self.assertIsNone(self.store.draft('PARENT-1'))
        self.assertIsNotNone(self.store.product('PARENT-1'))
        self.assertEqual(self.store.tasks()[0]['id'],task_id)
        self.assertFalse(self.store.delete_draft('PARENT-1'))

    def make_assigned(self):
        return {
            'title_longtails':[{'phrase':'womens zip sweatshirt','sources':['UK词表.xlsx / 流量词!A1']},
                               {'phrase':'long sleeve pullover','sources':['UK词表.xlsx / 流量词!A2']}],
            'used_bank_attributes':['Ribbed','Collar'],
            'used_supporting_longtails':[],
            'used_core_terms':[],
            'ending_core':'Sweatshirt',
            'bank_attribute_terms':[
                {'phrase':'Ribbed','source':['UK词表.xlsx / 属性!A1']},
                {'phrase':'Collar','source':['UK词表.xlsx / 属性!A2']}],
            'bank_longtail_terms':[
                {'phrase':'womens zip sweatshirt','source':['UK词表.xlsx / 流量词!A1']},
                {'phrase':'long sleeve pullover','source':['UK词表.xlsx / 流量词!A2']}],
            'bank_core_terms':[{'phrase':'Sweatshirt','source':['UK词表.xlsx / 词根属性!A1']}],
            'custom_attributes':[], 'custom_keywords':[],
            'no_custom_attributes_or_keywords':True,
        }

    def test_source_gate_passes_only_when_every_used_phrase_has_import_source(self):
        assigned=self.make_assigned()
        self.assertEqual(validate_source_provenance(assigned),[])
        assigned['bank_attribute_terms'][0]['source']=[]
        errors=validate_source_provenance(assigned)
        self.assertTrue(any('Ribbed' in x and '没有可追溯' in x for x in errors),errors)

    def test_source_gate_rejects_custom_attribute_or_missing_bank_snapshot(self):
        assigned=self.make_assigned()
        assigned['custom_attributes']=['Soft Touch']
        errors=validate_source_provenance(assigned)
        self.assertTrue(any('自拟属性' in x for x in errors),errors)
        assigned=self.make_assigned()
        assigned['bank_core_terms']=[]
        errors=validate_source_provenance(assigned)
        self.assertTrue(any('Sweatshirt' in x and '不存在于本次导入词库快照' in x for x in errors),errors)

    def test_source_gate_rejects_unknown_composition_slot(self):
        assigned=self.make_assigned()
        assigned['composition_parts']=[{'type':'model_free_text','phrase':'Soft Touch'}]
        errors=validate_source_provenance(assigned)
        self.assertTrue(any('未知槽位类型' in x for x in errors),errors)


if __name__=='__main__':
    unittest.main()
