"""Read-only PPTX inventory, direct-merge checks and render comparison. Python 3.9+."""
import argparse
import hashlib
import json
import posixpath as path
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from functools import lru_cache
from urllib.parse import unquote
from zipfile import ZipFile

def tag(el):
    return el.tag.rsplit('}', 1)[-1]

def attr(el, key):
    return next((v for k, v in el.attrib.items() if k.rsplit('}', 1)[-1] == key), None)

def relfile(part):
    return path.join(path.dirname(part), '_rels', path.basename(part) + '.rels')

def links(z, part):
    rp = relfile(part)
    if rp not in z.NameToInfo:
        return {}
    result = {}
    for e in ET.fromstring(z.read(rp)):
        key = e.attrib['Id']
        if key in result:
            raise ValueError('duplicate relationship: ' + rp + ' ' + key)
        kind = e.attrib['Type'].rsplit('/', 1)[-1]
        target = e.attrib['Target']
        ext = e.get('TargetMode') == 'External'
        if not ext:
            name = target.split('#', 1)[0]
            target = path.normpath(path.join(path.dirname(part), name)).lstrip('/') if name else part
            if target not in z.NameToInfo:
                target = unquote(target)
        result[key] = (kind, target, ext)
    return result

def digest(z, name):
    h = hashlib.sha256()
    with z.open(name) as f:
        while True:
            block = f.read(1024 * 1024)
            if not block:
                return h.hexdigest()
            h.update(block)

def inspect(filename, hashes=False, page=None):
    result = dict(file=str(filename), slides=[], broken=[], external=[], relationships=0)
    with ZipFile(filename) as z:
        if len(z.namelist()) != len(z.NameToInfo):
            raise ValueError('duplicate ZIP entries')
        main = 'ppt/presentation.xml'
        pres = ET.fromstring(z.read(main))
        size = pres.find('{*}sldSz')
        result['emu'] = [int(size.get(k)) for k in ('cx', 'cy')] if size is not None else []
        rels = links(z, main)
        order = [rels[e.get(next(k for k in e.attrib if k.endswith('}id')))][1]
                 for e in pres.findall('./{*}sldIdLst/{*}sldId')]
        result['count'] = len(order)
        if page is not None and not 1 <= page <= len(order):
            raise ValueError('slide number out of range')
        for rp in z.namelist():
            if not rp.endswith('.rels'):
                continue
            part = path.join(path.dirname(path.dirname(rp)), path.basename(rp)[:-5])
            for key, (kind, dest, ext) in links(z, part).items():
                result['relationships'] += 1
                if ext:
                    result['external'].append([part, key, kind])
                elif dest not in z.NameToInfo:
                    result['broken'].append([part, key, dest])
        cached = lru_cache(maxsize=None)(lambda name: digest(z, name))
        for idx, part in enumerate(order, 1):
            if page is not None and page != idx:
                continue
            data = z.read(part)
            rt = ET.fromstring(data)
            tree = rt.find('./{*}cSld/{*}spTree')
            if tree is None:
                raise ValueError('missing shape tree: ' + part)
            rel = links(z, part)
            assets = {}
            counts = Counter(dict(text=0, geometry=0, pictures=0, videos=0, audio=0,
                                  groups=0, tables=0, charts=0, other_frames=0))
            movies = []
            for el in tree.iter():
                kind = tag(el)
                if kind == 'sp':
                    counts['text' if any((e.text or '').strip() for e in el.findall('.//{*}t')) else 'geometry'] += 1
                elif kind == 'cxnSp':
                    counts['geometry'] += 1
                elif kind == 'grpSp':
                    counts['groups'] += 1
                elif kind == 'graphicFrame':
                    what = ('tables' if el.find('.//{*}tbl') is not None else
                            'charts' if el.find('.//{*}chart') is not None else 'other_frames')
                    counts[what] += 1
                elif kind == 'pic':
                    video = el.find('.//{*}videoFile')
                    if video is not None:
                        counts['videos'] += 1
                        c = el.find('.//{*}cNvPr')
                        sid = c.get('id') if c is not None else None
                        key = attr(video, 'link')
                        embedded = [attr(x, 'embed') for x in el.findall('.//{*}media')]
                        primary = rel.get(key)
                        same = bool(primary and not primary[2] and any(
                            k in rel and not rel[k][2] and rel[k][1] == primary[1] for k in embedded))
                        timed = any(t.get('spid') == sid for t in rt.findall('.//{*}video//{*}spTgt'))
                        movies.append(dict(id=sid, link=key, embed=embedded, paired=same, timed=timed))
                    elif any(tag(x) in ('audioFile', 'wavAudioFile') for x in el.iter()):
                        counts['audio'] += 1
                    else:
                        counts['pictures'] += 1
            for key, (kind, name, ext) in rel.items():
                if ext or name not in z.NameToInfo:
                    continue
                if kind in ('image', 'video', 'audio', 'media', 'chart', 'oleObject', 'package') or name.startswith('ppt/media/'):
                    assets[key] = dict(kind=kind, path=name, bytes=z.getinfo(name).file_size,
                                       sha256=cached(name) if hashes else None)
            for el in rt.iter():
                for k, v in el.attrib.items():
                    if v and '/relationships}' in k and v not in rel:
                        result['broken'].append([part, tag(el), v])
            text = '\n'.join(e.text or '' for e in rt.findall('.//{*}t'))
            result['slides'].append(dict(page=idx, part=part, objects=dict(counts), assets=assets,
                movies=movies, text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                xml_sha256=hashlib.sha256(data).hexdigest()))
    return result

