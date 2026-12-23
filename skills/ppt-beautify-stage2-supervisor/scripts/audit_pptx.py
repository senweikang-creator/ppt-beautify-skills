"""Read-only OOXML checks. Does not render slides or test button clicks."""
import argparse
import sys
import hashlib
import json
import posixpath
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET

NS = {
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
}
VIDEO_EXTENSIONS = {'.mp4', '.m4v', '.mov', '.wmv', '.avi', '.mpeg', '.mpg', '.webm'}


def resolve(base, target):
    return posixpath.normpath(posixpath.join(base, target)).lstrip('/')


def rels(z, part):
    directory, filename = posixpath.split(part)
    name = posixpath.join(directory, '_rels', filename + '.rels')
    if name not in z.namelist():
        return {}
    return {r.get('Id'): r for r in ET.fromstring(z.read(name))}


def digest(z, name):
    h = hashlib.sha256()
    with z.open(name) as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def videos(z):
    return [n for n in z.namelist()
            if n.startswith('ppt/media/') and Path(n).suffix.lower() in VIDEO_EXTENSIONS]


def audit(path, expected_pages=None, original=None, require_all_videos=False):
    errors = []
    with ZipFile(path) as z:
        names = z.namelist()
        name_set = set(names)
        duplicates = [n for n, count in Counter(names).items() if count > 1]
        if duplicates:
            errors.append({'duplicate_package_parts': duplicates})
        bad_crc = z.testzip()
        if bad_crc:
            errors.append({'invalid_zip_crc': bad_crc})
        missing, external = [], []
        internal_count = 0
        for name in names:
            if not name.endswith('.rels'):
                continue
            base = '' if name == '_rels/.rels' else posixpath.dirname(posixpath.dirname(name))
            for r in ET.fromstring(z.read(name)):
                if r.get('TargetMode') == 'External':
                    external.append({'part': name, 'id': r.get('Id'), 'target': r.get('Target')})
                    continue
                internal_count += 1
                target = resolve(base, r.get('Target', ''))
                if target not in name_set:
                    missing.append({'part': name, 'id': r.get('Id'), 'target': target})
        if missing:
            errors.append({'missing_relationship_targets': missing})
        pres = ET.fromstring(z.read('ppt/presentation.xml'))
        mapping = rels(z, 'ppt/presentation.xml')
        ids = pres.find('p:sldIdLst', NS)
        ordered = []
        for sid in ([] if ids is None else ids):
            rid = sid.get('{' + NS['r'] + '}id')
            if rid not in mapping:
                errors.append({'missing_slide_relationship': rid})
                continue
            ordered.append(resolve('ppt', mapping[rid].get('Target', '')))
        if expected_pages is not None and len(ordered) != expected_pages:
            errors.append({'expected_pages': expected_pages, 'actual_pages': len(ordered)})
        pages = []
        for number, part in enumerate(ordered, 1):
            if part not in name_set:
                continue
            root = ET.fromstring(z.read(part))
            shape_ids = {n.get('id') for n in root.findall('.//p:cNvPr', NS)}
            bad_targets = sorted({n.get('spid') for n in root.findall('.//p:spTgt', NS)
                                  if n.get('spid') not in shape_ids})
            if bad_targets:
                errors.append({'page': number, 'invalid_timing_shape_targets': bad_targets})
            native = root.findall('.//p:sp', NS)
            video_objects = len(root.findall('.//a:videoFile', NS))
            pages.append({
                'page': number, 'part': part,
                'text_objects': sum(bool(n.findall('.//a:t', NS)) for n in native),
                'native_shapes_including_text': len(native),
                'connectors': len(root.findall('.//p:cxnSp', NS)),
                'picture_objects_including_video_posters': len(root.findall('.//p:pic', NS)),
                'video_objects': video_objects,
                'text': [''.join(n.itertext()) for n in root.findall('.//a:t', NS)],
            })
        embedded = videos(z)
        video_hashes = {n: digest(z, n) for n in embedded}
        original_check = None
        if original is not None:
            with ZipFile(original) as source:
                source_hashes = {n: digest(source, n) for n in videos(source)}
            unmatched = [n for n, h in video_hashes.items() if h not in source_hashes.values()]
            missing_original = [n for n, h in source_hashes.items() if h not in video_hashes.values()]
            original_check = {'all_embedded_videos_match_original': not unmatched,
                              'unmatched_embedded_videos': unmatched,
                              'original_videos_not_present': missing_original}
            if unmatched or (require_all_videos and missing_original):
                errors.append({'original_video_content_check': original_check})
        size = pres.find('p:sldSz', NS)
        return {
            'file': str(Path(path).resolve()), 'slide_count': len(ordered),
            'slide_size_emu': dict(size.attrib) if size is not None else None,
            'internal_relationship_count': internal_count,
            'external_relationships': external,
            'embedded_video_count': len(embedded), 'video_sha256': video_hashes,
            'original_video_check': original_check, 'pages': pages,
            'errors': errors, 'static_checks_passed': not errors,
            'rendering_checked': False, 'actual_button_clicks_verified': False,
            'scope': 'Static package checks only; inspect rendered slides and test actual playback separately.',
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pptx')
    parser.add_argument('--expected-pages', type=int)
    parser.add_argument('--original')
    parser.add_argument('--require-all-videos', action='store_true')
    args = parser.parse_args()
    if args.require_all_videos and not args.original:
        parser.error('--require-all-videos needs --original')
    result = audit(args.pptx, args.expected_pages, args.original, args.require_all_videos)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['static_checks_passed'] else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
