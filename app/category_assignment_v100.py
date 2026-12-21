"""Stage 1 reusable declared-category evidence policy; opt-in, not live writer."""
from __future__ import annotations

# UK tights are footed hosiery, not interchangeable with footless leggings.
DIRECTIONAL_FAMILIES = {
    'uk_womens_pyjamas': {'pyjamas','sleepwear','loungewear'},
    'uk_womens_leggings': {'leggings','legwear','trousers','bottoms'},
    'uk_womens_tights': {'tights','hosiery','legwear'},
    'uk_womens_thermal_trousers': {'thermal_trousers','trousers','bottoms'},
}
KNOWN_CONFLICTS = {
    'uk_womens_pyjamas': {'ski_trousers','jumpsuit','sports_tracksuit'},
    'uk_womens_leggings': {'tights','jumpsuit','ski_trousers','trousers'},
    'uk_womens_tights': {'leggings','trousers','joggers','ski_trousers'},
    'uk_womens_thermal_trousers': {'tights','jumpsuit'},
}


def evaluate_selected_category(profile_id, *, user_selected, visual_labels=(),
                               high_confidence_conflicts=()):
    """A deliberate user category is an explicit classification claim.

    Non-decisive visual superclass observations do NOT block. Credible
    contradictory product construction requires review instead of a blind pass.
    """
    result={'category':profile_id,'classification':None,'manual_review':False,'issues':[]}
    if not user_selected or profile_id not in DIRECTIONAL_FAMILIES:
        result['issues'].append('缺少已明确选择且已登记的商品类目')
        result['manual_review']=True
        return result
    conflicts=KNOWN_CONFLICTS.get(profile_id,set()) & set(high_confidence_conflicts)
    if conflicts:
        result['classification']='user_declared_but_conflicted'
        result['manual_review']=True
        result['issues'].append('AI发现与人工选择类目显著冲突的证据：'+','.join(sorted(conflicts)))
    else:
        result['classification']='user_declared'
        result['matching_visual_labels']=sorted(DIRECTIONAL_FAMILIES[profile_id] & set(visual_labels))
    result['note']='用户指定品类不等于已证实面料、功能、尺码或包装件数'
    return result
