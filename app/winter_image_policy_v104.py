"""Thermal-bottoms only: select three independent photos from ONE variant.

Never combine colour/size variants to pretend to have three views of the same
product. Other categories continue to use common_facts()'s single main image.
"""
from __future__ import annotations


def winter_three_images(members, representative_sku):
    by_sku={str(m.get('sku') or ''):m for m in members}
    preferred=by_sku.get(str(representative_sku or ''))
    # Choose ONE variant with most independent views; never aggregate photos
    # from different variants. A one-photo parent should not suppress a child
    # with a full three-photo detail gallery.
    selected=max((m for m in members if m.get('images')),
                 key=lambda m:(len(set(str(x) for x in m.get('images') or [])),m is preferred),
                 default=None)
    image_list=[]
    if selected:
        for raw in selected.get('images') or []:
            url=str(raw or '').strip()
            if url and url not in image_list:
                image_list.append(url)
            if len(image_list)==12:break
    return {'images':image_list[:3], 'candidate_urls':image_list,
            'representative_sku':str(selected.get('sku') or '') if selected else '',
            'available_count':len(image_list), 'target_count':3,
            'requires_three':False,'minimum_usable':1,
            'other_variant_images_mixed':False}
