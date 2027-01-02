#!/usr/bin/env python3
# @file: sdk_lookup.py
# @desc: inspect installed Apple SDK declarations
"""Check AR and spatial APIs against the installed Apple SDK.

  sdk_lookup.py [--sdk SDK] NAME [NAME ...]            declaration and availability of each name
  sdk_lookup.py [--sdk SDK] --introduced 27.0          what a release added for this SDK's platform
  sdk_lookup.py [--sdk SDK] --deprecated [--since 26]  current deprecations and replacement notes
  sdk_lookup.py [--sdk SDK] --planned                 planned deprecations only
  sdk_lookup.py [--sdk SDK] --modules                  which AR modules this SDK ships

SDK is iphoneos (default), xros or macosx. Narrow any mode with --module NAME (repeatable).
Names may include an owner, as in ARPlaneAnchor.isClassificationSupported or Entity.init(named:in:).
Exit status: 0 on success, 1 for an inconclusive search, 2 on a usage or toolchain error.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

MODULES = (
    "ARKit", "RealityKit", "RealityFoundation", "RealityFoundationCloth", "RealityCoreDeformation",
    "RealityCoreRenderer", "RealityCoreTextureProcessing", "ShaderGraph", "_RealityKit_SwiftUI",
    "_RealityKit_ComputeGraph", "_ARKit_SwiftUI", "USDKit", "_USDKit_RealityKit", "RoomPlan", "QuickLook", "_QuickLook_SwiftUI",
    "SceneKit", "ModelIO", "Spatial", "SwiftUI", "SwiftUICore", "CompositorServices", "TabletopKit", "SpatialPreview",
    "GroupActivities", "FoveatedStreaming",
)
# RealityKit re-exports modules that live beside the public frameworks, so `import RealityKit` reaches them.
FRAMEWORK_DIRS = ("System/Library/Frameworks", "System/Library/SubFrameworks")
PLATFORM = {"iphoneos": "iOS", "iphonesimulator": "iOS", "xros": "visionOS", "xrsimulator": "visionOS", "macosx": "macOS"}
HEADER_PLATFORM = {"iOS": "ios", "visionOS": "visionos", "macOS": "macos"}
SWIFT_DECLARATION = r"\b(?:func|var|let|case|struct|class|enum|protocol|actor|typealias|macro|associatedtype)\s+"
SCOPE_HEADER = re.compile(r"\b(?:extension|struct|class|enum|protocol|actor)\s+([\w.:]+)")
AVAILABILITY = re.compile(r"@available\((?:[^()\"]|\"[^\"]*\")*\)")
OBJC_AVAILABILITY = re.compile(r"API_(?:AVAILABLE|UNAVAILABLE|DEPRECATED\w*)\((?:[^()\"]|\"[^\"]*\"|\([^()]*\))*\)")
HEADER_TYPE = re.compile(r"@(?:interface|protocol)\s+(\w+)\b(?!.*;)")
HEADER_EXPORTS = ("typedef", "extern", "FOUNDATION_EXTERN", "AR_EXTERN", "SCN_EXPORT", "QL_EXPORT")
ENUM_START = re.compile(r"typedef NS_(?:CLOSED_ENUM|ENUM|OPTIONS|ERROR_ENUM)\([^,]+,\s*(\w+)\s*\)\s*\{")
ENUM_CASE = re.compile(r"(\w+)\s*(?=API_|NS_SWIFT_NAME|=|,|$)")
SWIFT_CALL = re.compile(r"(?<![.\w])(?:(init)[?!]?|func\s+(\w+))\s*\((.*)\)")
# A leading underscore marks a declaration Apple exposes for its own modules, not for apps.
INTERNAL_NAME = re.compile(SWIFT_DECLARATION + r"_\w")
MAX_RESULTS = 12


def sdk_path(sdk):
    result = subprocess.run(["xcrun", "--sdk", sdk, "--show-sdk-path"], check=False, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"xcrun could not find SDK '{sdk}': {result.stderr.strip()}", file=sys.stderr)
        raise SystemExit(2)
    return Path(result.stdout.strip())


def sdk_name(sdk):
    """The versioned SDK name; the path alone can be an unversioned symlink target."""
    result = subprocess.run(["xcrun", "--sdk", sdk, "--show-sdk-version"], check=False, capture_output=True, text=True)
    return f"{sdk} {result.stdout.strip()}" if result.returncode == 0 else sdk


def swift_interfaces(root, modules):
    """ARKit's Swift API is an overlay under usr/lib/swift; the other modules sit inside their frameworks."""
    for name in modules:
        candidates = [root / folder / f"{name}.framework" / "Modules" / f"{name}.swiftmodule" for folder in FRAMEWORK_DIRS]
        candidates.append(root / "usr/lib/swift" / f"{name}.swiftmodule")
        for module in candidates:
            # One architecture is enough; the public API is the same in each.
            interfaces = sorted(module.glob("arm64*.swiftinterface"))
            if interfaces:
                yield name, interfaces[0]
                break


