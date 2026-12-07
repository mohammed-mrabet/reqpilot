"""Import / export ReqIF (sous-ensemble), le format d'échange d'IBM DOORS, Polarion ou Jama.

ReqIF (OMG, version 1.2) décrit des objets d'exigence (SPEC-OBJECT) avec des attributs typés et
des relations (SPEC-RELATION). ReqPilot en lit le sous-ensemble utile :
- attributs texte (ATTRIBUTE-VALUE-STRING) et riches (ATTRIBUTE-VALUE-XHTML) ;
- identifiant : attribut « ReqIF.ForeignID » (ou « ID ») ; texte : « ReqIF.Text » (ou « Text ») ;
- niveau, fonction, ASIL : attributs « Level », « Feature », « ASIL » s'ils existent ;
- relations de type « derived from » / « satisfies » : enfant (SOURCE) -> parent (TARGET).

À l'export, chaque exigence reçoit en plus l'attribut « ReqPilot.Findings » : les défauts trouvés
peuvent ainsi être réimportés dans l'outil de gestion des exigences. Un lien vers un parent
inexistant n'est pas exporté (il rendrait le fichier invalide) : il reste signalé par BROKEN_LINK.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from .models import Project, Requirement

NS = "http://www.omg.org/spec/ReqIF/20110401/reqif.xsd"
_N = {"r": NS}
ID_NAMES = ("reqif.foreignid", "id", "identifier", "object identifier")
TEXT_NAMES = ("reqif.text", "text", "description", "object text")


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _xhtml_text(el: ET.Element) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def read_reqif(path: str | Path, name: str | None = None) -> Project:
    root = ET.parse(path).getroot()
    defs = {}  # identifiant de définition -> nom long
    for d in root.iter():
        if _local(d.tag).startswith("ATTRIBUTE-DEFINITION-") and d.get("IDENTIFIER"):
            defs[d.get("IDENTIFIER")] = (d.get("LONG-NAME") or d.get("IDENTIFIER")).strip()
    reqs, obj_to_req = [], {}
    for obj in root.iter(f"{{{NS}}}SPEC-OBJECT"):
        values = {}
        for v in obj.iter():
            tag = _local(v.tag)
            if not tag.startswith("ATTRIBUTE-VALUE-"):
                continue
            ref = next((e.text for e in v.iter() if _local(e.tag).endswith("-REF") and e.text), None)
            long_name = defs.get(ref, ref or "").lower()
            if tag == "ATTRIBUTE-VALUE-XHTML":
                the_value = next((e for e in v.iter() if _local(e.tag) == "THE-VALUE"), None)
                values[long_name] = _xhtml_text(the_value) if the_value is not None else ""
            else:
                values[long_name] = v.get("THE-VALUE", "")
        rid = next((values[k] for k in ID_NAMES if values.get(k)), obj.get("IDENTIFIER"))
        text = next((values[k] for k in TEXT_NAMES if values.get(k)), "")
        if not text:
            continue
        level = values.get("level", "SYS").upper()
        asil = values.get("asil", "QM").upper().replace("ASIL", "").strip() or "QM"
        reqs.append(Requirement(id=rid, text=text, level=level if level in ("SYS", "SW") else "SYS",
                                feature=values.get("feature", ""), asil=asil if asil in ("QM", "A", "B", "C", "D") else "QM"))
        obj_to_req[obj.get("IDENTIFIER")] = len(reqs) - 1
    for rel in root.iter(f"{{{NS}}}SPEC-RELATION"):
        src = rel.find("r:SOURCE/r:SPEC-OBJECT-REF", _N)
        tgt = rel.find("r:TARGET/r:SPEC-OBJECT-REF", _N)
        if src is not None and tgt is not None and src.text in obj_to_req and tgt.text in obj_to_req:
            child, parent = reqs[obj_to_req[src.text]], reqs[obj_to_req[tgt.text]]
            if parent.id not in child.parents:
                child.parents.append(parent.id)
    return Project(name=name or Path(path).stem, requirements=reqs)


def write_reqif(project: Project, path: str | Path, findings: dict[str, list[str]] | None = None) -> Path:
    ET.register_namespace("", NS)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def el(parent, tag, **attrs):
        return ET.SubElement(parent, f"{{{NS}}}{tag}", {k.replace("_", "-"): v for k, v in attrs.items()})

    root = ET.Element(f"{{{NS}}}REQ-IF")
    header = el(el(root, "THE-HEADER"), "REQ-IF-HEADER", IDENTIFIER="reqpilot-header")
    el(header, "CREATION-TIME").text = now
    el(header, "REQ-IF-TOOL-ID").text = "ReqPilot"
    el(header, "REQ-IF-VERSION").text = "1.0"
    el(header, "SOURCE-TOOL-ID").text = "ReqPilot"
    el(header, "TITLE").text = project.name
    content = el(el(root, "CORE-CONTENT"), "REQ-IF-CONTENT")
    el(el(content, "DATATYPES"), "DATATYPE-DEFINITION-STRING", IDENTIFIER="DT-STR", LONG_NAME="String",
       MAX_LENGTH="10000", LAST_CHANGE=now)
    spec_types = el(content, "SPEC-TYPES")
    sot = el(spec_types, "SPEC-OBJECT-TYPE", IDENTIFIER="SOT-REQ", LONG_NAME="Requirement", LAST_CHANGE=now)
    attrs = el(sot, "SPEC-ATTRIBUTES")
    names = ["ReqIF.ForeignID", "ReqIF.Text", "Level", "Feature", "ASIL", "ReqPilot.Findings"]
    for n in names:
        a = el(attrs, "ATTRIBUTE-DEFINITION-STRING", IDENTIFIER=f"AD-{n}", LONG_NAME=n, LAST_CHANGE=now)
        el(el(a, "TYPE"), "DATATYPE-DEFINITION-STRING-REF").text = "DT-STR"
    el(spec_types, "SPEC-RELATION-TYPE", IDENTIFIER="SRT-DERIVED", LONG_NAME="derived from", LAST_CHANGE=now)
    el(spec_types, "SPECIFICATION-TYPE", IDENTIFIER="ST-SPEC", LONG_NAME="Specification", LAST_CHANGE=now)
    objects = el(content, "SPEC-OBJECTS")
    findings = findings or {}
    for r in project.requirements:
        o = el(objects, "SPEC-OBJECT", IDENTIFIER=f"SO-{r.id}", LAST_CHANGE=now)
        el(el(o, "TYPE"), "SPEC-OBJECT-TYPE-REF").text = "SOT-REQ"
        vals = el(o, "VALUES")
        for n, v in zip(names, [r.id, r.text, r.level, r.feature, r.asil, "; ".join(findings.get(r.id, []))], strict=True):
            av = el(vals, "ATTRIBUTE-VALUE-STRING", THE_VALUE=v)
            el(el(av, "DEFINITION"), "ATTRIBUTE-DEFINITION-STRING-REF").text = f"AD-{n}"
    rels = el(content, "SPEC-RELATIONS")
    known = {r.id for r in project.requirements}
    for r in project.requirements:
        for p in r.parents:
            if p not in known:  # un lien vers un objet absent rendrait le fichier ReqIF invalide
                continue
            rel = el(rels, "SPEC-RELATION", IDENTIFIER=f"SR-{r.id}-{p}", LAST_CHANGE=now)
            el(el(rel, "TYPE"), "SPEC-RELATION-TYPE-REF").text = "SRT-DERIVED"
            el(el(rel, "SOURCE"), "SPEC-OBJECT-REF").text = f"SO-{r.id}"
            el(el(rel, "TARGET"), "SPEC-OBJECT-REF").text = f"SO-{p}"
    spec = el(el(content, "SPECIFICATIONS"), "SPECIFICATION", IDENTIFIER="SPEC-1", LONG_NAME=project.name,
              LAST_CHANGE=now)
    el(el(spec, "TYPE"), "SPECIFICATION-TYPE-REF").text = "ST-SPEC"
    children = el(spec, "CHILDREN")
    for r in project.requirements:
        h = el(children, "SPEC-HIERARCHY", IDENTIFIER=f"SH-{r.id}", LAST_CHANGE=now)
        el(el(h, "OBJECT"), "SPEC-OBJECT-REF").text = f"SO-{r.id}"
    path = Path(path)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return path
