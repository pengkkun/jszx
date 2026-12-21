"""v0.10.3: Evidence-bound distinctive pattern / surface look for UK bottoms.

Use *positive high-confidence photo observations*, never source titles, popularity,
or inferred fibre/lining.  A visually plush look is not proof of fleece content
or warmth.  Design descriptors are separate from colour/size/variant evidence.
"""
from __future__ import annotations
import re

# The order is editorial: pattern identity outranks generic fit; fluffy/3D
# surface appearance is likewise a signature, not an optional final filler.
PATTERN_FORMS = {
    'checked': re.compile(r'\b(?:check(?:ed|ered)?|plaid|tartan|gingham|checkboard|checkerboard)\b', re.I),
    'floral': re.compile(r'\b(?:floral|flower(?:s|ed)?|botanical)\b', re.I),
    'striped': re.compile(r'\b(?:stripe[sd]?|striped|pinstripe[sd]?)\b', re.I),
    'leopard': re.compile(r'\b(?:leopard|leopard[ -]?print)\b', re.I),
    'cheetah': re.compile(r'\bcheetah\b', re.I),
    'tiger': re.compile(r'\btiger\b', re.I),
    'zebra': re.compile(r'\bzebra\b', re.I),
    'snake': re.compile(r'\b(?:snake|snakeskin)\b', re.I),
    'camouflage': re.compile(r'\b(?:camouflage|camo[ -]?print)\b', re.I),
}
PLUSH = re.compile(r'\b(?:plush|fluffy|fuzzy|shaggy|fluff|faux[ -]?fur|long[ -]?pile|raised[ -]?pile|teddy|fleecy|pillowy|cloud[ -]?like|cloudy)\b',re.I)
CLOUD = re.compile(r'\b(?:cloud[ -]?like|cloudy|pillowy|cloud[ -]?soft|clouds?)\b',re.I)
TEXTURE_RIBBED = re.compile(r'\bribb?ed\b',re.I)
NEGATIVE = re.compile(r'\b(?:no|not|without|absent|absence of|lacks?|isn.t)\s+(?:a\s+|an\s+|any\s+|visible\s+|a visible\s+)?',re.I)

# A claim in the finished title must be grounded in the SAME pattern/texture
# family, not merely some other image detail with a generic "pattern" label.
PATTERN_FIELDS = ('pattern','print','pattern_style','surface_pattern','visual_signature')
TEXTURE_FIELDS = ('surface_texture','fabric_surface','surface_appearance','texture','fabric_appearance','visual_signature')


# A comma in "no plaid, check, gingham or tartan" belongs to ONE negated
# enumeration, NOT a new positive evidence clause.  Strong punctuation and
# contrast transitions (but/however) end the scope of a negation.
_CLAUSE_BREAK = re.compile(r'[;.!?\n]|\b(?:but|however|whereas|although)\b', re.I)
_NEGATION = re.compile(r"\b(?:no|not|without|neither|nor|lack(?:s|ing)?|absent|absence of|none|isn.t|aren.t|doesn.t)\b", re.I)
_POST_NEGATION = re.compile(r"^\s*(?:\w+[ -]+){0,4}(?:not visible|not present|absent|missing|not detected|cannot be seen)\b", re.I)


def _affirmative(text, rx):
    """A *positive* photographic observation, not a negated enumeration.

    A high-confidence AI sentence may report 'NO plaid, check, gingham or
    tartan'.  Prior versions split at commas and accidentally treated 'check'
    as positive evidence.  Treat explicit contrast as a new clause but keep
    comma enumerations within the same negation scope.
    """
    text=str(text or '')
    for match in rx.finditer(text):
        preceding=text[:match.start()]
        clause=_CLAUSE_BREAK.split(preceding)[-1]
        # A negative phrase applies to all elements of the comma list.
        # It does not apply to an independent positive sentence after 'but'.
        if _NEGATION.search(clause):
            # 'no plaid and brightly coloured floral print' is a positive
            # floral observation only if the new 'and ... print' refers to a
            # visibly different named design (rather than 'no x and y').
            after_neg=_NEGATION.split(clause, maxsplit=1)[-1]
            if not re.search(r'\b(?:but also|instead(?: has)?|while showing|plus|yet)\b',after_neg,re.I):
                continue
        # 'checked fabric not visible' must not authorise a check either.
        tail=text[match.end():]
        tail=_CLAUSE_BREAK.split(tail,maxsplit=1)[0]
        if _POST_NEGATION.search(tail):
            continue
        return True
    return False


