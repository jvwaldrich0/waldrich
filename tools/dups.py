import configparser, os, collections
c = configparser.RawConfigParser(delimiters=("=",), strict=False, interpolation=None); c.optionxform = str
c.read(os.path.expanduser("~/.config/kglobalshortcutsrc"))
own = collections.defaultdict(list)
for sec in c.sections():
    for k, v in c.items(sec):
        if k.startswith("_k_"): continue
        cur = v.split(",")[0]
        for key in cur.replace("\\t", "\t").split("\t"):
            if key and key != "none": own[key].append(f"[{sec}] {k}")
for key, who in sorted(own.items()):
    if len(who) > 1: print(key + ":\n    " + "\n    ".join(who))
