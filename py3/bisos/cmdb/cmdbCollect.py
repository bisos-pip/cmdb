# -*- coding: utf-8 -*-

""" #+begin_org
* ~[Summary]~ :: =CS-Lib= The CMDB record: a site's boxes and platforms, joined from the site registrar
  (the authority, by rpyc) and facter (each platform's observed facts, by rpyc).
#+end_org """

""" #+begin_org
* [[elisp:(org-cycle)][| ~Description~ |]] :: bisos-pip/cmdb AI-WorkPlan.org 2.2. The record is NetBox-independent;
cmdbNetbox.py maps it into NetBox (4.2).
** The registrar is read only through its invokers' SAP (svcInvSiteRegContainer.cs/svcSiteRegistrars): box
   numbers and platform rows are the registrar's, never assigned here. Registration itself belongs to a
   platform's Reg-Platform stage (on Generic-Public, siteRegistrars' collective leaf does it).
** Facts come from facter's performer of each platform. Reached today: this platform, through facter's
   invoker SAP "here". Other platforms need their facter reachable on the site's network (AI-WorkPlan.org
   3.1); until then their records carry no facts (factsFrom None).
** Container is now Platform (pltfrm): the registrar's container_* commands, containerNu and containerId
   keep their stored names (AI-WorkPlan.org Stage 5); this module speaks of platforms.
** Must run inside a CS program (cmdbNetbox.cs): cs.ro's SAPs need the framework's parameters.
#+end_org """

####+BEGIN: b:prog:file/proclamations :outLevel 1
""" #+begin_org
* *[[elisp:(org-cycle)][| Proclamations |]]* :: Libre-Halaal Software --- Part Of BISOS ---  Poly-COMEEGA Format.
** This is Libre-Halaal Software. © Neda Communications, Inc. Subject to AGPL.
** It is part of BISOS (ByStar Internet Services OS)
** Best read and edited  with Blee in Poly-COMEEGA (Polymode Colaborative Org-Mode Enhance Emacs Generalized Authorship)
#+end_org """
####+END:

####+BEGIN: b:prog:file/particulars :authors ("./inserts/authors-mb.org")
""" #+begin_org
* *[[elisp:(org-cycle)][| Particulars |]]* :: Authors, version
** This File: /bisos/git/bxRepos/bisos-pip/cmdb/py3/bisos/cmdb/cmdbCollect.py
** Authors: Mohsen BANAN, http://mohsen.banan.1.byname.net/contact
#+end_org """
####+END:

import dataclasses
import os
import pathlib
import typing

from bisos import b
from bisos.b import cs
from bisos.platform import platformBxo
from bisos.facter import facter_csu
from bisos.siteRegistrars import invSiteRegBox, invSiteRegContainer, perfSiteRegBox, perfSiteRegContainer

# The facts a record carries, by facter's names. dmi.* describe the box (the hardware the platform runs on).
FACTS = (
    "networking.hostname",
    "networking.primary",
    "networking.ip",
    "networking.netmask",
    "networking.mac",
    "os.name",
    "os.release.full",
    "virtual",
    "is_virtual",
    "dmi.manufacturer",
    "dmi.product.name",
    "dmi.product.serial_number",
    "dmi.product.uuid",
    "processors.count",
    "memory.system.total",
)

# facter's invoker SAP for this platform (facterInv-assemble.cs -i roInvSapCreate makes it).
FACTER_HERE = ("here", "svcFacter", "facter-roInv.cs")

GENERIC_PUBLIC_SITE = "generic-public"


@dataclasses.dataclass
class BoxRec:
    """A box: hardware, as the registrar numbers it, and facts from a platform running on it."""
    boxNu: str
    boxName: str
    uniqueBoxId: str
    facts: dict = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class PltfrmRec:
    """A platform: a BISOS-loaded OS instance on a box (Pure: the box itself; Virt or a container: a guest)."""
    pltfrmId: str          # the registrar's containerId, e.g. GAG-1001
    pltfrmNu: str          # containerNu
    model: str
    abode: str
    purpose: str           # the registrar's function
    boxNu: str
    factsFrom: str | None = None    # the SAP the facts came from; None: not reachable (yet)
    facts: dict = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class CmdbRecord:
    site: str
    boxes: list
    pltfrms: list

    def asDict(self) -> dict:
        return dataclasses.asdict(self)