def _explicit_no_pattern(facts):
    """A dedicated high-confidence pattern field denying any print is a veto.

    A vague visual summary must not override the garment's dedicated pattern
    observation.  Conflicting high-confidence observations are conservative:
    require manual review instead of inventing a motif.
    """
    for key in ('pattern','print','pattern_style','surface_pattern'):
        value=str(facts.get(key,{}).get('value') or '')
        if re.search(r'(?i)\b(?:no\s+(?:visible\s+)?(?:printed?\s+)?(?:pattern|print|motif)|without\s+(?:any\s+)?(?:pattern|print)|plain\s+(?:solid\s+)?(?:fabric|colour)|solid\s*[/,]\s*no\s+print)\b',value):
            return True
    return False



def _lining_only_surface(text):
    """Do not misrepresent a fluffy INNER cuff as a fluffy OUTER fabric."""
    text=str(text or '').casefold()
    return bool((re.search(r'\b(?:smooth|flat|matte)\b.{0,38}\bouter\b',text) and
                re.search(r'\b(?:fluff|pile|lining|turned[ -]?out|cuff)\b',text)) or
                (re.search(r'\b(?:fluff(?:y)?|pile|plush)\b',text) and
                 re.search(r'\b(?:lining|turned[ -]?out|at (?:the )?cuff)\b',text)))

def lining_on_actual_garment(value, evidence=''):
    """A separate marketing inset is not a photographed inner garment lining."""
    value=str(value or '').casefold();evidence=str(evidence or '').casefold()
    if re.search(r'(?:inset|illustration|cutaway|illustrative|diagram|graphic|swatch)',value) and re.search(r'(?:not visible|only|rather than|instead|separate|shown as|not inside|not on)',value):
        return False
    if re.search(r'(?:not visible|cannot be seen|no)\s+(?:inside|in|on|of)?\s*(?:the )?(?:actual|real|worn)?\s*(?:garment|pants|trousers|inside)',value):
        return False
    if re.search(r'\b(?:none|no visible lining|lining not visible|not shown)\b',value):return False
    if re.search(r'\b(?:inset|illustration|swatch|only in graphic)\b',evidence) and not re.search(r'\b(?:actual cuff|actual garment|turned[ -]?up cuff|turned[ -]?out cuff)\b',evidence):return False
    return True


def outer_plush_supported(facts):
    """Only the REAL outer face, never marketing graphics or fluffy inner cuff."""
    # Specific textile field beats general visual_signature summary.
    for f in ('surface_texture','fabric_surface','surface_appearance'):
        v=str(facts.get(f,{}).get('value') or '')
        if not v:continue
        # Mixed captions: 'outer fabric flat; inner cuff raised fluffy pile'
        # must NOT turn a smooth jogger shell into fluffy joggers.
        if re.search(r'(?:outer.{0,55}(?:flat|smooth|matte)|(?:flat|smooth|matte).{0,25}outer)',v,re.I) and re.search(r'(?:inner|cuff|lining|inside).{0,60}(?:fluff|plush|pile|fuzz)',v,re.I):
            return False
        if re.search(r'\b(?:no raised pile|not fluffy|no plush|flat smooth outer|smooth outer)\b',v,re.I):return False
        if re.search(r'(?i)\b(?:fluffy|plush|fuzzy)\s+(?:trim|band)\b',v) and re.search(r'(?i)\b(?:smooth|flat|matte)\b',v):return False
        if _affirmative(v,PLUSH) and not _lining_only_surface(v):return True
        if re.search(r'\b(?:flat|smooth|matte|woven)\b',v,re.I):return False
    return False


