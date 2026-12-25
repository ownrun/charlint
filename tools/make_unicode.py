"""Regenerate charlint_unicode.py from pinned Unicode data: python3 tools/make_unicode.py > charlint_unicode.py"""

import io
import json
import re
import tarfile
import textwrap
import urllib.request

UNICODE = "18.0.0"
CLDR = "49.1.0"
LETTER_LANGUAGES = ["ru", "uk"]


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


def ranges(codes):
    merged = []
    for code in sorted(codes):
        if merged and code == merged[-1][1] + 1:
            merged[-1][1] = code
        else:
            merged.append([code, code])
    return " ".join(f"{low:X}" if low == high else f"{low:X}-{high:X}" for low, high in merged)


def ucd(file, value):
    """Return the code points by property value, for the lines of a Unicode data file that match."""
    found = {}
    text = fetch(f"https://www.unicode.org/Public/{UNICODE}/ucd/{file}").decode()
    for low, high, name in re.findall(rf"^([0-9A-F]+)(?:\.\.([0-9A-F]+))?\s*; {value}", text, re.M):
        found.setdefault(name, set()).update(range(int(low, 16), int(high or low, 16) + 1))
    return found


def characters():
    """Return the general category and the name of every assigned character."""
    kinds, names = {}, {}
    text = fetch(f"https://www.unicode.org/Public/{UNICODE}/ucd/UnicodeData.txt").decode()
    for line in text.splitlines():
        code, name, kind = line.split(";")[:3]
        code = int(code, 16)
        if name.endswith(", First>"):
            first = code
        elif name.endswith(", Last>"):
            kinds.update(dict.fromkeys(range(first, code + 1), kind))
        else:
            kinds[code] = kind
            names[code] = name
    return kinds, names


def cldr(package, pattern):
    """Yield the JSON files of a CLDR package whose path matches."""
    data = fetch(f"https://registry.npmjs.org/{package}/-/{package}-{CLDR}.tgz")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive:
            if re.fullmatch(pattern, member.name):
                yield json.load(archive.extractfile(member))


def languages():
    """Return CLDR's character sets by language code."""
    found = {}
    for document in cldr("cldr-misc-full", "package/main/[^/]+/characters.json"):
        ((code, content),) = document["main"].items()
        found[code] = content["characters"]
    return found


def letters_of(code):
    letters = sets[code]["exemplarCharacters"].removeprefix("[").removesuffix("]").replace(" ", "")
    if re.search(r"[-{}\\\[\]]", letters):
        raise SystemExit(f"{code}: this set uses range or group syntax, which this script does not read")
    return {ord(char) for char in letters + letters.upper()}


def punctuation(code):
    """Return the non-ASCII punctuation, symbols, spaces and joiners that are normal in a language."""
    text = "".join(sets[code].get(key, "") for key in ("punctuation", "auxiliary", "numbers"))
    text = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda match: chr(int(match[1], 16)), text)
    kinds = ("Pd", "Pi", "Pf", "Po", "Ps", "Pe", "Sm", "So", "Zs", "Cf")
    return {ord(char) for char in text if ord(char) > 0x7E and category[ord(char)] in kinds}


category, names = characters()
sets = languages()
table = ucd("Scripts.txt", r"(\w+) # [LM]")  # letters and marks only
shared = table.pop("Common") | table.pop("Inherited")
table.update((code, letters_of(code)) for code in LETTER_LANGUAGES)

codes = {code: code for code in sets}
# A region can imply a script: zh-TW means zh-Hant-TW.
likely = next(cldr("cldr-core", "package/supplemental/likelySubtags.json"))["supplemental"]["likelySubtags"]
for short, full in likely.items():
    language_script = full.rpartition("-")[0]
    if short not in sets and re.fullmatch("[a-z]+-[A-Z]{2}", short) and {full, language_script} & set(sets):
        codes[short] = full if full in sets else language_script

normal = {}
for code in sorted(codes, key=lambda code: (code.count("-"), code)):
    parent = code.rpartition("-")[0]
    while parent and parent not in normal:
        parent = parent.rpartition("-")[0]
    if not parent or normal[parent] != punctuation(codes[code]):  # charlint falls back from pt-BR to pt
        normal[code] = punctuation(codes[code])
if hidden := {0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069} & set().union(*normal.values()):
    raise SystemExit(f"CLDR now lists text-direction overrides, which must stay blocked: {hidden}")

emoji = {code for code in ucd("emoji/emoji-data.txt", r"(Emoji)\s")["Emoji"] if code > 0x7E}  # not digits, # and *
invisible = ucd("DerivedCoreProperties.txt", r"(Default_Ignorable_Code_Point)\s")["Default_Ignorable_Code_Point"]
blocks = ucd("Blocks.txt", r"(General Punctuation|Box Drawing)$")
symbols = {code for code, kind in category.items() if kind in ("Sm", "So")}
hidden = {code for code in range(0x110000) if category.get(code, "Cn")[0] in "ZC"} | invisible
hidden -= {0x20, *range(0xD800, 0xE000)}

print('"""Everything charlint knows about characters. Generated by tools/make_unicode.py; do not edit.\n')
print(f"Alphabets: Unicode {UNICODE}, Scripts.txt, with its script names.")
print(f"Languages: Unicode CLDR {CLDR}, with its locale codes. Letters are the main exemplar characters plus capitals.")
print(f"Emoji, symbols, hidden characters and names: Unicode {UNICODE}, emoji-data.txt, UnicodeData.txt,")
print("DerivedCoreProperties.txt and Blocks.txt.")
print(f"\nSources: https://www.unicode.org/Public/{UNICODE}/ucd/ and")
print(f"https://www.npmjs.com/package/cldr-misc-full/v/{CLDR}, with cldr-core of the same version.")
print('Data (c) Unicode, Inc., under the Unicode License v3: see LICENSE-UNICODE.\n"""\n')
print("# Used by several alphabets, such as accents that combine with any letter.")


def literal(text):
    return "".join(f'\n    "{line} "' for line in textwrap.wrap(text, 100))


print(f"SHARED = ({literal(ranges(shared))}\n)\n\nLETTERS = {{")
for name in sorted(table):
    print(f'    "{name}": ({literal(ranges(table[name])).replace(chr(10), chr(10) + "    ")}\n    ),')
print("}\n\n# Punctuation, symbols, spaces and joiners that are normal in a language, by Unicode locale code.")
print("PUNCTUATION = {")
for code in sorted(normal):
    print(f'    "{code}": "{ranges(normal[code])}",')
print(f"}}\n\nEMOJI = ({literal(ranges(emoji))}\n)")
print(f"\n# Categories Sm and So.\nSYMBOLS = ({literal(ranges(symbols))}\n)")
print("\n# Spaces, control, format, private-use and unassigned characters, and Default_Ignorable_Code_Point.")
print(f"HIDDEN = ({literal(ranges(hidden))}\n)")
print("\n# Unicode blocks, from Blocks.txt.")
for name, codes in sorted(blocks.items()):
    print(f'{name.upper().replace(" ", "_")} = "{ranges(codes)}"')
print('\n# For everything that is not a letter, mark or digit, and for hidden characters.\nNAMES = """')
for code, name in names.items():
    if name != "<control>" and code > 0x7E and (category[code][0] in "PSZC" or code in hidden):
        print(f"{code:04X} {name}")
print('"""')