def plain(obj: typing.Any) -> typing.Any:
    """A python copy of an rpyc result (netref dicts and lists), for records and JSON."""
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    # rpyc's netref proxies keep the remote type's name (builtins.dict, builtins.list).
    typeName = type(obj).__name__
    if isinstance(obj, dict) or typeName in ("dict", "OrderedDict"):
        return {str(k): plain(obj[k]) for k in obj}   # the performer allows no public attrs: iterate, index
    if isinstance(obj, (list, tuple, set)) or typeName in ("list", "tuple", "set"):
        return [plain(x) for x in obj]
    return str(obj)


def roInvoke(sapPath: typing.Any, cmndClass: typing.Any, **kwArgs: typing.Any) -> typing.Any:
    """A command of a performer, through its SAP. None when it fails."""
    outcome = b.op.Outcome()
    cs.ro.roInvokeCmndAtSap(str(sapPath), cs.RtInvoker.new_py(), outcome, cmndClass, **kwArgs)
    if outcome.isProblematic():
        return None
    return plain(outcome.results)


def siteName() -> str:
    """The site's name: generic-public on Generic-Public (the dummy site), else the site BXO's name."""
    character = platformBxo.character()
    if character and character["kind"] == "Generic-Public":
        return GENERIC_PUBLIC_SITE
    return pathlib.Path(os.path.realpath("/bisos/site")).name


def registrarSapPath() -> str:
    return str(invSiteRegBox.roSiteRegistrarSapPath_obtain())


def registrarBoxes() -> list[BoxRec]:
    """Every box the registrar has: box_unitsList returns each box's record (boxNu, boxId, uniqueBoxId)."""
    return [BoxRec(boxNu=str(u["boxNu"]), boxName=u.get("boxId", f"box{u['boxNu']}"),
                   uniqueBoxId=u.get("uniqueBoxId", ""))
            for u in roInvoke(registrarSapPath(), perfSiteRegBox.box_unitsList) or []]


def registrarPltfrms() -> list[PltfrmRec]:
    """Every platform the registrar has: container_unitsListAll returns each record (containerId, containerNu,
    model, abode, function, boxId --- the box's number)."""
    return [PltfrmRec(pltfrmId=u.get("containerId", ""), pltfrmNu=str(u["containerNu"]), model=u["model"],
                      abode=u["abode"], purpose=u.get("function", ""), boxNu=str(u.get("boxId", "")))
            for u in roInvoke(registrarSapPath(), perfSiteRegContainer.container_unitsListAll) or []]


def thisPltfrmKeys() -> set[tuple]:
    """The registrar's keys (model, abode, purpose, number) of this platform: by this box's uuid, then its platforms."""
    outcome = invSiteRegContainer.thisSys_locateBoxInAll().pyCmnd()
    rows = plain(outcome.results) or []
    return {(r["model"], r["abode"], r["purpose"], str(r["containerNu"])) for r in rows}


def facterFacts(perfName: str, svcName: str, rosmu: str) -> dict | None:
    """FACTS from the facter performer at the SAP (perfName, svcName, rosmu); None when not reachable."""
    sap = cs.ro.SapBase_FPs.perfNameToRoSapPath(perfName, svcName=svcName, rosmu=rosmu)
    if not pathlib.Path(sap).exists():
        return None
    rows = roInvoke(sap, facter_csu.factName, argsList=list(FACTS))
    if rows is None:
        return None
    facts: dict = {}
    for row in rows:
        facts.update(row)
    return facts


def collect() -> CmdbRecord:
    """The record of this site, as far as it is reachable from here."""
    boxes = registrarBoxes()
    pltfrms = registrarPltfrms()
    here = thisPltfrmKeys()
    hereFacts = facterFacts(*FACTER_HERE)
    for p in pltfrms:
        if (p.model, p.abode, p.purpose, p.pltfrmNu) in here and hereFacts is not None:
            p.facts = hereFacts
            p.factsFrom = "/".join(FACTER_HERE)
    # A box's facts are the dmi facts of a platform on it.
    for box in boxes:
        for p in pltfrms:
            if p.boxNu in (box.boxNu, box.boxName) and p.facts:
                box.facts = {k: v for k, v in p.facts.items()
                             if k.startswith("dmi.") or k in ("processors.count", "memory.system.total")}
    return CmdbRecord(site=siteName(), boxes=boxes, pltfrms=pltfrms)


####+BEGIN: b:py3:cs:framework/endOfFile :basedOn "classification"
""" #+begin_org
* [[elisp:(org-cycle)][| *End-Of-Editable-Text* |]] :: emacs and org variables and control parameters
#+end_org """

#+STARTUP: showall

### local variables:
### no-byte-compile: t
### end:
####+END:
