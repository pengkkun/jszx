"""Bottoms candidate vocabulary supplement (v150 offline experiment).

These are candidate search phrases only. The local composer still requires a
visible tag match and a sourced bank row; nothing here is written into a listing
on its own. Split into descriptive attributes (2-word preferred) and intent
longtails, grouped so the shortlist can keep one candidate per direction.
"""

# Descriptive bottom attributes: cut / waist / leg opening / fabric / pattern / scene.
ATTR_EXTRA = [
    # waist / cut
    'Elasticated Waist', 'Tummy Slimming', 'Booty Lifting', 'Drawstring Waist',
    'Tapered Leg', 'Bootcut', 'Skinny Fit', 'Baggy Fit',
    # leg opening / length
    'Ankle Length', 'Stirrup Leggings', 'Footed Leggings', 'Capri Length',
    # fabric
    'Four Way Stretch', 'Non See Through', 'Brushed Fabric', 'Thick Fleece',
    'Buttery Soft', 'Stretch Fabric', 'Cotton Blend',
    # pattern
    'Floral Print', 'Checkered Print', 'Striped Pattern', 'Leopard Print',
    'Fair Isle Pattern', 'Plain Solid',
    # scene
    'Yoga Gym', 'Running Workout', 'Lounge Wear', 'Casual Daily',
]

# Intent longtails, one per search direction so two groups need not share roots.
TAIL_EXTRA = [
    # active / sports
    'Yoga Pants for Women Gym High Waist',
    'Workout Leggings Women Stretch High Waist',
    'Running Leggings Gym Sports with Pockets',
    # loungewear / sleep
    'Fleece Lounge Pants Women Warm Cosy',
    'Fluffy Pyjama Pants Ladies Soft',
    'Soft Sleep Trousers Women Nightwear',
    # pattern
    'Floral Print Leggings for Women UK',
    'Checked Trousers Ladies UK',
    'Fair Isle Leggings Women',
    # holiday
    'Christmas Leggings Women Festive',
    'Halloween Leggings Women UK',
    # stirrup / footed
    'Stirrup Leggings Women Fleece Lined',
    'Footed Thermal Leggings Women',
]


def extra_rows():
    """Return the supplement as pool rows with synthetic ids (negative, no clash)."""
    rows = []
    for i, phrase in enumerate(ATTR_EXTRA):
        rows.append({'id': -(1000 + i), 'role': 'attribute', 'phrase': phrase})
    for j, phrase in enumerate(TAIL_EXTRA):
        rows.append({'id': -(2000 + j), 'role': 'longtail', 'phrase': phrase})
    return rows
