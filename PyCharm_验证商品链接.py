# -*- coding: utf-8 -*-
"""在 PyCharm 中直接运行，检查当前电脑能否读取 Amazon 商品详情。
无需 PySide6 / API Key，使用项目当前解释器的 httpx 和 beautifulsoup4。
"""
from app.excel_io import link_product

URL='https://www.amazon.co.uk/dp/B08V17BPBC'


def main():
    print('JSZX无敌标题王 | 商品链接诊断')
    print('正在读取：',URL)
    try:
        p=link_product(URL)
    except Exception as exc:
        print('抓取失败：',type(exc).__name__,str(exc))
        print('亚马逊页面可能出现地区限制、验证码或 429/503，不能保证每台电脑都可以直接读取。')
        return
    print('SKU：',p['sku'])
    print('原标题：',p['name'])
    print('末级类目：',p['category'] or '(未读取到，请人工确认)')
    print('完整类目路径：',p['attributes'].get('amazon_category_path','(未读取到)'))
    print('图片数量：',len(p['images']))
    print('主图链接：',p['images'][0] if p['images'] else '(未读取到)')
    print('图片顺序（最多四张）：')
    for index,photo in enumerate(p['images'],1):
        print(f'  {index}. {photo}')


if __name__=='__main__':
    main()
