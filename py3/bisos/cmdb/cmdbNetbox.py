# -*- coding: utf-8 -*-

""" #+begin_org
* ~[Summary]~ :: =CS-Lib= The CMDB record into NetBox: one way, idempotent; the same code, dry, is the drift report.
#+end_org """

""" #+begin_org
* [[elisp:(org-cycle)][| ~Description~ |]] :: bisos-pip/cmdb AI-WorkPlan.org 4.2. NetBox is the CMDB's read-only
projection: changes are made in BISOS (the registrar, the platforms), never in NetBox, and nothing is read
back from NetBox as an authority.
** The mapping (a BISOS Platform is not a NetBox "Platform": NetBox's Platform is the OS):
   | BISOS                         | NetBox                                                         |
   |-------------------------------+----------------------------------------------------------------|
   | Site (generic-public here)    | Site                                                           |
   | Box (registrar box)           | Device (Manufacturer, DeviceType from dmi; role BISOS Box)     |
   | Platform, virtual (container, | VirtualMachine in a Cluster (type = facter's virtual) on the   |
   | Virt guest)                   | box's Device; its NetBox platform = the OS                     |
   | Platform, Pure (bare metal)   | the box's Device itself carries it (OS, custom fields)         |
   | its primary interface, IP     | VMInterface (or Interface) and IPAddress, primary_ip4          |
** Every object carries its BISOS identity in custom fields (bisos_*), created here when absent.
** The API token is bisos.netbox's: /etc/netbox/cmdb-api-token (root:netbox 640, read with sudo), for the
   user cmdb; the URL is NetBox's .internal name from bisos.banna (bisos.netbox is not imported).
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
** This File: /bisos/git/bxRepos/bisos-pip/cmdb/py3/bisos/cmdb/cmdbNetbox.py
** Authors: Mohsen BANAN, http://mohsen.banan.1.byname.net/contact
#+end_org """
####+END:

import ipaddress
import pathlib
import re
import typing

import pynetbox

from bisos.banna import tcpPorts as bannaTcpPorts
from bisos.basics import pyRunAs

# bisos.netbox's netboxInfo.cmdbTokenFile (not imported: integrations go through banna and known paths).
TOKEN_FILE = pathlib.Path("/etc/netbox/cmdb-api-token")

BOX_ROLE = ("bisos-box", "BISOS Box", "2196f3")

# (name, label, object types)
CUSTOM_FIELDS = (
    ("bisos_box_nu", "BISOS box number", ["dcim.device"]),
    ("bisos_unique_box_id", "BISOS unique box id", ["dcim.device"]),
    ("bisos_pltfrm_id", "BISOS platform id", ["dcim.device", "virtualization.virtualmachine"]),
    ("bisos_model", "BISOS platform model", ["dcim.device", "virtualization.virtualmachine"]),
    ("bisos_abode", "BISOS platform abode", ["dcim.device", "virtualization.virtualmachine"]),
    ("bisos_purpose", "BISOS platform purpose", ["dcim.device", "virtualization.virtualmachine"]),
)


def netboxUrl() -> str:
    return f"http://{bannaTcpPorts.hereFqdn('netbox')}"


def api() -> typing.Any:
    """pynetbox, as the cmdb user (the token read as root)."""
    token = (pyRunAs.as_root_readFromFile(TOKEN_FILE) or "").strip()
    if not token:
        raise RuntimeError(f"no NetBox token in {TOKEN_FILE} (bisos.netbox's netbox-sbom.pcs makes it)")
    return pynetbox.api(netboxUrl(), token=token)


def slugOf(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-") or "unknown"


class Sync:
    """Ensures objects; dryRun only reports what it would do. actions: (kind, name, created|updated|unchanged)."""

    def __init__(self, nb: typing.Any, dryRun: bool = False):
        self.nb = nb
        self.dryRun = dryRun
        self.actions: list[tuple[str, str, str]] = []

    @staticmethod
    def _differs(obj: typing.Any, values: dict) -> dict:
        """The values that differ from obj's (foreign keys compared by id, custom fields one by one)."""
        changed = {}
        for k, v in values.items():
            cur = getattr(obj, k, None)
            if k == "custom_fields":
                curCf = cur or {}
                if any(str(curCf.get(ck)) != str(cv) for ck, cv in v.items()):
                    changed[k] = v
                continue
            curVal = getattr(cur, "id", cur)
            curVal = getattr(curVal, "value", curVal)      # choice fields: {value, label}
            if isinstance(cur, dict):
                curVal = cur.get("value", cur.get("id", cur))
            if str(curVal) != str(v):
                changed[k] = v
        return changed

    def ensure(self, kind: str, endpoint: typing.Any, lookup: dict, values: dict) -> typing.Any:
        obj = endpoint.get(**lookup)
        name = str(values.get("name") or lookup.get("name") or lookup.get("slug") or lookup.get("address")
                   or getattr(obj, "name", None) or lookup)
        if obj is None:
            self.actions.append((kind, name, "created"))
            if self.dryRun:
                return None
            return endpoint.create({**lookup, **values})
        changed = self._differs(obj, values)
        if changed:
            self.actions.append((kind, name, "updated: " + ", ".join(sorted(changed))))
            if not self.dryRun:
                obj.update(changed)
        else:
            self.actions.append((kind, name, "unchanged"))
        return obj

    def customFields(self) -> None:
        for name, label, types in CUSTOM_FIELDS:
            self.ensure("custom field", self.nb.extras.custom_fields, {"name": name},
                        {"label": label, "type": "text", "object_types": types})

    def record(self, rec: dict) -> None:
        nb = self.nb
        self.customFields()
        site = self.ensure("site", nb.dcim.sites, {"slug": slugOf(rec["site"])},
                           {"name": rec["site"], "status": "active"})
        siteId = getattr(site, "id", None)
        role = self.ensure("device role", nb.dcim.device_roles, {"slug": BOX_ROLE[0]},
                           {"name": BOX_ROLE[1], "color": BOX_ROLE[2]})
        devices = {}
        for box in rec["boxes"]:
            f = box["facts"]
            maker = f.get("dmi.manufacturer") or "Unknown"
            product = f.get("dmi.product.name") or "Unknown"
            manufacturer = self.ensure("manufacturer", nb.dcim.manufacturers, {"slug": slugOf(maker)}, {"name": maker})
            dtype = self.ensure("device type", nb.dcim.device_types, {"slug": slugOf(f"{maker}-{product}")},
                                {"model": product, "manufacturer": getattr(manufacturer, "id", None)})
            values = {
                "site": siteId, "role": getattr(role, "id", None), "device_type": getattr(dtype, "id", None),
                "status": "active",
                "custom_fields": {"bisos_box_nu": box["boxNu"], "bisos_unique_box_id": box["uniqueBoxId"]},
            }
            if f.get("dmi.product.serial_number"):
                values["serial"] = f["dmi.product.serial_number"]
            devices[box["boxNu"]] = devices[box["boxName"]] = self.ensure(
                "device", nb.dcim.devices, {"name": box["boxName"]}, values)
        for p in rec["pltfrms"]:
            self.pltfrm(p, siteId, devices.get(p["boxNu"]))

    def pltfrm(self, p: dict, siteId: typing.Any, device: typing.Any) -> None:
        nb = self.nb
        f = p["facts"]
        cf = {"bisos_pltfrm_id": p["pltfrmId"], "bisos_model": p["model"], "bisos_abode": p["abode"],
              "bisos_purpose": p["purpose"]}
        osId = None
        if f.get("os.name"):
            osName = f"{f['os.name']} {f.get('os.release.full', '')}".strip()
            osObj = self.ensure("platform (OS)", nb.dcim.platforms, {"slug": slugOf(osName)}, {"name": osName})
            osId = getattr(osObj, "id", None)
        if p["model"] == "Pure" or f.get("is_virtual") is False:
            if device is not None:
                values = {"custom_fields": cf}
                if osId:
                    values["platform"] = osId
                self.ensure("device (Pure platform)", nb.dcim.devices, {"id": device.id}, values)
            return
        virt = f.get("virtual") or "unknown"
        ctype = self.ensure("cluster type", nb.virtualization.cluster_types, {"slug": slugOf(virt)}, {"name": virt})
        boxName = getattr(device, "name", None) or f"box{p['boxNu']}"
        cluster = self.ensure("cluster", nb.virtualization.clusters, {"name": f"{boxName}-{virt}"},
                              {"type": getattr(ctype, "id", None), "scope_type": "dcim.site", "scope_id": siteId})
        values = {"cluster": getattr(cluster, "id", None), "site": siteId, "status": "active", "custom_fields": cf}
        if device is not None and cluster is not None:
            # NetBox: a VM's device must be a member of the VM's cluster.
            self.ensure("device (cluster member)", nb.dcim.devices, {"id": device.id}, {"cluster": cluster.id})
            values["device"] = device.id
        if osId:
            values["platform"] = osId
        vm = self.ensure("virtual machine", nb.virtualization.virtual_machines, {"name": p["pltfrmId"]}, values)
        ip, mask = f.get("networking.ip"), f.get("networking.netmask")
        if vm is None or not ip:
            return
        ifName = f.get("networking.primary") or "eth0"
        ifValues = {"virtual_machine": vm.id, "name": ifName}
        if f.get("networking.mac"):
            ifValues["mac_address"] = f["networking.mac"]
        iface = nb.virtualization.interfaces.get(virtual_machine_id=vm.id, name=ifName)
        if iface is None:
            self.actions.append(("vm interface", ifName, "created"))
            if self.dryRun:
                return
            iface = nb.virtualization.interfaces.create(ifValues)
        else:
            self.actions.append(("vm interface", ifName, "unchanged"))
        prefixLen = ipaddress.IPv4Network(f"0.0.0.0/{mask}").prefixlen if mask else 32
        address = f"{ip}/{prefixLen}"
        ipObj = self.ensure("ip address", nb.ipam.ip_addresses, {"address": address},
                            {"assigned_object_type": "virtualization.vminterface", "assigned_object_id": iface.id,
                             "status": "active"})
        if ipObj is not None:
            self.ensure("virtual machine (primary ip)", nb.virtualization.virtual_machines, {"id": vm.id},
                        {"primary_ip4": ipObj.id})


def sync(rec: dict, dryRun: bool = False) -> list[tuple[str, str, str]]:
    s = Sync(api(), dryRun=dryRun)
    s.record(rec)
    return s.actions


####+BEGIN: b:py3:cs:framework/endOfFile :basedOn "classification"
""" #+begin_org
* [[elisp:(org-cycle)][| *End-Of-Editable-Text* |]] :: emacs and org variables and control parameters
#+end_org """

#+STARTUP: showall

### local variables:
### no-byte-compile: t
### end:
####+END:
