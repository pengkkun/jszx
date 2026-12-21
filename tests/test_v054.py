"""Regression tests for Amazon detail-page parsing and main-image priority."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.excel_io import clean_amazon_product_title, parse_product_html, link_product
from app.store import Store
from app.catalog import parent_catalog

LINK='https://www.amazon.co.uk/dp/B08V17BPBC'
MAIN='https://m.media-amazon.com/images/I/714Kr0YUICL._AC_SL1500_.jpg'
SECOND='https://m.media-amazon.com/images/I/61uyC5a+GwL._AC_SL1500_.jpg'
TITLE='Wind Up Solar Radio,Solarbaby Portable Hand Crank Radio with AM/FM,Emergency Radio with 2000mAh Rechargeable Power Bank SOS Alarm,LED Torch Dynamo'
HTML=f'''<!doctype html><html lang="en-gb"><head>
<title>{TITLE}: Amazon.co.uk: Electronics &amp; Photo</title></head><body>
<div id="wayfinding-breadcrumbs_feature_div"><ul>
<li><a href="/electronics">Electronics &amp; Photo</a></li>
<li><a href="/hi-fi">Hi-Fi &amp; Home Audio</a></li>
<li><a href="/radios">Radios &amp; Boomboxes</a></li>
<li><a aria-current="page" href="/novelty">Novelty Radios</a></li></ul></div>
<span id="productTitle">{TITLE}</span>
<div id="imgTagWrapperId"><img id="landingImage" src="https://m.media-amazon.com/images/I/714Kr0YUICL._AC_SY300_.jpg"
 data-old-hires="{MAIN}" data-a-dynamic-image='{{"https://m.media-amazon.com/images/I/714Kr0YUICL._AC_SX679_.jpg":[679,679]}}'></div>
<div class="media-block-image-tag" data-old-hires="{SECOND}"></div>
</body></html>'''

class V054Tests(unittest.TestCase):
    def test_product_detail_title_cleaning(self):
        self.assertEqual(clean_amazon_product_title(TITLE+': Amazon.co.uk: Electronics & Photo'), TITLE)
        self.assertEqual(clean_amazon_product_title(TITLE+' | Amazon.de: Elektronik'), TITLE)
        self.assertEqual(clean_amazon_product_title('Blue Radio for Amazon Rainforest'), 'Blue Radio for Amazon Rainforest')

    def test_real_amazon_dom_shape(self):
        result=parse_product_html(HTML,LINK)
        self.assertEqual(result['sku'],'B08V17BPBC')
        self.assertEqual(result['name'],TITLE)
        self.assertEqual(result['original_title'],TITLE)
        self.assertEqual(result['category'],'Novelty Radios')
        self.assertEqual(result['attributes']['amazon_category_path'],
                        'Electronics & Photo > Hi-Fi & Home Audio > Radios & Boomboxes > Novelty Radios')
        self.assertEqual(result['images'][0],MAIN)
        self.assertEqual(result['images'][1],SECOND)
        self.assertTrue(result['replace_images'])

    def test_footer_fallback_when_no_title_element(self):
        html='<html><head><title>Portable Radio: Amazon.co.uk: Electronics &amp; Photo</title></head><body></body></html>'
        p=parse_product_html(html,LINK)
        self.assertEqual(p['name'],'Portable Radio')
        self.assertEqual(p['category'],'')  # Do not fake leaf category from page title footer.

    def test_jsonld_breadcrumb_fallback(self):
        src={'@graph':[{'@type':'Product','name':'Test Radio','image':MAIN},
                       {'@type':'BreadcrumbList','itemListElement':[
                           {'position':1,'name':'Electronics'}, {'position':2,'name':'Novelty Radios'}]}]}
        html='<script type="application/ld+json">'+json.dumps(src)+'</script>'
        item=parse_product_html(html,LINK)
        self.assertEqual(item['category'],'Novelty Radios')
        self.assertEqual(item['images'][0],MAIN)

    def test_incomplete_captcha_page_does_not_import_fake_product(self):
        with self.assertRaisesRegex(ValueError,'验证码'):
            parse_product_html('<title>Enter CAPTCHA</title>',LINK)

    def test_existing_main_image_is_replaced_by_verified_page_main(self):
        with tempfile.TemporaryDirectory() as t:
            db=Store(Path(t)/'studio.db')
            db.upsert_products([{'sku':'B08V17BPBC','name':'Old','images':['https://old.example/a.jpg']}])
            db.upsert_products([parse_product_html(HTML,LINK)])
            p=db.product('B08V17BPBC')
            self.assertEqual(p['images'][0],MAIN)
            self.assertEqual(p['category'],'Novelty Radios')
            self.assertEqual(len(parent_catalog(db.products())),1)

    def test_link_integration_with_fake_http_response(self):
        import httpx
        class DummyClient:
            def __init__(self,**kw):pass
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def get(self,url):return httpx.Response(200,text=HTML,request=httpx.Request('GET',url),headers={'content-type':'text/html'})
        with patch('socket.getaddrinfo',return_value=[(None,None,None,None,('8.8.8.8',443))]), patch('httpx.Client',DummyClient):
            result=link_product(LINK)
        self.assertEqual(result['images'][0],MAIN)
        self.assertEqual(result['category'],'Novelty Radios')

if __name__=='__main__':unittest.main()