def verify(args):
    deck = inspect(args.deck, True)
    findings = []
    if deck['broken'] or deck['external']:
        findings.append('review broken or external relationships')
    if len(args.pages) != deck['count']:
        findings.append('different page count')
    for dest, filename in zip(deck['slides'], args.pages):
        src = inspect(filename, True)
        n = dest['page']
        if src['count'] != 1 or src['broken'] or src['external'] or src['emu'] != deck['emu']:
            findings.append([n, 'input not a matching self-contained single slide', filename])
            continue
        item = src['slides'][0]
        for key in ('objects', 'text_sha256', 'xml_sha256', 'movies'):
            if item[key] != dest[key]:
                findings.append([n, key])
        def assets(slide):
            return {k:(v['kind'], v['sha256']) for k,v in slide['assets'].items()}
        if assets(item) != assets(dest):
            findings.append([n, 'direct asset relationship or bytes changed'])
    if args.source:
        original = inspect(args.source, True)
        def videos(doc):
            return Counter((s['page'], v['sha256']) for s in doc['slides']
                           for v in s['assets'].values() if v['kind'] == 'video')
        if videos(original) != videos(deck):
            findings.append('video bytes, counts or source page mapping changed')
        if original['broken'] or original['external']:
            findings.append('review external or broken relationships in source')
    return dict(count=deck['count'], relationships=deck['relationships'],
                pages=[dict(page=s['page'], objects=s['objects'], movies=s['movies']) for s in deck['slides']],
                review=findings), bool(findings)

def compare(a, b):
    from PIL import Image, ImageChops, ImageStat
    with Image.open(a) as x, Image.open(b) as y:
        if x.size != y.size:
            raise ValueError('render sizes differ; export both at the same resolution')
        delta = ImageChops.difference(x.convert('RGB'), y.convert('RGB'))
    r,g,b = delta.split()
    peak = ImageChops.lighter(ImageChops.lighter(r,g),b)
    return dict(size=delta.size, bounds_exclusive=delta.getbbox(),
                changed_pixels=delta.width * delta.height - peak.histogram()[0],
                mean_absolute_channel_difference=sum(ImageStat.Stat(delta).mean) / 3,
                max_channel_difference=peak.getextrema()[1])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    inv = sub.add_parser('inspect')
    inv.add_argument('deck')
    inv.add_argument('--page', type=int)
    inv.add_argument('--hash', action='store_true')
    check = sub.add_parser('verify')
    check.add_argument('deck')
    check.add_argument('--pages', nargs='+', required=True)
    check.add_argument('--source')
    diff = sub.add_parser('compare')
    diff.add_argument('baseline')
    diff.add_argument('render')
    args = parser.parse_args()
    failed = False
    if args.action == 'inspect':
        result = inspect(args.deck, args.hash, args.page)
        failed = bool(result['broken'])
    elif args.action == 'verify':
        result, failed = verify(args)
    else:
        result = compare(args.baseline, args.render)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(failed)

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
