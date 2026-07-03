"""Build reference_data/mes_webapi_v3_reference.json from AVEVA's own
"MES Web API V3 Reference.chm" file.

That CHM ships with every MES installation image (Docs folder) but is AVEVA's
copyrighted documentation, so it is not included in this repository. Point
this script at your own copy to (re)generate the local JSON reference the
MCP server's list_endpoints/describe_endpoint/describe_model tools read from.

Windows only: relies on the built-in HTML Help decompiler (hh.exe).

Usage:
    python scripts/extract_webapi_reference.py "C:\\path\\to\\MES Web API V3 Reference.chm"
"""

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

OUTPUT_PATH = (
    Path(__file__).resolve().parent.parent
    / "src" / "mes_mcp" / "reference_data" / "mes_webapi_v3_reference.json"
)


def decompile_chm(chm_path: Path, out_dir: Path) -> None:
    # hh.exe -decompile can silently no-op if handed a OneDrive placeholder /
    # not-yet-hydrated file, so we work from a plain local copy instead. It is
    # also just plain flaky in practice (asynchronous, no error reporting back
    # to the caller), so retry a handful of times before giving up.
    local_copy = out_dir.parent / chm_path.name
    local_copy.write_bytes(chm_path.read_bytes())

    for attempt in range(5):
        attempt_dir = out_dir if attempt == 0 else out_dir.parent / f"{out_dir.name}_{attempt}"
        subprocess.run(["hh.exe", "-decompile", str(attempt_dir), str(local_copy)], check=False)
        for _ in range(16):
            if any(attempt_dir.glob("*.hhc")):
                if attempt_dir != out_dir:
                    shutil.move(str(attempt_dir), str(out_dir))
                return
            time.sleep(0.5)
        print(f"  hh.exe attempt {attempt + 1}/5 produced no output, retrying...", file=sys.stderr)

    raise RuntimeError(
        f"hh.exe did not produce output after several attempts. Try running the command "
        f'manually and inspect its output: hh.exe -decompile "{out_dir}" "{local_copy}"'
    )


def strip_tags(s: str | None) -> str | None:
    if s is None:
        return None
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\xa0]+", " ", s)
    s = re.sub(r"\s*\n\s*", " ", s)
    return s.strip()


def parse_hhc(hhc_path: Path) -> list[tuple[str | None, str | None]]:
    content = hhc_path.read_text(encoding="cp1252", errors="ignore")
    entries = re.findall(r'<OBJECT type="text/sitemap">(.*?)</OBJECT>', content, re.S)
    items = []
    for e in entries:
        name_m = re.search(r'<param name="Name" value="([^"]*)"', e)
        local_m = re.search(r'<param name="Local" value="([^"]*)"', e)
        name = html.unescape(name_m.group(1)) if name_m else None
        local = local_m.group(1) if local_m else None
        items.append((name, local))
    return items


def parse_table_rows(section_html: str | None) -> list[dict]:
    if not section_html:
        return []
    rows = re.findall(r"<tr>(.*?)</tr>", section_html, re.S)
    out = []
    for r in rows:
        if re.search(r"<th", r):
            continue
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)
        if len(cells) < 2:
            continue
        name = strip_tags(cells[0])
        if not name:
            continue
        out.append(
            {
                "name": name,
                "description": strip_tags(cells[1]) if len(cells) > 1 else None,
                "type": strip_tags(cells[2]) if len(cells) > 2 else None,
            }
        )
    return out


