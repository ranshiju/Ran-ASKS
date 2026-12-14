"""Offline extraction of the main article from a saved MIME web archive."""
from email import policy
from email.parser import BytesParser
from pathlib import Path
import re


def extract(path: Path) -> str:
    from lxml import etree, html

    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    part = message.get_body(preferencelist=('html',))
    if part is None or part.get_content_type() != 'text/html':
        raise ValueError('MHTML 主页面缺少可读取的 HTML 正文')
    payload = part.get_payload(decode=True)
    charset = part.get_content_charset()
    parser = html.HTMLParser(no_network=True)
    if not payload or not payload.strip():
        raise ValueError('MHTML 的 HTML 主页面为空')
    try:
        if charset:
            payload = payload.decode(charset)
        elif not re.search(br'<meta\b[^>]*charset\s*=', payload[:4096], re.I):
            payload = payload.decode('utf-8-sig')
        doc = html.document_fromstring(payload, parser=parser)
    except (LookupError, UnicodeError, ValueError, etree.ParserError) as exc:
        raise ValueError(f'MHTML 主页面解码或解析失败（编码 {charset or "自动识别"}）') from exc
    for noise in doc.xpath('//script|//style|//nav|//footer|//aside|//form|//iframe|//template|//noscript|//*[@hidden]'):
        noise.drop_tree()
    candidates = doc.xpath('//*[@itemprop="articleBody" or contains(concat(" ",normalize-space(@class)," "),'
                           '" gp-article ") or @id="vsb_content" or @id="article-content"]')
    if not candidates:
        candidates = doc.xpath('//article') or doc.xpath('//main')
    if len(candidates) != 1:
        raise ValueError('MHTML 无法唯一定位文章正文')
    body = candidates[0]
    title = ' '.join((doc.findtext('.//title') or '').split())
    paragraph_tags = {'p', 'li', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'tr', 'div', 'section', 'br'}
    fragments = []

    def visit(node):
        if node.tag in paragraph_tags:
            fragments.append('\n')
        if node.text:
            fragments.append(node.text.replace('\n', ' '))
        for child in node:
            if isinstance(child.tag, str):
                visit(child)
            if child.tail:
                fragments.append(child.tail.replace('\n', ' '))
        if node.tag in paragraph_tags:
            fragments.append('\n')

    visit(body)
    paragraphs = [' '.join(line.split()) for line in ''.join(fragments).splitlines() if line.strip()]
    if not paragraphs:
        raise ValueError('MHTML 文章正文为空')
    header = ['# ' + title] if title else []
    parent = body.getparent()
    if parent is not None:
        for item in parent.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," articleAuthor ")]'):
            value = ' '.join(item.text_content().split())
            if value and value not in header:
                header.append(value)
    dates = doc.xpath('/html/head/meta[@property="article:published_time" or @itemprop="datePublished"]/@content')
    if not dates:
        article = body.xpath('ancestor-or-self::article[1]')
        scope = article[0] if article else body
        dates = scope.xpath('.//time[@itemprop="datePublished"]/@datetime') or scope.xpath('.//time/@datetime')
    if len(set(dates)) == 1:
        header.append('发布日期：' + dates[0])
    return '\n\n'.join(header + paragraphs) + '\n'
