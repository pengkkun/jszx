"""Screenshot regression: exact-word 3x cap is insufficient for repeated SEO phrases."""
from app.title_word_cap import word_cap_issues,overused_words,repeated_search_marker_issues
from app.two_stage_format_v117 import reconstruct,audit


TAILS = [
    'winter coats for women uk',
    'ladies jackets fleece longline coats for women uk',
]
GROUPS = [
    {'attributes':['Notched Lapel','long sleeve'],
     'core':'long cardigan coat for women uk'},
    {'attributes':['Relaxed Fit','Everyday'],
     'core':"women's boucle jackets and coats"},
]
SCREENSHOT = reconstruct(TAILS,GROUPS)


def test_screenshot_original_is_187_characters_and_evades_old_single_word_cap():
    assert len(SCREENSHOT)==187
    assert overused_words(SCREENSHOT)=={}


def test_repeated_three_word_search_marker_is_a_hard_failure():
    issues=word_cap_issues(SCREENSHOT)
    assert any('for women uk' in x and '重复3次' in x for x in issues)
    assert any('站点标记 UK' in x for x in issues)


def test_review_reconstructs_actual_slots_and_rejects_screenshot():
    review=audit(SCREENSHOT,TAILS,GROUPS,mode='standard')
    assert not review.ok
    assert any('for women uk' in x for x in review.errors)


def test_line_wrapping_does_not_bypass_full_phrase_detection():
    wrapped='winter coats for women uk longline jackets for\nwomen uk'
    assert any('for women uk' in x for x in repeated_search_marker_issues(wrapped))


def test_one_marketplace_marker_is_permitted():
    assert not word_cap_issues('ladies winter coats for women uk relaxed long sleeve warm jacket')


def test_marketplace_marker_repetition_across_different_phrases_is_blocked():
    issues=word_cap_issues('Ladies Winter Coats UK Relaxed Fit Jackets for Women UK')
    assert any('站点标记 UK' in x for x in issues)


def test_audience_synonyms_not_usable_to_bypass_repetition_limit():
    issues=word_cap_issues("women womens ladies woman's women")
    assert any('同受众表达' in x for x in issues)