def header_files(root, modules):
    for name in modules:
        for folder in FRAMEWORK_DIRS:
            for header in sorted((root / folder / f"{name}.framework" / "Headers").glob("*.h")):
                yield name, header


def shorten(text, limit=260):
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"@_Concurrency(?:::|\.)", "@", text)
    text = re.sub(r"@_[\w.:]+(?:\([^)]*\))?\s*|@inlinable\s*|@export\(\w+\)\s*", "", text)
    # Interfaces qualify every type with its module, as Module::Type or Module.Type.
    text = re.sub(r"\b[A-Za-z_]\w*::", "", text)
    text = re.sub(r"\b(?:RealityFoundation|RealityKit|SwiftUICore|SwiftUI|Swift|Foundation|_Concurrency)\.", "", text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def walk_swift(interface):
    """Yield (declaration, own availability, enclosing availability, owner) for each declaration line."""
    scopes = []
    pending = []
    for line in interface.read_text(errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#")):
            continue
        pending.extend(AVAILABILITY.findall(stripped))
        remainder = AVAILABILITY.sub("", stripped).strip()
        if not remainder:
            continue
        # Other attributes can sit on their own line between @available and the declaration.
        if remainder.startswith("@") and not re.search(SWIFT_DECLARATION + r"|\b(?:extension|init|subscript)\b", remainder):
            continue
        inherited = [item for scope in scopes for item in scope["availability"]]
        owner = ".".join(scope["name"] for scope in scopes if scope["name"])
        yield remainder, list(pending), inherited, owner
        opens, closes = remainder.count("{"), remainder.count("}")
        for index in range(max(0, opens - closes)):
            header = SCOPE_HEADER.search(remainder)
            scopes.append({
                "availability": pending if index == 0 else [],
                "name": shorten(header.group(1)) if header and index == 0 else "",
            })
        for _ in range(max(0, closes - opens)):
            if scopes:
                scopes.pop()
        pending = []


def is_declaration_start(line):
    """A header line that opens a declaration, as opposed to a continuation line of one."""
    stripped = line.strip()
    return bool(HEADER_TYPE.search(stripped) or stripped.startswith(("@property", "- (", "+ (") + HEADER_EXPORTS))


def declares(stripped, name):
    """Whether this header line declares the name, not merely uses it as a parameter or property type."""
    exact = re.escape(name)
    # A deprecation message can name the replacement API; that is not a declaration of it.
    stripped = re.sub(r"\"[^\"]*\"", "", stripped.split("//", 1)[0])
    if re.search(rf"@(?:interface|protocol)\s+{exact}\b(?!\s*\()", stripped):
        return True
    if stripped.startswith(("- (", "+ (")):
        # Swift drops a selector's For/With/At tail, so displayTransform must find displayTransformForOrientation:.
        return bool(re.search(rf"\b{exact}(?:[A-Z]\w*)?(?=\s*[:;]|\s|$)", re.sub(r"\([^()]*\)", "", stripped)))
    if stripped.startswith("@property"):
        return bool(re.search(rf"\bgetter\s*=\s*{exact}\b|\b{exact}\s*(?:;|[A-Z_]+\b|$)", re.sub(r"<[^<>]*>", "", stripped)))
    if stripped.startswith(HEADER_EXPORTS):
        return bool(re.search(rf"\b{exact}\b", stripped))
    return False


def header_statement(lines, index):
    """Objective-C availability can sit on a continuation line, above an @interface, or after an enum's closing brace."""
    stripped = lines[index].strip()
    is_type = bool(HEADER_TYPE.search(stripped))
    statement = [stripped]
    if not is_type:
        for line in lines[index + 1:index + 15]:
            if ";" in statement[-1] or "{" in statement[-1]:
                break
            statement.append(line.strip())
    own = OBJC_AVAILABILITY.findall(" ".join(statement))
    if is_type or ENUM_START.match(stripped):
        for line in reversed(lines[max(0, index - 5):index]):
            if line.strip().startswith(("@", "}", "*/", "typedef")) or not line.strip():
                break
            own = OBJC_AVAILABILITY.findall(line) + own
    if ENUM_START.match(stripped):
        closing = next((line for line in lines[index:] if line.strip().startswith("}")), "")
        own += OBJC_AVAILABILITY.findall(closing)
    return own


def walk_headers(header):
    """Yield the line, owner, declaration, availability, enclosing availability and enum aliases."""
    lines = header.read_text(errors="replace").splitlines()
    owner = ""
    enum = enum_owner = ""
    enclosing = ()
    in_comment = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if in_comment:
            in_comment = "*/" not in stripped
            continue
        if stripped.startswith("/*"):
            in_comment = "*/" not in stripped
            continue
        if stripped == "@end":
            owner = ""
        if stripped.startswith(("//", "*", "#")):
            continue
        if enum:
            if stripped.startswith("}"):
                enum = ""
            elif case := ENUM_CASE.match(stripped):
                own = OBJC_AVAILABILITY.findall(stripped)
                yield index, enum_owner, stripped, own, enclosing, enum_names(enum, case.group(1))
            continue
        if not is_declaration_start(line):
            continue
        own = header_statement(lines, index)
        if start := ENUM_START.match(stripped):
            enum = start.group(1)
            closing = next((line for line in lines[index:] if line.strip().startswith("}")), "")
            renamed = re.search(r"NS_SWIFT_NAME\(([\w.]+)\)", closing)
            enum_owner = renamed.group(1) if renamed else enum
            enclosing = tuple(own)
        header_type = HEADER_TYPE.search(stripped)
        if header_type:
            owner = header_type.group(1)
        yield index, owner if not header_type else "", stripped, own, (), ()


def enum_names(enum, raw):
    """Map a Cocoa enum's cases to candidate Swift spellings, retaining the original header."""
    names = {raw}
    for prefix in (enum, enum.removesuffix("s")):
        suffix = raw.removeprefix(prefix)
        if suffix and suffix != raw and suffix[0].isupper():
            names.add(suffix[0].lower() + suffix[1:])
    return names


def swift_call_matches(line, name):
    match = SWIFT_CALL.search(line)
    if not match:
        return False
    base = match.group(1) or match.group(2)
    if name == base:
        return True
    labels = re.findall(r"(?:^|,)\s*(\w+)(?:\s+\w+)?\s*:(?!:)", match.group(3))
    return name == base + "(" + "".join(label + ":" for label in labels) + ")"


def relevant(attributes, platform):
    """Drop @available attributes that only speak for another platform, so the answer for this SDK stands out."""
    kept = []
    for attribute in attributes:
        labelled = re.match(r"@available\(\s*([A-Za-z]+)\s*,", attribute)
        if labelled and labelled.group(1) not in (platform, "anyAppleOS"):
            continue
        kept.append(attribute)
    return tuple(dict.fromkeys(kept))


def lookup(root, modules, names, platform, limit=MAX_RESULTS):
    queries = {name: name.rpartition(".")[::2] for name in names}
    patterns = {key: re.compile(SWIFT_DECLARATION + re.escape(key) + r"\b") for _, key in queries.values()}
    found = {name: [] for name in names}
    for module, interface in swift_interfaces(root, modules):
        for remainder, own, inherited, owner in walk_swift(interface):
            for name, (scope, key) in queries.items():
                if scope and owner != scope and not owner.endswith("." + scope):
                    continue
                if patterns[key].search(remainder) or ((key == "init" or "(" in key) and swift_call_matches(remainder, key)):
                    found[name].append((module, owner, shorten(remainder), relevant(own, platform), relevant(inherited, platform)))
    for module, header in header_files(root, modules):
        text = header.read_text(errors="replace")
        wanted = {name: (scope, key) for name, (scope, key) in queries.items()
                  if key and (key in text or key[0].upper() + key[1:] in text)}
        if not wanted:
            continue
        for index, owner, stripped, own, inherited, cases in walk_headers(header):
            for name, (scope, key) in wanted.items():
                if scope and owner != scope:
                    continue
                if key in cases or declares(stripped, key):
                    location = f"{module}/{header.name}:{index + 1}"
                    found[name].append((location, owner, shorten(stripped), tuple(own), inherited))

    missing = False
    for name, results in found.items():
        print(f"\n== {name}")
        if not results:
            missing = True
            print("   NO MATCH: inconclusive. Inspect the SDK interface or header and type-check a minimal call.")
            continue
        unique = list(dict.fromkeys(results))
        for module, owner, declaration, own, inherited in unique[:limit]:
            print(f"   {declaration}")
            print(f"     in: {module}{' / ' + owner if owner else ''}")
            print(f"     available: {' '.join(own) or 'not stated on the declaration'}")
            if inherited:
                print(f"     enclosing: {' '.join(inherited)}")
        if len(unique) > limit:
            print(f"   … {len(unique) - limit} more (raise --limit or specify the owner)")
    return 1 if missing else 0


def introduced_version(attributes, platform):
    """The version this platform first got the declaration, from shorthand or labelled @available forms."""
    for attribute in attributes:
        if re.search(r"deprecated|unavailable|obsoleted", attribute) and "introduced" not in attribute:
            continue
        labelled = re.search(rf"@available\(\s*{platform}\s*,[^)]*introduced:\s*([\d.]+)", attribute)
        shorthand = re.search(rf"[(,]\s*{platform} ([\d.]+)", attribute)
        match = labelled or shorthand
        if match:
            return match.group(1)
    return None


def list_introduced(root, modules, platform, version, limit):
    wanted = version if "." in version else version + ".0"
    header_pattern = re.compile(rf"API_AVAILABLE\((?:[^()]|\([^()]*\))*\b{HEADER_PLATFORM[platform]}\({re.escape(wanted)}\)")
    for module, interface in swift_interfaces(root, modules):
        rows = []
        for remainder, own, _inherited, owner in walk_swift(interface):
            if introduced_version(own, platform) != wanted:
                continue
            declaration = shorten(remainder.rstrip("{").strip(), 170)
            if INTERNAL_NAME.search(declaration):
                continue
            rows.append(f"{owner + ' › ' if owner and not remainder.startswith('extension') else ''}{declaration}")
        report(f"{module} (Swift), new in {platform} {wanted}", rows, limit)
    by_module = {}
    for module, header in header_files(root, modules):
        for index, owner, stripped, own, _, _ in walk_headers(header):
            if any(header_pattern.search(item) for item in own):
                by_module.setdefault(module, []).append(f"{header.name}:{index + 1}  {owner + ' › ' if owner else ''}{shorten(stripped, 150)}")
    for module, rows in by_module.items():
        report(f"{module} (headers), new in {platform} {wanted}", rows, limit)


def version_tuple(text):
    return tuple(int(part) for part in text.split(".") if part.isdigit())


def list_deprecated(root, modules, platform, since, limit, planned=False):
    floor = version_tuple(since) if since else ()
    label = "planned deprecations" if planned else "deprecated"

    def include(version):
        number = version_tuple(version) if version else ()
        return number >= floor and (number >= (100000,)) == planned

    swift_pattern = re.compile(rf"@available\(\s*(?:{platform}|anyAppleOS|\*)\s*,(?P<body>.*deprecated.*)\)$")
    header_pattern = re.compile(rf"API_DEPRECATED\w*\((?P<body>.*\b{HEADER_PLATFORM[platform]}\([\d.]+,\s*(?P<version>[\d.]+)\).*)\)$")
    for module, interface in swift_interfaces(root, modules):
        rows = []
        for remainder, own, _inherited, owner in walk_swift(interface):
            for attribute in own:
                match = swift_pattern.match(attribute)
                if not match:
                    continue
                version = re.search(r"deprecated:\s*([\d.]+)", match.group("body"))
                # Apple marks planned deprecations with a placeholder version of 100000.
                if not include(version.group(1) if version else None):
                    continue
                note = re.search(r"(?:message|renamed):\s*\"([^\"]*)\"", match.group("body"))
                declaration = shorten(remainder.rstrip("{").strip(), 140)
                if INTERNAL_NAME.search(declaration):
                    continue
                rows.append(f"[{version.group(1) if version else 'any'}] {owner + ' › ' if owner else ''}{declaration}  →  {note.group(1) if note else 'no note'}")
        report(f"{module} (Swift), {label} on {platform}", list(dict.fromkeys(rows)), limit)
    by_module = {}
    for module, header in header_files(root, modules):
        for index, owner, stripped, own, _, _ in walk_headers(header):
            for item in own:
                match = header_pattern.match(item)
                if not match or not include(match.group("version")):
                    continue
                note = re.search(r"\"([^\"]*)\"", match.group("body"))
                by_module.setdefault(module, []).append(
                    f"[{match.group('version')}] {header.name}:{index + 1}  {owner + ' › ' if owner else ''}{shorten(stripped, 110)}  →  {note.group(1) if note else 'no note'}")
    for module, rows in by_module.items():
        report(f"{module} (headers), {label} on {platform}", list(dict.fromkeys(rows)), limit)


def report(title, rows, limit):
    if not rows:
        return
    print(f"\n== {title}: {len(rows)}")
    for row in rows[:limit]:
        print(f"   {row}")
    if len(rows) > limit:
        print(f"   … {len(rows) - limit} more (raise --limit or narrow with --module)")


def list_modules(root):
    swift = dict(swift_interfaces(root, MODULES))
    for name in MODULES:
        has_headers = any((root / folder / f"{name}.framework" / "Headers").is_dir() for folder in FRAMEWORK_DIRS)
        kinds = [kind for kind, present in (("Swift interface", name in swift), ("headers", has_headers)) if present]
        print(f"   {name}: {', '.join(kinds) if kinds else 'not in this SDK'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sdk", default="iphoneos", choices=sorted(PLATFORM), help="SDK to search (default: iphoneos)")
    parser.add_argument("--module", action="append", metavar="NAME", help="limit to this module; repeatable")
    parser.add_argument("--introduced", metavar="VERSION", help="list declarations this platform gained in VERSION, e.g. 27.0")
    deprecations = parser.add_mutually_exclusive_group()
    deprecations.add_argument("--deprecated", action="store_true", help="list current deprecations for this platform")
    deprecations.add_argument("--planned", action="store_true", help="list only SDK placeholder deprecations")
    parser.add_argument("--since", metavar="VERSION", help="with --deprecated, only those deprecated in VERSION or later")
    parser.add_argument("--modules", action="store_true", help="list the AR modules present in this SDK")
    parser.add_argument("--limit", type=int, help="rows per module in lists (60), or per lookup (12)")
    parser.add_argument("names", nargs="*", metavar="NAME", help="symbol, optionally qualified by its owner or Swift argument labels")
    arguments = parser.parse_args()
    if arguments.limit is not None and arguments.limit < 1:
        parser.error("--limit must be positive")

    root = sdk_path(arguments.sdk)
    platform = PLATFORM[arguments.sdk]
    modules = tuple(arguments.module) if arguments.module else MODULES
    print(f"SDK: {sdk_name(arguments.sdk)} ({root.name})")
    if arguments.modules:
        list_modules(root)
        return 0
    if arguments.introduced:
        list_introduced(root, modules, platform, arguments.introduced, arguments.limit or 60)
        return 0
    if arguments.deprecated or arguments.planned:
        list_deprecated(root, modules, platform, arguments.since, arguments.limit or 60, arguments.planned)
        return 0
    if not arguments.names:
        parser.error("give at least one NAME, or one of --introduced, --deprecated, --modules")
    return lookup(root, modules, arguments.names, platform, arguments.limit or MAX_RESULTS)


if __name__ == "__main__":
    sys.exit(main())
