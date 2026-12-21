"""Group Amazon parent + variant SKUs into a single copywriting unit.

Only explicitly related SKUs are joined; similar names do not imply family membership.
Variant-specific properties are not treated as universal product facts.
"""
from collections import defaultdict

VARIANT_KEYS={'color','colour','size','size_name','color_name','colour_name','parentage',
              '原亮点1','原亮点2','原亮点3','原亮点4','原亮点5','原标题亮点','原后台埋词'}


def family_id(product):
    return str(product.get('parent_sku') or product.get('sku') or '').strip()


def family_groups(products):
    by_sku={p['sku']:p for p in products if p.get('sku')}
    groups=defaultdict(list)
    for p in products:
        if p.get('sku'):
            key=family_id(p)
            # If parent_sku points to a child pointing elsewhere, canonicalize one level.
            if key in by_sku and by_sku[key].get('parent_sku') and key!=by_sku[key]['parent_sku']:
                key=family_id(by_sku[key])
            groups[key].append(p)
    return dict(groups)


def representative_skus(products, requested=None):
    groups=family_groups(products)
    requested=set(requested) if requested is not None else None
    return [key for key,members in groups.items() if requested is None or
            key in requested or any(m['sku'] in requested for m in members)]


def common_facts(members, key=None):
    """Construct group context, never asserting color/size of one variant for all."""
    if not members:raise ValueError('商品组为空')
    key=key or family_id(members[0])
    parent=next((m for m in members if m['sku']==key),members[0])
    attrs=[]
    for p in members:
        attrs.append({str(k).strip():str(v).strip() for k,v in (p.get('attributes') or {}).items()
                      if v and str(k).casefold() not in VARIANT_KEYS and not str(k).startswith('原')})
    universal=dict(attrs[0])
    for a in attrs[1:]:
        universal={k:v for k,v in universal.items() if k in a and a[k].casefold()==v.casefold()}
    # v0.7.7: use exactly ONE main product image for AI recognition, never
    # mix different colour variants or send a gallery of detail images.
    # Choose a member with a usable main image, parent row breaking ties.
    representative=max(members,key=lambda x:(bool(x.get('images')),x.get('sku')==key))
    all_pictures=list(dict.fromkeys(str(x).strip() for x in representative.get('images',[]) if str(x).strip()))
    pictures=all_pictures[:1]
    descriptions=list(dict.fromkeys((p.get('description') or '').strip() for p in members if p.get('description')))
    names=list(dict.fromkeys((p.get('original_title') or p.get('name') or '').strip() for p in members))
    # Catalog titles are historical listing text, hints only, not proof of properties.
    return {'sku':key,'parent_sku':'','name':parent.get('name') or (names[0] if names else ''),
            'brand':parent.get('brand',''),'category':parent.get('category',''),
            'description':'\n'.join(descriptions[:3]),'attributes':universal,
            'images':pictures[:1], 'image_candidates':all_pictures[:12],
            'image_representative_sku':representative.get('sku',''),
            'source_title_hints':names[:4],
            'member_skus':[m['sku'] for m in members], 'variant_count':len(members),
            'variant_specific_attributes':['color','size'],
            'evidence_notice':'Old listing titles are unverified hints. Do not claim any one child color or size applies to every variant.'}
