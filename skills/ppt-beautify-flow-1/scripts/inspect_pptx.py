"""Inspect a local PPTX in presentation order. No rendering or external links."""
import argparse
import sys
import json
import posixpath
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from urllib.parse import unquote


def tag(node):
    return node.tag.rsplit("}", 1)[-1]


def attrs(node):
    if node is None:
        return {}
    return {k.rsplit("}", 1)[-1]: v for k, v in node.attrib.items()}


def rels(z, part):
    folder, file = posixpath.split(part)
    path = posixpath.join(folder, "_rels", file + ".rels")
    if path not in z.namelist():
        return {}
    answer = {}
    for ref in ET.fromstring(z.read(path)):
        if ref.get("TargetMode", "Internal") != "Internal":
            continue
        raw = unquote(ref.get("Target", ""))
        target = posixpath.normpath(posixpath.join(folder, raw)).lstrip("/")
        if target.startswith("ppt/"):
            answer[ref.get("Id")] = target
    return answer


def paragraphs(node):
    for para in node.iterfind(".//{*}p"):
        value = "".join((x.text or "") if tag(x) == "t" else "\n" if tag(x) == "br" else ""
                        for x in para.iter()).strip()
        if value:
            yield value


def objects(tree, refs, prefix=""):
    for number, obj in enumerate(tree, 1):
        kind = tag(obj)
        if kind in {"nvGrpSpPr", "grpSpPr"}:
            continue
        order = prefix + str(number)
        record = {"order": order, "kind": kind}
        meta = attrs(obj.find("./*/{*}cNvPr"))
        if "name" in meta:
            record["name"] = meta["name"]
        if meta.get("hidden") in {"1", "true"}:
            record["hidden"] = True
        trans = obj.find("./*/{*}xfrm")
        if trans is None:
            trans = obj.find("./{*}xfrm")
        if trans is not None:
            record["local_emu"] = {tag(x): attrs(x) for x in trans}
            record["local_emu"].update(attrs(trans))
        if kind in {"grpSp", "AlternateContent", "Choice", "Fallback"}:
            yield record
            yield from objects(obj, refs, order + ".")
            continue
        lines = list(paragraphs(obj))
        if lines:
            record["text"] = lines
        media = {}
        for x in obj.iter():
            if tag(x) in {"blip", "svgBlip", "videoFile", "audioFile", "media", "chart", "relIds"}:
                for rid in attrs(x).values():
                    if rid in refs:
                        media[rid] = refs[rid]
        if media:
            record["parts"] = media
        crop = obj.find(".//{*}srcRect")
        if crop is not None:
            record["crop_100000"] = attrs(crop)
        yield record


def export(z, refs, rid, page, directory):
    entry = refs.get(rid, "")
    suffix = posixpath.splitext(entry)[1].lower()
    if not entry.startswith("ppt/media/") or suffix not in {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff"}:
        raise ValueError("Choose an internal bitmap relationship on this slide.")
    root = Path(directory).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected existing authorized working directory.")
    if root == Path(root.anchor):
        raise ValueError("Choose a project work directory, not a filesystem root.")
    if not rid.isascii() or not rid.isalnum():
        raise ValueError("Invalid relationship ID.")
    dest = root / f"slide{page:02d}_{rid}{suffix}"
    data = z.read(entry)
    with dest.open("xb") as handle:
        handle.write(data)
    return str(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("page", type=int, nargs="?")
    parser.add_argument("--extract", metavar="RID")
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    if bool(args.extract) != bool(args.work) or (args.extract and args.page is None):
        parser.error("Use PAGE --extract RID --work EXISTING_DIR together.")
    with ZipFile(args.deck, "r") as z:
        pres = "ppt/presentation.xml"
        root = ET.fromstring(z.read(pres))
        p_refs = rels(z, pres)
        slides = [p_refs[next(v for k, v in x.attrib.items() if k.endswith("}id"))]
                  for x in root.find("{*}sldIdLst")]
        if args.page is not None and not 1 <= args.page <= len(slides):
            parser.error(f"Slide must be in 1..{len(slides)}.")
        result = {"count": len(slides), "size_emu": attrs(root.find("{*}sldSz")), "slides": []}
        for i, part in enumerate(slides, 1):
            if args.page is not None and i != args.page:
                continue
            s = ET.fromstring(z.read(part))
            item = {"page": i, "part": part, "hidden": s.get("show") in {"0", "false"}}
            result["slides"].append(item)
            if args.page is None:
                item["first_text"] = next(paragraphs(s), "")[:80]
                item["pictures"] = len(s.findall(".//{*}pic"))
                item["video"] = s.find(".//{*}videoFile") is not None
                continue
            refs = rels(z, part)
            item["relationships"] = refs
            tree = s.find("./{*}cSld/{*}spTree")
            item["objects_back_to_front"] = list(objects(tree, refs)) if tree is not None else []
            if args.extract:
                item["saved"] = export(z, refs, args.extract, i, args.work)
        print(json.dumps(result, ensure_ascii=False, indent=2 if args.page else None))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