def observed_signature(facts):
    """Return provenance-bearing signature descriptions from verified fields.

    `facts` is already filtered by `_verified`; its keys have value/evidence.
    Keep checked fabric vs non-checked plush *independent*; they can coexist if
    both are positively observed.  Neither copied titles nor keyword text count.
    """
    out=[]
    no_print=_explicit_no_pattern(facts)
    for family, rx in PATTERN_FORMS.items():
        if no_print:continue
        for field in PATTERN_FIELDS:
            item=facts.get(field)
            if item and _affirmative(item.get('value',''),rx):
                phrases={'checked':'Plaid Check Pattern','floral':'Distinctive Floral Print',
                         'striped':'Visible Stripe Pattern','leopard':'Leopard Print Design',
                         'cheetah':'Cheetah Print Design','tiger':'Tiger Print Design',
                         'zebra':'Zebra Print Design','snake':'Snake Print Design',
                         'camouflage':'Camouflage Pattern'}
                out.append({'signature_key':'pattern_'+family,'feature':'pattern',
                    'phrase':phrases[family],'source':'AI主图:'+field,
                    'evidence':item.get('evidence',''),'importance':100 if family=='checked' else 80})
                break
    # Distinctive silhouette is as important as a motif.  In particular,
    # flared/bootcut jeans must not be assembled as straight-leg leggings.
    leg=str(facts.get('leg_shape',{}).get('value') or '')
    if _affirmative(leg,re.compile(r'\b(?:flar(?:e|ed)|boot[ -]?cut)\b',re.I)):
        out.append({'signature_key':'shape_flared','feature':'leg_shape',
                    'phrase':'Flared Leg Cut','source':'AI主图:leg_shape',
                    'evidence':facts['leg_shape'].get('evidence',''),
                    'importance':96})
    # Only one specific motif per observation field unless truly distinct
    # positive values; don't automatically assume "floral" means "checked".
    for field in TEXTURE_FIELDS:
        item=facts.get(field)
        if not outer_plush_supported(facts):break
        if not item or not _affirmative(item.get('value',''), PLUSH) or _lining_only_surface(item.get('value','')):continue
        if field=='visual_signature' and any(facts.get(k) for k in ('surface_texture','fabric_surface','surface_appearance')):continue
        value=item.get('value','')
        phrase=('Cloud-Like Fluffy Appearance' if _affirmative(value,CLOUD)
                else 'Plush Fluffy-Look Texture')
        out.append({'signature_key':'texture_plush','feature':'texture',
            'phrase':phrase,'source':'AI主图:'+field,'evidence':item.get('evidence',''),
            'importance':95})
        break
    # If two dedicated texture observations agree on fluffy pile and one
    # additionally says cloud-like, make the distinctive cloud+fluff detail
    # mandatory rather than settling for generic 'fluffy' filler.
    cloud_observed=any(_affirmative(str(facts.get(k,{}).get('value','')),CLOUD)
        for k in ('surface_texture','fabric_surface','surface_appearance'))
    if cloud_observed:
        for x in out:
            if x.get('signature_key')=='texture_plush':
                x['phrase']='Cloud-Like Fluffy Appearance';break
    # v0.10.6: Independent photo facts are mandatory, not optional filler.

    # Only high-confidence affirmative fields are provided here by _verified.
    # A holiday picture of a potted plant with "Ho Ho" is NOT an animal print.
    theme_fields=('holiday_theme','season_theme','theme','print','motif','visual_signature')
    holiday_rx=re.compile(r'\b(?:christmas|xmas|santa|ho[ -]?ho|reindeer|festive)\b',re.I)
    for field in theme_fields:
        item=facts.get(field)
        if item and _affirmative(item.get('value',''),holiday_rx):
            out.append({'signature_key':'theme_christmas','feature':'theme',
               'phrase':'Christmas Ho Ho Graphic' if re.search(r'\bho[ -]?ho\b',
                         ' '.join(str(facts.get(k,{}).get('value','')) for k in theme_fields),re.I)
                         else 'Christmas Holiday Graphic',
               'source':'AI主图:'+field,'evidence':item.get('evidence',''),'importance':115})
            break
    # Raised fluff exposed inside a turned-out cuff is proof of the *visible
    # pile lining*, not proof of wool content or a rated insulation value.
    lining_rx=re.compile(r'\b(?:fluff(?:y)?|plush|fleece|pile|fur|sherpa|teddy)\b',re.I)
    for field in ('inner_lining_visible','lining_visible'):
        item=facts.get(field)
        if not item:continue
        val=item.get('value','')
        if not lining_on_actual_garment(val,item.get('evidence','')):continue
        if (str(val).strip().casefold() in ('yes','visible','true') and
            _affirmative(item.get('evidence',''),lining_rx)) or _affirmative(val,lining_rx):
            if not re.search(r'\b(?:no|not|none|without|absent)\s+(?:visible\s+)?(?:lining|pile|fleece|fluff)',val,re.I):
                out.append({'signature_key':'lining_fluffy','feature':'lining',
                    'phrase':'Fluffy Inner Lining','source':'AI主图:'+field,
                    'evidence':item.get('evidence',''),'importance':110})
                break
    # Embossed check BLOCKS are raised texture, not a coloured plaid print.
    emboss_rx=re.compile(r'\b(?:emboss(?:ed|ing)?|quilted|tufted)\b',re.I)
    for field in ('surface_texture','surface_appearance','fabric_surface'):
        item=facts.get(field)
        if item and _affirmative(item.get('value',''),emboss_rx):
            out.append({'signature_key':'texture_embossed','feature':'surface_detail',
                'phrase':'Embossed Raised-Block Texture','source':'AI主图:'+field,
                'evidence':item.get('evidence',''),'importance':90})
            break
    # At most one primary print style if the model gives conflicting styles.
    patterns=[x for x in out if x['feature']=='pattern']
    if len(patterns)>1:
        # Contradictory style observations should not silently authorise both;
        # prefer dedicated `pattern` / `print` over generic summary fields.
        ordered=sorted(patterns,key=lambda x:(PATTERN_FIELDS.index(x['source'].split(':')[-1]),-x['importance']))
        keep=ordered[0]['signature_key']
        out=[x for x in out if x['feature']!='pattern' or x['signature_key']==keep]
    return out


