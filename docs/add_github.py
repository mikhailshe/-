"""Подставляет уже опубликованную ссылку в копию записки. Ничего не публикует."""
from pathlib import Path
import re
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PLACEHOLDER = 'GitHub — адрес репозитория не указан.'
SOURCE = HERE / 'Lab10.docx'


def public_url(text):
    url = text.strip().rstrip('/').removesuffix('.git')
    match = re.fullmatch(r"https://github\.com/([a-zA-Z0-9][a-zA-Z0-9-]{0,38})/([a-zA-Z0-9_.-]{1,100})", url)
    if not match or match[2] in {'.', '..'}:
        raise ValueError("Введите HTTPS-адрес репозитория GitHub без /tree/, параметров и данных входа.")
    return url


def download(url):
    request = Request(url, headers={'User-Agent':'CoreBiz-Report-Check'})
    with urlopen(request, timeout=12) as response:
        if response.status != 200:
            raise ValueError("Страница недоступна без входа.")
        return response.read(500000)


def verify(url):
    """Проверка открытого доступа и двух файлов из основной ветки."""
    download(url)
    slug = url.removeprefix('https://github.com/')
    for prefix in ('', 'corebiz/'):
        try:
            for path in ('events/analytics.py', 'events/templates/events/event/detail.html'):
                actual = download(f'https://raw.githubusercontent.com/{slug}/HEAD/{prefix}{path}')
                expected = (HERE.parent / path).read_bytes()
                if actual.replace(b'\r\n', b'\n') != expected.replace(b'\r\n', b'\n'):
                    break
            else:
                return
        except URLError:
            continue
    raise ValueError("Не удалось подтвердить совпадение карточки и аналитики с основной веткой.")


def attach(url, source=SOURCE):
    url = public_url(url)
    target = source.with_name('Lab10-GitHub.docx')
    if target.exists():
        raise FileExistsError("Файл Lab10-GitHub.docx уже существует. Перенесите его перед новым запуском.")
    with ZipFile(source) as src:
        body = src.read('word/document.xml').decode('utf-8')
        rels = src.read('word/_rels/document.xml.rels').decode('utf-8')
        if body.count(PLACEHOLDER) != 1 or 'rIdCoreBizGitHub' in rels:
            raise ValueError("В исходнике не найдено единственное поле ссылки.")
        at = body.index(PLACEHOLDER)
        begin = body.rindex('<w:r>', 0, at)
        end = body.index('</w:r>', at) + len('</w:r>')
        run = body[begin:end].replace(PLACEHOLDER, url)
        body = (body[:begin] + '<w:hyperlink r:id="rIdCoreBizGitHub">' + run
                + '</w:hyperlink>' + body[end:])
        rel = ('<Relationship Id="rIdCoreBizGitHub" '
               'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
               f'Target="{url}" TargetMode="External"/>')
        rels = rels.replace('</Relationships>', rel+'</Relationships>')
        for xml in (body,rels):
            ElementTree.fromstring(xml)
        patched = {'word/document.xml':body.encode(), 'word/_rels/document.xml.rels':rels.encode()}
        with ZipFile(target,'x') as out:
            for member in src.infolist():
                data = patched[member.filename] if member.filename in patched else src.read(member)
                out.writestr(member, data)
    with ZipFile(target) as result:
        if result.testzip() or url.encode() not in result.read('word/_rels/document.xml.rels'):
            raise ValueError("Не удалось проверить выходной документ.")
    return target


def main():
    text = sys.argv[1] if len(sys.argv) > 1 else input("Публичная ссылка на проект GitHub: ")
    try:
        url = public_url(text)
        verify(url)
        result = attach(url)
    except (OSError, ValueError, URLError) as exc:
        raise SystemExit(f"Ссылка не подставлена. {exc}")
    print(f"Готово: {result.name}. Откройте копию в Word и сохраните её в PDF.")


if __name__ == '__main__':
    main()
