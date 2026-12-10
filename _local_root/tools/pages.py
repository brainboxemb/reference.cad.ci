"""Build the reference documentation website from tracked Markdown sources.

Projection follows the existing SCPF Pages pattern. Reference-local tooling.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote, unquote, urlsplit

REPO = "brainboxemb/reference.cad.ci"
LINK = re.compile(r"(?<!!)\[([^\]\n]+)\]\(([^()\s]+)\)")
SPECIAL = {"README.md": "docs/overview/", "AGENTS.md": "docs/agent-guidance/",
           "_local_root/README.md": "docs/local-development/", "site/README.md": "docs/website-source/",
           "docs/README.md": "docs/", "docs/dhf/README.md": "docs/engineering/"}


def route(path):
    if path in SPECIAL:
        return SPECIAL[path]
    if path.startswith("docs/dhf/"):
        relative = path.removeprefix("docs/dhf/")
    elif path.startswith("docs/"):
        relative = path.removeprefix("docs/")
    elif re.fullmatch(r"modules/[^/]+/(README\.md|docs/.+\.md)", path):
        relative = path.replace("/docs/", "/")
    else:
        return None
    if not relative.endswith(".md"):
        return None
    if relative.endswith("/README.md"):
        return "docs/" + relative.removesuffix("README.md")
    return "docs/" + relative.removesuffix(".md") + "/"


def project(root, site, sha, base):
    tracked = set(subprocess.check_output(
        ["git", "-C", str(root), "ls-files", "-z"], text=True).strip("\0").split("\0"))
    routes = {p: route(p) for p in sorted(tracked) if route(p)}
    if len(set(routes.values())) != len(routes):
        raise ValueError("documentation route collision")
    prefix = urlsplit(base).path.rstrip("/") + "/"
    def rewrite(path, body):
        result, fence = [], None
        for line in body.splitlines():
            mark = re.match(r"^\s*([\x60~]{3,})", line)
            if mark:
                ch = mark.group(1)[0]
                fence = None if fence == ch else ch if fence is None else fence
                result.append(line)
                continue
            def replace(match):
                label, link = match.groups()
                url = urlsplit(link)
                if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                    return match.group(0)
                dest = posixpath.normpath(posixpath.join(posixpath.dirname(path), unquote(url.path)))
                if dest.startswith("../"):
                    raise ValueError(f"link escapes source: {path}: {link}")
                fragment = "#" + url.fragment if url.fragment else ""
                target = dest if dest in routes else posixpath.join(dest, "README.md")
                if target in routes:
                    href = prefix + routes[target] + fragment
                else:
                    kind = "tree" if any(p.startswith(dest.rstrip("/") + "/") for p in tracked) else "blob"
                    if dest not in tracked and kind != "tree":
                        raise ValueError(f"missing source link: {path}: {link}")
                    href = f"https://github.com/{REPO}/{kind}/{sha}/{quote(dest)}" + fragment
                return f"[{label}]({href})"
            result.append(LINK.sub(replace, line) if fence is None else line)
        return "\n".join(result)
    for path, target in routes.items():
        raw = (root / path).read_text(encoding="utf-8")
        lines = raw.splitlines()
        title = lines[0][2:].strip() if lines and lines[0].startswith("# ") else Path(path).stem
        body = "\n".join(lines[1:]) if lines and lines[0].startswith("# ") else raw
        is_section = path.endswith("/README.md") and target not in (
            "docs/local-development/", "docs/website-source/")
        out = site / "content" / target / ("_index.md" if is_section else "index.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        front = {"title": title, "type": "docs"}
        if target == "docs/":
            front["weight"] = 1
        out.write_text("---\n" + "\n".join(
            f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in front.items()) +
            "\n---\n\n" + rewrite(path, body).strip() +
            f"\n\n[Source at this revision](https://github.com/{REPO}/blob/{sha}/{quote(path)})\n",
            encoding="utf-8")
    for section, title in (("architecture", "Architecture"), ("modules", "Source modules"),
                           ("specifications", "Specifications"), ("verification", "Verification"),
                           ("changes", "Change history"), ("notes", "Current plan and notes")):
        index = site / "content/docs" / section / "_index.md"
        if not index.exists():
            index.parent.mkdir(parents=True, exist_ok=True)
            index.write_text(f'---\ntitle: "{title}"\ntype: docs\n---\n', encoding="utf-8")
    return routes


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag in {"a", "link", "script", "img"}:
            values = dict(attrs)
            self.links.extend(values[k] for k in ("href", "src") if values.get(k))


def verify(site, routes, base):
    prefix = urlsplit(base).path.rstrip("/") + "/"
    for r in {"", "docs/", "examples/", "verification/", *routes.values()}:
        if not (site / r / "index.html").is_file():
            raise ValueError(f"missing generated route: {r}")
    errors = set()
    for path in site.rglob("*.html"):
        parser = Links()
        parser.feed(path.read_text(encoding="utf-8"))
        for href in parser.links:
            link = urlsplit(href)
            if link.scheme or link.netloc or not link.path.startswith(prefix):
                continue
            rel = unquote(link.path.removeprefix(prefix))
            if ".." in PurePosixPath(rel).parts:
                errors.add(href)
                continue
            dest = site / rel
            if dest.is_dir():
                dest = dest / "index.html"
            if not dest.is_file():
                errors.add(href)
    if errors:
        raise ValueError("missing local website links: " + ", ".join(sorted(errors)[:25]))


def build(root, output, base, mode):
    root, output = root.resolve(), output.resolve()
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if output.exists():
        raise ValueError("output must not exist")
    with tempfile.TemporaryDirectory(prefix="reference-pages-") as tmp:
        site = Path(tmp) / "site"
        shutil.copytree(root / "site", site)
        routes = project(root, site, sha, base)
        (site / "layouts/partials/cad/scope-status.html").write_text(
            '<div class="cad-section" data-cad-scope="main"><strong>Reference documentation</strong>'
            f' — source <code>{sha[:12]}</code>. '
            + ("PR preview; not deployed." if mode == "preview" else "MAIN documentation; not a product release.")
            + '</div>\n', encoding="utf-8")
        (site / "data/home.yml").write_text(
            "schema: 1\nblocks:\n"
            "  - type: hero\n    eyebrow: CAD engineering infrastructure\n    title: CAD CI Reference\n"
            "    lead: Shared CI, documentation, logging and versioned snapshots for CAD projects.\n"
            "    actions:\n      - label: Documentation\n        route: docs/\n        primary: true\n"
            "      - label: System architecture\n        route: docs/architecture/\n"
            "      - label: Current plan\n        route: docs/notes/plan/\n"
            "  - type: links\n    title: Start here\n    description: Read the maintained engineering sources.\n"
            "    items:\n      - label: CI architecture\n        description: PR Checks, CI Build and test planning.\n        route: docs/architecture/ci/\n"
            "      - label: Output architecture\n        description: BUILD, DOC, PAGES and LOG.\n        route: docs/architecture/outputs/\n"
            "      - label: Distribution\n        description: Independent tests and versioned snapshots.\n        route: docs/architecture/distribution/\n",
            encoding="utf-8")
        subprocess.run(["hugo", "--source", str(site), "--destination", str(output),
                        "--baseURL", base, "--minify"], check=True)
    verify(output, routes, base)
    (output / ".nojekyll").write_text("", encoding="utf-8")
    files = [{"path": p.relative_to(output).as_posix(), "size": p.stat().st_size,
              "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
             for p in sorted(output.rglob("*")) if p.is_file()]
    manifest = {"schema": 1, "kind": "reference-pages", "repository": REPO, "scope": "main",
                "source_sha": sha, "mode": mode, "base_url": base, "documents": routes,
                "files": files}
    (output / "pages-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"Rendered and verified {len(routes)} source documents at {sha}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", default="https://brainboxemb.github.io/reference.cad.ci/")
    parser.add_argument("--mode", choices=["preview", "main"], required=True)
    args = parser.parse_args()
    build(args.root, args.output, args.base_url, args.mode)


if __name__ == "__main__":
    main()