def parse_operation_page(path: Path) -> dict:
    c = path.read_text(encoding="cp1252", errors="ignore")

    method_m = re.search(r'<td class="i-operation-kind Http(\w+)">', c)
    title_m = re.search(r'<td class="i-operation-page-title-text">([^<]*)</td>', c)
    resource_path_m = re.search(r'<span class="i-resource-path">([^<]*)</span>', c)

    desc_m = re.search(
        r'<div id="i-description-section-content"[^>]*>(.*?)</div>\s*'
        r'(?:<div class="i-section-heading"|</section>)',
        c, re.S,
    )

    resource_blocks = re.findall(
        r'<span class="i-section-heading-text">(Parameters|Request Headers)</span>'
        r'</div><div id="[^"]*" class="i-section-content"><table class="i-filtered-item-list">'
        r'(.*?)</table>',
        c, re.S,
    )
    parameters, request_headers = [], []
    for label, table_html in resource_blocks:
        (parameters if label == "Parameters" else request_headers).extend(
            parse_table_rows(table_html)
        )

    req_model_m = re.search(
        r'<span class="i-section-heading-text">Request\s*</span></div>'
        r'<div[^>]*class="i-section-content"><p>The request body is of type '
        r'<a href="[^"]*">([^<]*)</a>',
        c, re.S,
    )
    resp_model_m = re.search(
        r'<span class="i-section-heading-text">200 Response\s*</span></div>'
        r'<div[^>]*class="i-section-content"><p>The response body is of type '
        r'<a href="[^"]*">([^<]*)</a>',
        c, re.S,
    )
    remarks_m = re.search(
        r'<div class="i-section-heading" id="i-remarks-section-heading">.*?'
        r'<div id="i-remarks-section-content" class="i-section-content">(.*?)</div>\s*'
        r'(?:<div class="i-section-heading"|</section>)',
        c, re.S,
    )

    return {
        "name": strip_tags(title_m.group(1)) if title_m else None,
        "method": method_m.group(1).upper() if method_m else None,
        "path": strip_tags(resource_path_m.group(1)) if resource_path_m else None,
        "description": strip_tags(desc_m.group(1)) if desc_m else None,
        "parameters": parameters,
        "request_headers": request_headers,
        "request_model": strip_tags(req_model_m.group(1)) if req_model_m else None,
        "response_model": strip_tags(resp_model_m.group(1)) if resp_model_m else None,
        "remarks": strip_tags(remarks_m.group(1)) if remarks_m else None,
    }


def parse_model_page(path: Path) -> dict:
    c = path.read_text(encoding="cp1252", errors="ignore")

    title_m = re.search(r'<div class="i-page-title-text">([^<]*) JSON Schema</div>', c)
    desc_m = re.search(
        r'<div id="i-description-section-content"[^>]*>(.*?)</div>\s*'
        r'(?:<div class="i-section-heading"|</section>)',
        c, re.S,
    )
    props_m = re.search(
        r'<span class="i-section-heading-text">Properties</span></div>'
        r'<div[^>]*class="i-section-content"><table class="i-filtered-item-list">(.*?)</table>',
        c, re.S,
    )

    return {
        "name": strip_tags(title_m.group(1)) if title_m else None,
        "description": strip_tags(desc_m.group(1)) if desc_m else None,
        "properties": parse_table_rows(props_m.group(1)) if props_m else [],
    }


def build_reference(extracted_dir: Path) -> dict:
    hhc_candidates = list(extracted_dir.glob("*.hhc"))
    if not hhc_candidates:
        raise RuntimeError(f"No .hhc table-of-contents file found in {extracted_dir}")

    op_pattern = re.compile(r"^(V3_[A-Za-z0-9_]+)\s*\((Get|Post|Put|Delete)\)$")
    operations: dict[str, dict] = {}
    models: dict[str, dict] = {}

    for name, local in parse_hhc(hhc_candidates[0]):
        if not name or not local:
            continue
        topic_path = extracted_dir / local
        if not topic_path.exists():
            continue

        if op_pattern.match(name):
            op = parse_operation_page(topic_path)
            operations[op["name"] or name] = op
        elif name.endswith("JSON Schema"):
            model = parse_model_page(topic_path)
            models[model["name"] or name.replace(" JSON Schema", "")] = model

    return {"operations": operations, "models": models}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "chm_path", type=Path, nargs="?", help='Path to "MES Web API V3 Reference.chm"'
    )
    parser.add_argument(
        "--extracted-dir",
        type=Path,
        help=(
            "Skip decompiling and parse an already-decompiled folder instead "
            '(one you produced yourself with: hh.exe -decompile <dir> "MES Web API V3 Reference.chm"). '
            "Useful because hh.exe -decompile is flaky and reports no errors back to callers."
        ),
    )
    parser.add_argument(
        "--out", type=Path, default=OUTPUT_PATH, help="Where to write the reference JSON"
    )
    args = parser.parse_args()

    if args.extracted_dir:
        data = build_reference(args.extracted_dir)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Parsed {len(data['operations'])} operations and {len(data['models'])} models.")
        print(f"Wrote {args.out}")
        return

    if not args.chm_path or not args.chm_path.exists():
        sys.exit("Provide either a CHM path or --extracted-dir. See --help.")

    # Deliberately not using tempfile.TemporaryDirectory: mkdtemp() applies a
    # restrictive owner-only ACL that silently blocks hh.exe's decompile helper
    # from writing into it. A plain directory under %TEMP% works reliably.
    tmp = Path(tempfile.gettempdir()) / f"mes_webapi_chm_{int(time.time())}"
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        extracted_dir = tmp / "extracted"
        decompile_chm(args.chm_path, extracted_dir)
        data = build_reference(extracted_dir)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Parsed {len(data['operations'])} operations and {len(data['models'])} models.")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