def title_claims(text):
    text=str(text or '')
    claims={name for name,rx in PATTERN_FORMS.items() if _affirmative(text,rx)}
    # Distinguish fluffy lining from fluffy OUTER shell. The same word must
    # not create a made-up plush surface claim.
    outer_text=re.sub(r'(?i)\b(?:visible\s+)?(?:fluffy|plush|fuzzy|pile)\s+(?:inner\s+)?lining\b|\b(?:inner\s+)?lining\s+(?:with\s+)?(?:fluffy|plush|pile)\b','',text)
    outer_text=re.sub(r'(?i)\b(?:fluffy|plush|fuzzy)\s+(?:trim|band)(?:\s+detail)?\b','',outer_text)
    if _affirmative(outer_text,PLUSH):claims.add('texture_plush')
    if _affirmative(text,re.compile(r'\b(?:emboss(?:ed|ing)?|quilted|tufted)\b',re.I)):
        claims.add('texture_embossed')
    if _affirmative(text,re.compile(r'\b(?:christmas|xmas|santa|ho[ -]?ho)\b',re.I)):
        claims.add('theme_christmas')
    if _affirmative(text,re.compile(r'\b(?:fluffy|plush|fleece|sherpa)\s+(?:inner\s+)?lining|(?:inner\s+)?lining\s+(?:with\s+)?(?:fluffy|plush|fleece)\b',re.I)):
        claims.add('lining_fluffy')
    return claims


def visual_claim_errors(title, facts):
    """High-impact false positive guard for generated and exported titles."""
    verified={x['signature_key'] for x in observed_signature(facts)}
    claims=title_claims(title)
    err=[]
    for name in sorted(claims):
        key=name if name.startswith(('texture_','theme_','lining_')) else 'pattern_'+name
        if key not in verified:
            err.append('错误：标题的图案/毛绒外观词缺少对应主图高可信证据：'+name)
    return err


def signature_covered(text, signature):
    name=signature['signature_key']
    aliases=title_claims(text)
    if name=='theme_christmas':
        return bool(re.search(r'\b(?:christmas|xmas|santa|ho[ -]?ho)\b',str(text),re.I))
    if name=='texture_embossed':
        return bool(re.search(r'\b(?:emboss(?:ed|ing)?|quilted|tufted)\b',str(text),re.I))
    if name=='lining_fluffy':
        return bool(re.search(r'\b(?:fluffy|plush|fleece|sherpa)\s+(?:inner\s+)?lining|(?:inner\s+)?lining\s+(?:with\s+)?(?:fluffy|plush|fleece)|\bfleece[ -]?lined\b',str(text),re.I))
    if name=='shape_flared':
        return bool(re.search(r'\b(?:flar(?:e|ed)|boot[ -]?cut|bell[ -]?bottom)\b',str(text),re.I))
    if name=='texture_plush':
        # A cloud-like look alone is not the full signature if the photo
        # also verifies pronounced fluff/pile. Keep that visible dimension.
        plush_words=re.search(r'\b(?:plush|fluffy|fuzzy|shaggy|fluff|fur|pile|teddy)\b',str(text),re.I)
        if 'cloud' in signature.get('phrase','').casefold():
            return bool(plush_words and re.search(r'\b(?:cloud[ -]?like|cloudy|pillowy)\b',str(text),re.I))
        return bool(plush_words)
    return name.removeprefix('pattern_') in aliases
