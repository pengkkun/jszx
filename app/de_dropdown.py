"""Amazon.de search-box checks in an isolated browser with a verified delivery area."""
from datetime import date

from . import de_search, de_suggestions


def pending(uploaded, checks):
    """Check only exact workbook terms that the product matcher understands."""
    return sorted(w for w in uploaded if w not in checks and de_search.candidate(w)
                  and de_search.parse_query(w, slots=True))


def _location(page):
    if '10115' not in page.locator('#glow-ingress-block').inner_text(timeout=12000):
        raise ValueError('未确认德国配送邮编 10115，已停止查验。')


def _berlin(page):
    page.goto('https://www.amazon.de/', wait_until='domcontentloaded', timeout=30000)
    page.wait_for_timeout(3500)
    # The German storefront can show a shopping welcome page before the
    # location picker. Follow its visible action, then verify the postcode
    # exactly as on a direct visit. Never count the welcome page as a hit.
    shopping = page.get_by_role('button', name='Weiter shoppen', exact=True)
    if shopping.is_visible():
        shopping.click(timeout=8000)
        page.wait_for_load_state('domcontentloaded', timeout=20000)
        page.wait_for_timeout(3500)
    reject = page.locator('#sp-cc-rejectall:visible, #sp-cc-rejectall-link:visible').first
    if reject.is_visible():
        reject.click(timeout=5000)
    if '10115' in page.locator('#glow-ingress-block').inner_text(timeout=12000):
        return
    from playwright.sync_api import TimeoutError as BrowserTimeout
    postcode = page.locator('#GLUXZipUpdateInput')
    for attempt in range(2):
        page.locator('#nav-global-location-popover-link').click(timeout=10000)
        try:
            postcode.wait_for(state='visible', timeout=12000)
            break
        except BrowserTimeout:
            if attempt:
                raise
            # The header may be visible before the location picker has loaded.
            page.reload(wait_until='domcontentloaded', timeout=25000)
            page.wait_for_timeout(3500)
            if reject.is_visible():
                reject.click(timeout=5000)
            if '10115' in page.locator('#glow-ingress-block').inner_text(timeout=12000):
                return
    postcode.fill('10115', timeout=15000)
    page.locator('#GLUXZipUpdate').click(timeout=7000)
    page.locator('#GLUXZipUpdateInput').wait_for(state='hidden', timeout=15000)
    confirm = page.locator('#GLUXConfirmClose:visible, .a-popover [name="glowDoneButton"]:visible')
    if confirm.count():
        confirm.first.click(timeout=9000)
    page.wait_for_timeout(5500)
    if '10115' not in page.locator('#glow-ingress-block').inner_text(timeout=12000):
        page.reload(wait_until='domcontentloaded', timeout=25000)
        page.wait_for_timeout(2500)
    _location(page)


def inspect(terms, cancelled=None):
    """Return visible, complete suggestions only. Never infer a match from an API."""
    prefixes = {}
    for term in terms:
        start, last = term.rsplit(' ', 1)
        # A crowded short prefix can hide an exact match below the visible
        # suggestions. Never type the entire word, even on the second pass.
        for length in (1, len(last) - 1):
            if 0 < length < len(last):
                prefix = start + ' ' + last[:length]
                prefixes.setdefault(prefix, set()).add(term)
    return search(prefixes, cancelled)


def search(prefixes, cancelled=None):
    """A None target set discovers visible queries outside any workbook."""
    matched = {}
    if not prefixes:
        return []
    try:
        from playwright.sync_api import sync_playwright, Error
    except ImportError:
        raise ValueError('请安装 Playwright 和 Chromium，或使用导入德国站下拉记录。') from None
    try:
        with sync_playwright() as engine:
            # Windows installs often have Edge but no Playwright browser bundle.
            from pathlib import Path
            import sys
            if sys.platform == 'win32' and not Path(engine.chromium.executable_path).exists():
                browser = engine.chromium.launch(channel='msedge', headless=True)
            else:
                browser = engine.chromium.launch(headless=True)
            try:
                page = browser.new_page(locale='de-DE')
                _berlin(page)
                box = page.locator('#twotabsearchtextbox')
                suggestions = page.locator('.s-suggestion:visible')
                for prefix, wanted in prefixes.items():
                    if cancelled and cancelled.is_set():
                        break
                    if wanted is not None and not wanted.difference(matched):
                        continue
                    box.fill('', timeout=7000)
                    page.wait_for_timeout(300)
                    box.fill(prefix[:-1], timeout=7000)
                    box.press_sequentially(prefix[-1], timeout=7000)
                    page.wait_for_timeout(1700)
                    _location(page)
                    if box.input_value() != prefix:
                        raise ValueError('德国站搜索框内容变化，已停止查验。')
                    for rank, raw in enumerate(suggestions.all_inner_texts(), 1):
                        term = de_suggestions.key(raw)
                        if (term.startswith(prefix) and term != prefix and de_search.candidate(term)
                                and (wanted is None or term in wanted) and term not in matched):
                            matched[term] = de_suggestions.checked(dict(
                                site='Amazon.de', phrase=term, prefix=prefix, rank=rank,
                                observed=date.today().isoformat(), delivery='10115 Berlin'))
            finally:
                browser.close()
    except Error:
        raise ValueError('未完成德国站网页查验。请检查网络、Chromium 和网页是否可访问，原记录未变。') from None
    return list(matched.values())
