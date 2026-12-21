"""Photo-supported, source-traceable apparel descriptions. No imagined materials."""
import re
from .sleepwear_semantics_v096 import two_piece_verified


def visible_attribute_rows(visual,documented=None):
    """Never claim an attribute merely because it appears in an old title.

    Each output carries the source field, the high confidence observation and
    its literal image evidence. This is a *small* conservative synonym map.
    """
    result=[]; used=set()
    def add(term,key,when):
        field=(visual or {}).get(key) or {}
        if not isinstance(field,dict):return
        from .title_policy_v133 import positive_text
        value=positive_text(field.get('value',''))
        if value and when(value) and term.casefold() not in used:
            used.add(term.casefold())
            result.append({'role':'attribute','phrase':term,
                'sources':['AI主图识别:'+key+'; '+str(field.get('source') or 'visible evidence')[:200]],
                'origin_kind':'v096_verified_image_attribute',
                'verified_image_field':key,'verified_image_value':field.get('value'),
                'evidence_quote':field.get('source')})
    add('Long Sleeve','sleeves',lambda x:'long' in x)
    add('Short Sleeve','sleeves',lambda x:'short' in x)
    add('Button Front','closure',lambda x:'button' in x)
    add('Front Zip','closure',lambda x:'zip' in x)
    add('V Neck','neckline',lambda x: bool(re.search(r'\bv[- ]?neck\b|\bv\s+shaped',x)))
    add('Round Neck','neckline',lambda x: any(z in x for z in ('round','crew')))
    add('Collared Neckline','neckline',lambda x: any(z in x for z in ('collar','lapel')))
    add('Full Length Trousers','bottoms',lambda x:'full' in x or 'long trousers' in x or 'long pants' in x)
    add('Wide Leg Trousers','bottoms',lambda x:'wide leg' in x)
    add('Cuffed Bottoms','bottom_cuffs',lambda x:any(z in x for z in ('cuffed','ribbed','elasticated','gathered')))
    add('Front Pockets','pockets',lambda x:'front' in x)
    add('Side Pockets','pockets',lambda x:'side' in x)
    add('Relaxed Fit','fit',lambda x:'relaxed' in x)
    add('Loose Fit','fit',lambda x:'loose' in x)
    add('Floral Print','pattern',lambda x: any(z in x for z in ('floral','flower')))
    add('Striped Pattern','pattern',lambda x:'strip' in x)
    add('Checked Pattern','pattern',lambda x: any(z in x for z in ('check','plaid','gingham')))
    add('Elastic Waistband','waistband',lambda x: 'elastic' in x or 'stretch waistband' in x)
    add('Drawstring Waist','drawstring',lambda x: 'drawstring' in x or x in ('yes','visible'))
    add('Drawstring Waist','waistband',lambda x: 'drawstring' in x)
    add('Elasticated Cuffs','cuffs',lambda x: 'elastic' in x or 'gathered' in x)
    add('Ribbed Cuffs','cuffs',lambda x: 'ribbed' in x or 'rib-knit' in x)
    add('Straight Leg','bottoms',lambda x: 'straight leg' in x)
    add('Bow Print','pattern',lambda x: 'bow' in x and ('print' in x or 'pattern' in x))
    add('Textured Pile','texture',lambda x: 'pile' in x or 'plush' in x)
    add('Chest Pocket','pockets',lambda x: 'chest' in x and 'pocket' in x)
    add('Notched Lapel Collar','neckline',lambda x: 'notch' in x or 'revere' in x)
    add('Contrasting Piped Trim','construction',lambda x: 'pip' in x and 'contrast' in x)
    add('Contrast Piping','cuffs',lambda x: 'pip' in x and 'contrast' in x)
    add('Feather Print','pattern',lambda x: 'feather' in x and any(k in x for k in ('print','pattern','motif')))
    add('Pull On Design','closure',lambda x: 'pull-on' in x or 'pull on' in x)
    # Longer, fact-preserving alternatives only; do not add a new claim.
    add('Long Sleeve Top','sleeves',lambda x:'long' in x)
    add('Full Length Trouser Legs','bottoms',lambda x:'full' in x or 'long trousers' in x or 'long pants' in x)
    add('Front Button Fastening','closure',lambda x:'button' in x and 'front' in x)
    add('Visible Chest Pocket','pockets',lambda x:'chest' in x and 'pocket' in x)
    add('Relaxed Fit Silhouette','fit',lambda x:'relaxed' in x)
    add('Loose Fit Silhouette','fit',lambda x:'loose' in x)
    add('Elasticated Waistband Design','waistband',lambda x:'elastic' in x)
    add('All Over Feather Print','pattern',lambda x:'feather' in x and 'all-over' in x)
    add('All Over Checked Pattern','pattern',lambda x:('plaid' in x or 'check' in x) and ('all-over' in x or 'all over' in x))
    if two_piece_verified(visual):add('Two Piece','piece_count',lambda x:True)
    return result
