"""
CCNA labs: what StudyMate adds for Cisco networking PDFs (pages mode).

    Cisco CLI      a command listing (R1(config)# interface g0/0 ...) becomes a typed walkthrough: one
                   command at a time, the prompt changing with the mode, and what each command does
    show output    "show ip route", "show ip interface brief", "show vlan brief" ... explained line by line
    subnetting     192.168.10.77/26 worked out with plain numbers (block size, network, broadcast, hosts),
                   "N subnets" and "N hosts" questions too; Python's ipaddress checks every answer
    topology       a lab's Addressing Table (Device | Interface | IP | Mask | Gateway) drawn as a network
                   with Cisco-style icons, links worked out from shared subnets
    lab check      check_config(lab text, running-config) -> a checklist (see ccna_check.py)

Everything here is plain rules: no AI needed. pagetutor.py calls it; the drawings register as
"ios_cli", "show_explain", "subnet_steps" and "checklist".
"""
import ipaddress
import re

# ====================================================================== the Cisco CLI

PROMPT = re.compile(r"^\s*([A-Za-z][\w.-]{0,30})(\((config[\w-]*)\))?([#>])\s?(.*)$")

# (pattern, what it does in plain words, the mode it leads to or None)
COMMANDS = [
    (r"en(able)?$", "enable: go from user mode to privileged mode (the # prompt)", "priv"),
    (r"disable$", "disable: back to user mode", "user"),
    (r"conf(igure)?\s+t(erminal)?$", "configure terminal: start changing the configuration", "global"),
    (r"end$", "end: leave configuration, back to the # prompt", "priv"),
    (r"exit$", "exit: go up one level", "up"),
    (r"hostname\s+(\S+)", "hostname {1}: name this device {1} (the prompt changes too)", None),
    (r"no\s+ip\s+domain[- ]lookup", "no ip domain-lookup: stop the device trying to look up mistyped "
                                    "commands as web names (no more long waits)", None),
    (r"ip\s+domain[- ]name\s+(\S+)", "ip domain-name {1}: the domain name, needed to make SSH keys", None),
    (r"enable\s+secret\s+(\S+)", "enable secret: the password for privileged mode, stored scrambled", None),
    (r"enable\s+password\s+(\S+)", "enable password: a privileged-mode password stored in plain text "
                                   "(use enable secret instead)", None),
    (r"service\s+password-encryption", "service password-encryption: scramble the plain-text passwords "
                                       "in the config", None),
    (r"banner\s+motd", "banner motd: the warning message people see when they connect", None),
    (r"line\s+con(sole)?\s+0", "line console 0: settings for the console cable port", "sub"),
    (r"line\s+vty\s+(\d+)\s+(\d+)", "line vty {1} {2}: settings for remote logins (Telnet/SSH), "
                                    "sessions {1} to {2}", "sub"),
    (r"password\s+(\S+)", "password {1}: the password for this line", None),
    (r"login\s+local$", "login local: ask for a username and password from this device's user list", None),
    (r"login$", "login: ask for the line password when someone connects", None),
    (r"transport\s+input\s+ssh", "transport input ssh: only allow SSH (encrypted), not Telnet", None),
    (r"transport\s+input\s+(\S+)", "transport input {1}: which remote-login methods are allowed", None),
    (r"exec-timeout\s+(\d+)", "exec-timeout {1}: log out idle sessions after {1} minutes", None),
    (r"logging\s+synchronous", "logging synchronous: stop log messages from interrupting what you type", None),
    (r"username\s+(\S+)\s+(privilege\s+\d+\s+)?secret", "username {1} secret: create a local user {1} with a "
                                                         "scrambled password", None),
    (r"crypto\s+key\s+generate\s+rsa", "crypto key generate rsa: make the keys SSH needs to encrypt", None),
    (r"ip\s+ssh\s+version\s+2", "ip ssh version 2: use the newer, safer SSH version", None),
    (r"int(erface)?\s+range\s+(.+)", "interface range {2}: configure several ports at once", "sub"),
    (r"int(erface)?\s+vlan\s*(\d+)", "interface vlan {2}: the switch's own virtual port in VLAN {2} "
                                     "(gives the switch an IP)", "sub"),
    (r"int(erface)?\s+(\S+\.\d+)$", "interface {2}: a sub-interface: one physical port split for one VLAN "
                                    "(router on a stick)", "sub"),
    (r"int(erface)?\s+(\S+)", "interface {2}: choose port {2} to configure", "sub"),
    (r"desc(ription)?\s+(.+)", "description: a note on this port so people know what it connects to", None),
    (r"ip\s+add(ress)?\s+dhcp", "ip address dhcp: get this port's IP address from a DHCP server", None),
    (r"ip\s+add(ress)?\s+(\S+)\s+(\S+)", "ip address {2} {3}: give this port the address {2} with mask {3}", None),
    (r"ipv6\s+add(ress)?\s+(\S+)", "ipv6 address {2}: give this port the IPv6 address {2}", None),
    (r"ipv6\s+unicast-routing", "ipv6 unicast-routing: let the router forward IPv6 packets", None),
    (r"no\s+sh(ut(down)?)?$", "no shutdown: switch the port on (ports on a router start switched off)", None),
    (r"sh(ut(down)?)?$", "shutdown: switch the port off", None),
    (r"duplex\s+(\S+)", "duplex {1}: whether the port talks both ways at once", None),
    (r"speed\s+(\S+)", "speed {1}: the port speed", None),
    (r"ip\s+default-gateway\s+(\S+)", "ip default-gateway {1}: where the switch sends traffic for other "
                                      "networks", None),
    (r"vlan\s+(\d+)$", "vlan {1}: create VLAN {1}", "sub"),
    (r"name\s+(\S+)", "name {1}: give the VLAN a name", None),
    (r"switchport\s+mode\s+access", "switchport mode access: this port carries one VLAN (for a PC)", None),
    (r"switchport\s+access\s+vlan\s+(\d+)", "switchport access vlan {1}: put this port in VLAN {1}", None),
    (r"switchport\s+mode\s+trunk", "switchport mode trunk: this port carries many VLANs (to another switch "
                                   "or router), each frame tagged with its VLAN number", None),
    (r"switchport\s+trunk\s+native\s+vlan\s+(\d+)", "switchport trunk native vlan {1}: frames in VLAN {1} "
                                                    "cross the trunk without a tag", None),
    (r"switchport\s+trunk\s+allowed\s+vlan\s+(.+)", "switchport trunk allowed vlan {1}: only these VLANs may "
                                                    "use the trunk", None),
    (r"switchport\s+port-security\s+maximum\s+(\d+)", "port-security maximum {1}: at most {1} devices on "
                                                      "this port", None),
    (r"switchport\s+port-security\s+violation\s+(\S+)", "port-security violation {1}: what happens when an "
                                                        "unknown device connects", None),
    (r"switchport\s+port-security\s+mac-address\s+sticky", "mac-address sticky: remember the devices "
                                                           "that connect and save them", None),
    (r"switchport\s+port-security", "switchport port-security: only allowed devices may use this port", None),
    (r"switchport\s+nonegotiate", "switchport nonegotiate: don't negotiate trunking (DTP) on this port", None),
    (r"spanning-tree\s+portfast", "spanning-tree portfast: a PC port starts forwarding at once "
                                  "(skips the 30-second wait)", None),
    (r"spanning-tree\s+bpduguard\s+enable", "bpduguard: shut the port if a switch is plugged into it", None),
    (r"spanning-tree\s+vlan\s+(\S+)\s+root\s+primary", "make this switch the root bridge for VLAN {1}", None),
    (r"spanning-tree\s+vlan\s+(\S+)\s+priority\s+(\d+)", "bridge priority {2} for VLAN {1}: lower wins the "
                                                         "root election", None),
    (r"spanning-tree\s+mode\s+(\S+)", "spanning-tree mode {1}: which version of STP to run", None),
    (r"encapsulation\s+dot1q\s+(\d+)(\s+native)?", "encapsulation dot1q {1}: this sub-interface handles "
                                                    "frames tagged VLAN {1}", None),
    (r"ip\s+route\s+0\.0\.0\.0\s+0\.0\.0\.0\s+(\S+)", "default route: send traffic for any unknown network "
                                                      "to {1}", None),
    (r"ip\s+route\s+(\S+)\s+(\S+)\s+(\S+)", "static route: to reach network {1} (mask {2}), go via {3}", None),
    (r"ipv6\s+route\s+(\S+)\s+(\S+)", "IPv6 static route: to reach {1}, go via {2}", None),
    (r"router\s+ospf\s+(\d+)", "router ospf {1}: start OSPF (process {1}, only matters on this router)", "sub"),
    (r"router-id\s+(\S+)", "router-id {1}: this router's name in OSPF", None),
    (r"network\s+(\S+)\s+(\S+)\s+area\s+(\d+)", "network {1} {2} area {3}: run OSPF on ports in {1} "
                                                "(wildcard {2}), in area {3}", None),
    (r"ip\s+ospf\s+(\d+)\s+area\s+(\d+)", "ip ospf {1} area {2}: run OSPF on this port, area {2}", None),
    (r"passive-interface\s+(\S+)", "passive-interface {1}: don't send OSPF hellos out {1} (no routers there)",
     None),
    (r"default-information\s+originate", "default-information originate: share this router's default route "
                                         "with the other OSPF routers", None),
    (r"ip\s+ospf\s+priority\s+(\d+)", "ip ospf priority {1}: higher wins the DR election (0 = never DR)", None),
    (r"auto-cost\s+reference-bandwidth\s+(\d+)", "reference bandwidth {1}: makes fast links get a lower "
                                                 "OSPF cost", None),
    (r"ip\s+dhcp\s+excluded-address\s+(\S+)(\s+(\S+))?", "excluded-address: never hand out these addresses "
                                                         "(kept for routers and servers)", None),
    (r"ip\s+dhcp\s+pool\s+(\S+)", "ip dhcp pool {1}: start a DHCP address pool called {1}", "sub"),
    (r"default-router\s+(\S+)", "default-router {1}: the gateway DHCP tells PCs to use", None),
    (r"dns-server\s+(\S+)", "dns-server {1}: the DNS server DHCP tells PCs to use", None),
    (r"ip\s+helper-address\s+(\S+)", "ip helper-address {1}: forward DHCP requests from this network to the "
                                     "server at {1}", None),
    (r"access-list\s+(\d+)\s+(permit|deny)\s+(.+)", "access-list {1} {2} {3}: a rule in list {1}; rules are "
                                                     "checked top to bottom, first match wins", None),
    (r"ip\s+access-list\s+(standard|extended)\s+(\S+)", "named {1} ACL {2}: start a list of permit/deny rules",
     "sub"),
    (r"(\d+\s+)?(permit|deny)\s+(.+)", "{2} {3}: a rule in this ACL (checked top to bottom; anything not "
                                       "permitted is denied at the end)", None),
    (r"ip\s+access-group\s+(\S+)\s+(in|out)", "ip access-group {1} {2}: apply ACL {1} to traffic going "
                                              "{2} on this port", None),
    (r"access-class\s+(\S+)\s+in", "access-class {1} in: only addresses ACL {1} permits may log in remotely",
     None),
    (r"ip\s+nat\s+inside$", "ip nat inside: this port faces the private network", None),
    (r"ip\s+nat\s+outside$", "ip nat outside: this port faces the internet", None),
    (r"ip\s+nat\s+inside\s+source\s+list\s+(\S+)\s+interface\s+(\S+)\s+overload",
     "PAT: addresses in list {1} share {2}'s one public address (port numbers keep them apart)", None),
    (r"ip\s+nat\s+inside\s+source\s+static\s+(\S+)\s+(\S+)", "static NAT: inside {1} always appears as {2}", None),
    (r"ip\s+nat\s+pool\s+(\S+)", "ip nat pool {1}: a range of public addresses to translate to", None),
    (r"cdp\s+run|lldp\s+run", "turn on neighbour discovery (see which devices are connected)", None),
    (r"ntp\s+server\s+(\S+)", "ntp server {1}: set the clock from {1}", None),
    (r"clock\s+set", "clock set: set the device clock by hand", None),
    (r"copy\s+run(ning-config)?\s+start(up-config)?", "copy running-config startup-config: save the changes "
                                                       "so they survive a restart", None),
    (r"wr(ite)?(\s+mem(ory)?)?$", "write memory: save the configuration", None),
    (r"reload$", "reload: restart the device", None),
    (r"erase\s+startup-config", "erase startup-config: delete the saved configuration", None),
    (r"ping\s+(\S+)", "ping {1}: test if {1} answers", None),
    (r"traceroute\s+(\S+)|tracert\s+(\S+)", "traceroute: list every router on the way to the address", None),
    (r"show\s+run(ning-config)?", "show running-config: the configuration as it is right now", None),
    (r"show\s+ip\s+int(erface)?\s+br(ief)?", "show ip interface brief: every port, its IP, and if it is up",
     None),
    (r"show\s+ip\s+route", "show ip route: the routing table, where the router sends each network", None),
    (r"show\s+vlan(\s+br(ief)?)?", "show vlan brief: the VLANs and which ports are in each", None),
    (r"show\s+int(erfaces)?\s+trunk", "show interfaces trunk: which ports are trunks and their VLANs", None),
    (r"show\s+ip\s+ospf\s+nei(ghbor)?", "show ip ospf neighbor: the OSPF routers this one talks to", None),
    (r"show\s+mac\s+address-table", "show mac address-table: which MAC address is on which port", None),
    (r"show\s+(.+)", "show {1}: display information (changes nothing)", None),
    (r"do\s+(.+)", "do: run a # command from inside configuration mode", None),
    (r"no\s+(.+)", "no {1}: undo the setting '{1}'", None),
]
COMMANDS = [(re.compile(rx, re.I), say, mode) for rx, say, mode in COMMANDS]
LOOKS_IOS = re.compile(r"^\s*(?:[A-Za-z][\w.-]{0,30}(?:\(config[\w-]*\))?[#>]\s*\S|"
                       r"(?:interface|hostname|ip address|switchport|router ospf|vlan \d|line (?:con|vty)|"
                       r"enable secret|no shutdown|ip route|access-list|encapsulation dot1q|network \S+ \S+ area)\b)",
                       re.I | re.M)
SHOW_OUTPUT = re.compile(r"Interface\s+IP-Address\s+OK\?|Codes:\s*L - local|Gateway of last resort|"
                         r"VLAN\s+Name\s+Status\s+Ports|Port\s+Mode\s+Encapsulation\s+Status|"
                         r"Neighbor ID\s+Pri\s+State|Mac Address Table|Vlan\s+Mac Address\s+Type", re.I)


def explain(cmd):
    """(plain-words meaning, the mode the command leads to) for one IOS command."""
    c = re.sub(r"\s+", " ", cmd.strip())
    for rx, say, mode in COMMANDS:
        m = rx.match(c)
        if m:
            groups = [c] + [g.strip() if g else "" for g in m.groups()]
            out = say
            for i, g in enumerate(groups):
                out = out.replace("{%d}" % i, g)
            return out, mode
    return f"{c}: a configuration command", None


def is_ios(code):
    """True for a Cisco CLI listing (prompts like R1(config)# or several IOS commands)."""
    lines = [l for l in code.split("\n") if l.strip()]
    if not lines:
        return False
    hits = sum(1 for l in lines if LOOKS_IOS.match(l))
    return hits >= max(2, len(lines) * 0.4)


def is_show_output(code):
    return bool(SHOW_OUTPUT.search(code))


def code_kind(code):
    """'ios_show' for show-command output, 'ios' for a CLI listing, else None (find_code calls this)."""
    if is_show_output(code):
        return "ios_show"
    if is_ios(code):
        return "ios"
    return None


def _up(mode):
    return {"sub": "global", "global": "priv", "priv": "user", "user": "user"}[mode]


def cli_steps(code):
    """The listing as [{"prompt", "cmd", "note", "mode"}], following the mode as commands change it."""
    mode, host, sub_name = "user", "Router", "config-if"
    out = []
    for raw in code.split("\n"):
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("!"):
            continue
        m = PROMPT.match(line)
        if m and (m.group(4) in "#>"):
            host = m.group(1)
            sub = m.group(3)
            mode = ("sub" if sub and sub != "config" else "global" if sub else
                    "priv" if m.group(4) == "#" else "user")
            cmd = m.group(5).strip()
            prompt = line[:len(line) - len(m.group(5))].strip() if m.group(5) else line.strip()
        else:
            cmd = line.strip()
            prompt = _prompt(host, mode, sub_name)
        if not cmd:
            continue
        note, to = explain(cmd)
        if to == "up":
            to = _up(mode)
        out.append({"prompt": prompt, "cmd": cmd, "note": note, "mode": mode})
        if to:
            mode = to
            if to == "sub":
                sub_name = _sub_name(cmd)
        hm = re.match(r"hostname\s+(\S+)", cmd, re.I)
        if hm:
            host = hm.group(1)
    return out


SUB_PROMPT = [(r"int(erface)?\s+range", "config-if-range"), (r"int(erface)?\s", "config-if"),
              (r"vlan\s+\d", "config-vlan"), (r"line\s", "config-line"), (r"router\s", "config-router"),
              (r"ip\s+dhcp\s+pool", "dhcp-config"), (r"ip\s+access-list\s+standard", "config-std-nacl"),
              (r"ip\s+access-list\s+extended", "config-ext-nacl")]


def _sub_name(cmd):
    return next((name for rx, name in SUB_PROMPT if re.match(rx, cmd, re.I)), "config-if")


def _prompt(host, mode, sub="config-if"):
    return {"user": f"{host}>", "priv": f"{host}#", "global": f"{host}(config)#",
            "sub": f"{host}({sub})#"}[mode]


def cli_scenes(code, title, sid, page, per=10):
    """A CLI listing -> walkthrough scenes, `per` commands each."""
    steps = cli_steps(code)
    if not steps:
        return []
    scenes = []
    parts = (len(steps) + per - 1) // per
    per = (len(steps) + parts - 1) // parts                 # 13 commands -> 7 + 6, not 10 + 3
    for k in range(parts):
        chunk = steps[k * per:(k + 1) * per]
        tag = f" ({k + 1}/{parts})" if parts > 1 else ""
        said = " ".join(_cap(s["note"].split(": ", 1)[-1].rstrip(".")) + "." for s in chunk)
        first = "Let's type these commands one at a time and see what each one does. " if k == 0 else ""
        scenes.append({"id": f"{sid}-CLI{k + 1}", "title": _short(f"{title}: Cisco commands{tag}", 70),
                       "idea_kind": "code", "visual_type": "ios_cli",
                       "visuals": [{"type": "ios_cli", "steps": chunk}],
                       "narration": (first + said).strip(),
                       "note": "Save your work: copy running-config startup-config" if k == parts - 1 and
                       not any("copy" in s["cmd"] or s["cmd"].startswith("wr") for s in steps) else "",
                       "source": {"pages": [page]}})
    return scenes


# ====================================================================== show-command output

def _explain_show(lines):
    """[(line index, note)] for the lines worth explaining."""
    text = "\n".join(lines)
    notes = []
    if re.search(r"Interface\s+IP-Address", text):
        for i, l in enumerate(lines):
            if re.match(r"\s*Interface\s+IP-Address", l):
                notes.append((i, "Each row is one port: its IP, and two checks. Status = is the cable connected; "
                                 "Protocol = is it really working."))
                continue
            p = l.split()
            if len(p) >= 6 and re.match(r"[A-Za-z]", p[0]):
                name, ip = p[0], p[1]
                st = " ".join(p[4:-1]).lower()
                proto = p[-1].lower()
                if "administratively" in st:
                    say = f"{name} is switched off (someone typed shutdown). Fix: no shutdown."
                elif st == "up" and proto == "up":
                    say = f"{name} is up/up: connected and working" + (f", address {ip}." if ip != "unassigned"
                                                                        else ", but it has no IP address.")
                elif st == "up":
                    say = f"{name}: cable connected but the protocol is down (check encapsulation, clock rate or " \
                          f"the other end)."
                else:
                    say = f"{name} is down: nothing connected, or the other end is off."
                notes.append((i, say))
    elif re.search(r"Gateway of last resort|Codes:", text):
        AD = {"C": ("connected", 0), "L": ("local (this router's own address)", 0), "S": ("static", 1),
              "O": ("OSPF", 110), "D": ("EIGRP", 90), "R": ("RIP", 120), "B": ("BGP", 20), "S*": ("a static default route", 1)}
        for i, l in enumerate(lines):
            if re.match(r"\s*Gateway of last resort is not set", l):
                notes.append((i, "No default route: packets for networks not in this table are dropped."))
            elif re.match(r"\s*Gateway of last resort is (\S+)", l):
                gw = re.match(r"\s*Gateway of last resort is (\S+)", l).group(1)
                notes.append((i, f"Default route: anything not in the table goes to {gw}."))
            m = re.match(r"\s*([A-Z]\*?)(\s+[A-Z0-9]+)?\s+(\d+\.\d+\.\d+\.\d+(/\d+)?)\s*(\[(\d+)/(\d+)\])?"
                         r"(\s+via\s+(\d+\.\d+\.\d+\.\d+))?.*?(,\s*([A-Za-z][\w/.]*))?\s*$", l)
            if m and m.group(1) in AD or (m and m.group(1)[:1] in AD):
                code = m.group(1) if m.group(1) in AD else m.group(1)[:1]
                how, ad = AD[code]
                net = m.group(3)
                port = m.group(11) or ""
                if code in ("C", "L"):
                    say = (f"{net}: {how}, the router is plugged straight into it" + (f" on {port}" if port else "")
                           if code == "C" else f"{net}: {how}, a /32 for the port's own IP")
                else:
                    trust = f" [{m.group(6)}/{m.group(7)}]: {m.group(6)} is how much the router trusts {how} " \
                            f"(lower = more trusted), {m.group(7)} is the cost" if m.group(6) else ""
                    via = f", next hop {m.group(9)}" if m.group(9) else ""
                    say = f"{net}: learned by {how}{via}.{trust}".rstrip(".") + "."
                notes.append((i, say))
    elif re.search(r"VLAN\s+Name\s+Status\s+Ports", text):
        for i, l in enumerate(lines):
            m = re.match(r"\s*(\d+)\s+(\S+)\s+(\S+)\s*(.*)$", l)
            if m and int(m.group(1)) < 1002:
                ports = m.group(4).strip()
                notes.append((i, f"VLAN {m.group(1)} ({m.group(2)}): " +
                              (f"ports {ports}" if ports else "no access ports yet") +
                              ("; VLAN 1 is the default, every port starts here" if m.group(1) == "1" else "")))
            elif m:
                notes.append((i, "VLANs 1002-1005 are old built-in ones (FDDI, Token Ring); ignore them."))
                break
    elif re.search(r"Port\s+Mode\s+Encapsulation", text):
        for i, l in enumerate(lines):
            if re.match(r"\s*Port\s+Mode\s+Encapsulation", l):
                notes.append((i, "Trunk ports: Mode on = forced trunk, Encapsulation 802.1q = frames are tagged "
                                 "with their VLAN, Native vlan = the one VLAN sent without a tag."))
            elif re.match(r"\s*Port\s+Vlans allowed on trunk", l):
                notes.append((i, "Which VLANs may cross each trunk."))
            elif re.match(r"\s*Port\s+Vlans allowed and active", l):
                notes.append((i, "Allowed VLANs that also exist on this switch."))
            elif re.match(r"\s*Port\s+Vlans in spanning tree forwarding", l):
                notes.append((i, "VLANs actually forwarding (not blocked by spanning tree)."))
    elif re.search(r"Neighbor ID\s+Pri\s+State", text):
        for i, l in enumerate(lines):
            m = re.match(r"\s*(\d+\.\d+\.\d+\.\d+)\s+(\d+)\s+(\S+)\s+\S+\s+(\S+)\s+(\S+)", l)
            if m:
                state = m.group(3).split("/")[0].upper()
                role = m.group(3).split("/")[1] if "/" in m.group(3) else ""
                say = {"FULL": "FULL: they have swapped their whole maps (working)",
                       "2WAY": "2WAY: they see each other but don't swap maps (normal between two non-DR routers)",
                       "INIT": "INIT: hellos arrive one way only (check timers, area, mask, authentication)",
                       "EXSTART": "EXSTART: stuck starting the exchange (often an MTU mismatch)"}.get(
                    state, state)
                who = {"DR": "it is the DR (designated router)", "BDR": "it is the BDR (backup DR)",
                       "DROTHER": "it is neither DR nor BDR", "-": "a point-to-point link, no DR"}.get(role.upper(), "")
                notes.append((i, f"Neighbour {m.group(1)} on {m.group(5)}: {say}" + (f"; {who}" if who else "") + "."))
    elif re.search(r"Mac Address|Vlan\s+Mac", text):
        for i, l in enumerate(lines):
            m = re.match(r"\s*(\d+)\s+([0-9a-f.]{14})\s+(\S+)\s+(\S+)", l, re.I)
            if m:
                notes.append((i, f"Device {m.group(2)} is on port {m.group(4)} in VLAN {m.group(1)} "
                                 f"({m.group(3).lower()}: {'learned from traffic' if m.group(3).upper() == 'DYNAMIC' else 'set by hand'})."))
    return notes[:12]


def show_scenes(code, title, sid, page):
    lines = [l.rstrip() for l in code.rstrip("\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    notes = _explain_show(lines)
    if not notes:
        return []
    cmd = next((re.sub(r"^.*?[#>]\s*", "", l).strip() for l in lines if re.search(r"[#>]\s*show\b", l, re.I)), "")
    text = "\n".join(lines)
    cmd = cmd or next((c for rx, c in ((r"Interface\s+IP-Address", "show ip interface brief"),
                                       (r"Gateway of last resort|Codes:", "show ip route"),
                                       (r"VLAN\s+Name\s+Status", "show vlan brief"),
                                       (r"Port\s+Mode\s+Encapsulation", "show interfaces trunk"),
                                       (r"Neighbor ID\s+Pri", "show ip ospf neighbor"),
                                       (r"Mac Address", "show mac address-table")) if re.search(rx, text, re.I)), "")
    if cmd == "show ip interface brief":                  # PDFs lose the spacing: put the columns back
        def row(l):
            p = l.split()
            if len(p) >= 6 and p[0] != "Interface":
                st = " ".join(p[4:-1])
                return f"{p[0]:<22} {p[1]:<15} {p[2]:<3} {p[3]:<6} {st:<21} {p[-1]}"
            if p[:2] == ["Interface", "IP-Address"]:
                return f"{'Interface':<22} {'IP-Address':<15} {'OK?':<3} {'Method':<6} {'Status':<21} Protocol"
            return l
        lines = [row(l) for l in lines]
    scenes = []
    for k in range(0, len(notes), 6):
        chunk = notes[k:k + 6]
        lo = max(0, chunk[0][0] - 3)
        hi = min(len(lines), max(chunk[-1][0] + 4, lo + 8))
        hi = min(hi, lo + 18)
        part = [(i - lo, n) for i, n in chunk if lo <= i < hi]
        scenes.append({"id": f"{sid}-SH{k // 6 + 1}", "title": _short(f"{title}: reading {cmd or 'the output'}", 70),
                       "idea_kind": "code", "visual_type": "show_explain",
                       "visuals": [{"type": "show_explain", "command": cmd, "lines": lines[lo:hi],
                                    "steps": [{"line": i, "note": n} for i, n in part]}],
                       "narration": ("Let's read this output line by line. " if k == 0 else "") +
                       " ".join(_cap(n) for _, n in part),
                       "source": {"pages": [page]}})
    return scenes


# ====================================================================== subnetting with plain numbers

IP = r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}"
QUESTION = re.compile(r"\?|\b(find|what|which|how many|calculate|determine|divide|split|identify|list|work out|"
                      r"subnet (the|this)|create \d+)\b", re.I)
SUBNET_WORDS = re.compile(r"subnet|network address|broadcast|usable|host address|how many hosts|vlsm|"
                          r"borrow|block size|mask|cidr|prefix", re.I)


def _octet_of(prefix):
    """Which octet the mask 'cuts' (0-3) for a prefix."""
    return min(3, prefix // 8) if prefix % 8 else max(0, prefix // 8 - 1)


def subnet_lines(ip, prefix):
    """Plain-number working for ip/prefix -> (lines, facts). Checked with Python's ipaddress."""
    net = ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
    mask = str(net.netmask)
    if prefix % 8 == 0 and prefix < 32:                     # /8, /16, /24: whole numbers, no blocks to find
        keep = prefix // 8
        ip_parts = ip.split(".")
        hosts = net.num_addresses - 2
        lines = [f"/{prefix} means the mask is {mask}",
                 f"255 = keep that number, 0 = free for hosts: the first {keep} number(s) are the network",
                 f"Network = {'.'.join(ip_parts[:keep] + ['0'] * (4 - keep))}    "
                 f"Broadcast = {'.'.join(ip_parts[:keep] + ['255'] * (4 - keep))}",
                 f"Usable hosts = {net.network_address + 1} to {net.broadcast_address - 1}",
                 f"How many hosts: {net.num_addresses} addresses − 2 = {hosts}"]
        return lines, {"ip": ip, "prefix": prefix, "mask": mask, "network": str(net.network_address),
                       "broadcast": str(net.broadcast_address), "hosts": hosts}
    o = _octet_of(prefix)
    mask_oct = int(mask.split(".")[o])
    block = 256 - mask_oct
    val = int(ip.split(".")[o])
    start = val // block * block
    hosts = max(0, net.num_addresses - 2) if prefix <= 30 else net.num_addresses
    first = net.network_address + (1 if prefix <= 30 else 0)
    last = net.broadcast_address - (1 if prefix <= 30 else 0)
    octn = ["1st", "2nd", "3rd", "4th"][o]
    lines = [f"/{prefix} means the mask is {mask}",
             f"The {octn} number of the mask is {mask_oct}, so block size = 256 − {mask_oct} = {block}"]
    starts = list(range(0, 256, block))
    shown = ", ".join(str(s) for s in starts[:6]) + (", …" if len(starts) > 6 else "")
    lines.append(f"Networks start every {block}: {shown}")
    lines.append(f"{val} falls in the block starting at {start} (it ends at {start + block - 1})")
    lines.append(f"Network = {net.network_address}    Broadcast = {net.broadcast_address}")
    lines.append(f"Usable hosts = {first} to {last}")
    lines.append(f"How many hosts: {net.num_addresses} addresses − 2 = {hosts}" if prefix <= 30 else
                 f"/{prefix}: {net.num_addresses} address(es), used for point-to-point links")
    facts = {"ip": ip, "prefix": prefix, "mask": mask, "octet": o, "block": block, "start": start, "value": val,
             "network": str(net.network_address), "broadcast": str(net.broadcast_address),
             "first": str(first), "last": str(last), "hosts": hosts}
    return lines, facts


def hosts_lines(base, prefix, need):
    """'need N hosts' -> the smallest block that fits, in numbers."""
    size = 4
    while size - 2 < need:
        size *= 2
    new = 32 - (size.bit_length() - 1)
    if new < prefix:
        return None
    lines = [f"Need {need} hosts. Each block loses 2 addresses (network + broadcast)",
             "Try block sizes: " + ", ".join(f"{s} gives {s - 2}" for s in (4, 8, 16, 32, 64, 128, 256)
                                             if s <= max(size, 8))[:120],
             f"The smallest that fits: {size} addresses ({size - 2} hosts ≥ {need})",
             f"{size} addresses = /{new}  (32 − {size.bit_length() - 1} = {new})"]
    net = ipaddress.ip_network(f"{base}/{new}", strict=False)
    lines.append(f"First subnet: {net.network_address}/{new}, hosts {net.network_address + 1} to "
                 f"{net.broadcast_address - 1}")
    return lines, {"block": size, "prefix": new}


def nets_lines(base, prefix, count):
    """'divide into N subnets' -> borrowed bits and the subnets, in numbers."""
    bits, got = 0, 1
    while got < count:
        bits += 1
        got *= 2
    new = prefix + bits
    if new > 30:
        return None
    parent = ipaddress.ip_network(f"{base}/{prefix}", strict=False)
    subs = list(parent.subnets(new_prefix=new))
    lines = [f"Need {count} subnets. Borrow host bits: 1 bit gives 2, 2 give 4, 3 give 8 …",
             f"{bits} bit(s) give {got} subnets ≥ {count}",
             f"New prefix = /{prefix} + {bits} = /{new}  (mask {subs[0].netmask})",
             f"Each subnet has {subs[0].num_addresses} addresses, {subs[0].num_addresses - 2} usable hosts"]
    for s in subs[:4]:
        lines.append(f"{s.network_address}/{new}: hosts {s.network_address + 1} – {s.broadcast_address - 1}, "
                     f"broadcast {s.broadcast_address}")
    if len(subs) > 4:
        lines.append(f"… {len(subs)} subnets in all")
    return lines, {"prefix": new, "count": len(subs)}


def subnet_scenes(text, title, sid, page, seen):
    """Subnetting questions in a block's text -> worked-in-numbers scenes (at most 2 per block)."""
    if not SUBNET_WORDS.search(text) or not QUESTION.search(text) or len(addressing_table(text.split("\n"))) >= 2:
        return []
    out = []
    for m in re.finditer(rf"({IP})\s*(?:/\s*(\d{{1,2}})|\s+(?:mask\s+)?(255\.\d+\.\d+\.\d+))", text):
        ip = m.group(1)
        try:
            prefix = int(m.group(2)) if m.group(2) else ipaddress.ip_network(f"0.0.0.0/{m.group(3)}").prefixlen
        except ValueError:
            continue
        if not 8 <= prefix <= 32:
            continue
        near = text[m.end():m.end() + 160]
        need_h = re.search(r"(\d+)\s+(?:usable\s+)?hosts", near + text[max(0, m.start() - 120):m.start()], re.I)
        need_n = re.search(r"(\d+)\s+(?:equal\s+|more\s+|separate\s+)?(?:sub-?nets?|sub-?networks|networks)\b",
                           near + text[max(0, m.start() - 120):m.start()], re.I)
        key = (ip, prefix, bool(need_h), bool(need_n))
        if key in seen:
            continue
        got = None
        if need_n:
            n = int(next(g for g in need_n.groups() if g))
            if 2 <= n <= 256:
                got = nets_lines(ip, prefix, n)
                kind = f"{n} subnets from {ip}/{prefix}"
        if not got and need_h:
            n = int(need_h.group(1))
            if 2 <= n <= 100000:
                got = hosts_lines(ip, prefix, n)
                kind = f"{n} hosts in {ip}/{prefix}"
        if not got:
            ipaddress.ip_network(f"{ip}/{prefix}", strict=False)
            lines, facts = subnet_lines(ip, prefix)
            got = (lines, facts)
            kind = f"{ip}/{prefix}"
        seen.add(key)
        lines, facts = got
        out.append({"id": f"{sid}-SUB{len(out) + 1}", "title": _short(f"Subnetting {kind}", 70),
                    "idea_kind": "working", "visual_type": "subnet_steps",
                    "visuals": [{"type": "subnet_steps", "title": kind, "lines": lines, "facts": facts}],
                    "narration": "Let's work it out with plain numbers. " + " ".join(l.replace("−", "minus")
                                                                                     .rstrip(".") + "."
                                                                                     for l in lines),
                    "note": _short(lines[-1], 110), "source": {"pages": [page]}})
        if len(out) >= 2:
            break
    return out


# ====================================================================== addressing table -> topology

ROW = re.compile(rf"^\s*(?:(?P<dev>[A-Za-z][\w-]{{0,15}})\s+)?(?P<intf>(?:[GFSE]\w*?|Gig\w*|Fa\w*|Se\w*|Eth\w*|"
                 rf"Lo\w*|VLAN\s*\d+|Vlan\d+|NIC|e\d)[\d/.]*)\s+(?P<ip>{IP})\s+(?P<mask>255\.\d+\.\d+\.\d+|/\d+)"
                 rf"(?:\s+(?P<gw>{IP}|N/?A))?", re.I)


def addressing_table(lines):
    """[{device, interface, ip, mask, gateway}] from a page's text lines (the lab's Addressing Table)."""
    rows, dev = [], None
    for s in lines:
        m = ROW.match(s)
        if not m:
            continue
        if m.group("dev") and not re.fullmatch(r"(?i)G\w*|Fa\w*|Se\w*|Eth\w*|Lo\w*|VLAN|NIC", m.group("dev")):
            dev = m.group("dev")
        if not dev:
            continue
        mask = m.group("mask")
        if mask.startswith("/"):
            mask = str(ipaddress.ip_network(f"0.0.0.0{mask}").netmask)
        rows.append({"device": dev, "interface": m.group("intf"), "ip": m.group("ip"), "mask": mask,
                     "gateway": m.group("gw") if m.group("gw") and m.group("gw")[0].isdigit() else ""})
    return rows if len({r["device"] for r in rows}) >= 2 else []


def _kind(dev):
    d = dev.lower()
    if re.match(r"r\d|router|isp|edge|branch|hq", d):
        return "router"
    if re.match(r"s\d|sw|switch|d\d|dls|als", d):
        return "switch"
    if re.match(r"srv|server|web|dns|dhcp", d):
        return "server"
    return "pc"


def topology_scene(rows, sid, page):
    """The addressing table drawn as a network: links come from shared subnets."""
    devs = list(dict.fromkeys(r["device"] for r in rows))
    nets = {}
    for r in rows:
        n = ipaddress.ip_network(f"{r['ip']}/{r['mask']}", strict=False)
        nets.setdefault(n, []).append(r)
    links, seen = [], set()
    for n, members in nets.items():
        names = list(dict.fromkeys(m["device"] for m in members))
        if len(names) < 2:
            continue
        hub = next((d for d in names if _kind(d) == "switch"), None)
        if hub is None and len(names) > 2:
            hub = next((d for d in names if _kind(d) == "router"), names[0])
        pairs = [(hub, d) for d in names if d != hub] if hub else [(names[0], names[1])]
        for a, b in pairs:
            if (a, b) in seen or (b, a) in seen:
                continue
            seen.add((a, b))
            side = a if _kind(a) == "router" else b if _kind(b) == "router" else a
            intf = next((m["interface"] for m in members if m["device"] == side and m["interface"].upper() != "NIC"
                         and not m["interface"].upper().startswith("VLAN")), "")
            links.append({"from": a, "to": b, "label": f"{side} {intf}" if intf and side != a else intf})
    for r in rows:                                   # PCs whose gateway is a router port: link them too
        if r["gateway"] and not any(r["device"] in (l["from"], l["to"]) for l in links):
            owner = next((x["device"] for x in rows if x["ip"] == r["gateway"]), None)
            if owner:
                links.append({"from": owner, "to": r["device"], "label": ""})
    ips = {}
    for d in devs:
        mine = [r for r in rows if r["device"] == d]
        ips[d] = mine[0]["ip"] + (f" (+{len(mine) - 1})" if len(mine) > 1 else "")
    order = sorted(devs, key=lambda d: {"router": 0, "switch": 1, "server": 2, "pc": 3}[_kind(d)])
    nodes = [{"id": d, "label": d, "kind": _kind(d)} for d in order][:10]
    said = "; ".join(f"{r['device']} {r['interface']} is {r['ip']}" for r in rows[:6])
    return {"id": f"{sid}-TOPO", "title": "The network in this lab", "idea_kind": "diagram",
            "visual_type": "topology",
            "visuals": [{"type": "topology", "nodes": nodes, "links": links, "ips": ips}],
            "narration": f"Here is the network from the addressing table. {said}. Devices in the same subnet "
                         "are connected to each other.",
            "note": f"{len(devs)} devices, {len(nets)} subnets", "source": {"pages": [page]}}


# ====================================================================== lab check

def _sections(config):
    """running-config -> {"global": [lines], "interface G0/0": [lines], ...}."""
    out, cur = {"global": []}, "global"
    for raw in config.split("\n"):
        line = raw.rstrip()
        if not line.strip() or line.strip() == "!":
            if line.strip() == "!":
                cur = "global"
            continue
        if not line.startswith(" "):
            m = re.match(r"(interface|router|line|vlan|ip dhcp pool|ip access-list \S+)\s+(.+)", line, re.I)
            if m:
                cur = f"{m.group(1).lower()} {_norm_intf(m.group(2)) if m.group(1).lower() == 'interface' else m.group(2).strip()}"
                out.setdefault(cur, [])
                continue
            cur = "global"
            out["global"].append(line.strip())
        else:
            out.setdefault(cur, []).append(line.strip())
    return out


def _norm_intf(name):
    """g0/0/1, Gig0/0/1, GigabitEthernet0/0/1 -> gigabitethernet0/0/1 (so they compare equal)."""
    n = re.sub(r"\s+", "", name.lower())
    for short, full in (("gigabitethernet", "gigabitethernet"), ("gi", "gigabitethernet"), ("g", "gigabitethernet"),
                        ("fastethernet", "fastethernet"), ("fa", "fastethernet"), ("f", "fastethernet"),
                        ("serial", "serial"), ("se", "serial"), ("s", "serial"), ("ethernet", "ethernet"),
                        ("eth", "ethernet"), ("e", "ethernet"), ("loopback", "loopback"), ("lo", "loopback"),
                        ("vlan", "vlan")):
        if n.startswith(short) and n[len(short):len(short) + 1].isdigit():
            return full + n[len(short):]
    return n


def check_config(lab_text, config, device=None):
    """Lab goals from the lab's text (addressing table, VLANs, hostname, trunks, OSPF, SSH, passwords)
    checked against a running-config. -> [{"goal", "ok", "why"}]."""
    sec = _sections(config)
    glob = sec.get("global", [])
    host = next((l.split()[1] for l in glob if l.lower().startswith("hostname ")), None)
    device = device or host
    checks = []

    def add(goal, ok, why="", fix=""):
        checks.append({"goal": goal, "ok": bool(ok), "why": "" if ok else why, "fix": "" if ok else fix})

    rows = addressing_table(lab_text.split("\n"))
    mine = [r for r in rows if device and r["device"].lower() == device.lower()]
    if device and rows and any(r["device"].lower() == device.lower() for r in rows):
        add(f"hostname is {device}", host and host.lower() == device.lower(),
            f"hostname is {host or 'not set'}", f"configure terminal\nhostname {device}")
    for r in mine:
        if r["interface"].upper() == "NIC":
            continue
        name = _norm_intf(r["interface"])
        lines = sec.get(f"interface {name}")
        want = f"ip address {r['ip']} {r['mask']}"
        if lines is None:
            add(f"{r['interface']} has {r['ip']} {r['mask']}", False, f"interface {r['interface']} not found",
                f"interface {r['interface']}\nip address {r['ip']} {r['mask']}\nno shutdown")
            continue
        has = next((l for l in lines if l.lower().startswith("ip address")), "")
        add(f"{r['interface']} has {r['ip']} {r['mask']}", has.lower() == want.lower(),
            f"found '{has or 'no ip address'}'", f"interface {r['interface']}\n{want}")
        if not name.startswith(("vlan", "loopback")):
            add(f"{r['interface']} is switched on (no shutdown)", "shutdown" not in [l.lower() for l in lines],
                "it still says shutdown", f"interface {r['interface']}\nno shutdown")
        if r["gateway"] and name.startswith("vlan"):
            add(f"default gateway {r['gateway']}", any(l.lower() == f"ip default-gateway {r['gateway']}"
                                                         for l in glob), "ip default-gateway missing or different",
                f"ip default-gateway {r['gateway']}")
    names = {r["device"].lower() for r in rows} | {h.lower() for h in re.findall(r"\b([RS]\d|PC-?\w|SW\d)\b", lab_text)}
    prose = "\n".join(l for l in lab_text.split("\n") if not PROMPT.match(l.strip()))   # CLI lines: lab_commands
    mine_txt = []                                            # the lab's clauses meant for this device
    for sent in re.split(r"(?<=[.!?])\s+|\n\s*\n", prose):
        whose = None                                         # a clause without a device name belongs to the
        for clause in re.split(r"[,;]|\bthen\b|\band\b", sent):   # device named before it in the sentence
            named = {n for n in names if re.search(rf"\b{re.escape(n)}\b", clause, re.I)}
            whose = named or whose
            if not whose or (device and device.lower() in whose):
                mine_txt.append(clause)
    low = " ".join(mine_txt).lower()
    is_switch = any(k.startswith("vlan ") for k in sec) or any(
        l.lower().startswith("switchport") for k, v in sec.items() for l in v) or (device and _kind(device) == "switch")
    covered, ctx_done = set(), set()
    addr_done = {f"interface {_norm_intf(r['interface'])}" for r in mine}
    for ctx, cmd, label in lab_commands(lab_text, device):   # every command the lab shows for this device
        if ctx in addr_done and re.match(r"(ip add|no sh)", cmd, re.I):
            continue                                        # already checked from the addressing table
        key, test, fix = _expect(ctx, cmd, label)
        if not key or key in covered:
            continue
        covered.add(key)
        ctx_done.add(ctx)
        lines = sec.get(ctx, []) if ctx != "global" else glob
        if ctx != "global" and ctx not in sec:
            add(key, False, f"{label or ctx} is not configured", fix)
            continue
        add(key, test(lines), f"'{cmd}' is missing" + (f" under {label or ctx}" if ctx != "global" else ""), fix)
    done = " ".join(covered).lower()
    if is_switch:
        for vid, vname in re.findall(r"\bvlan\s+(\d{1,4})[ \t]+(?:named?|called)[ \t]+([A-Za-z][\w-]*)", low, re.I):
            if f"vlan {vid}" in done or int(vid) in (1,) or int(vid) >= 1002:
                continue
            ok = f"vlan {vid}" in sec
            add(f"VLAN {vid} exists", ok, "vlan not created", f"vlan {vid}\nname {vname}")
            got = next((l.split(None, 1)[1] for l in sec.get(f"vlan {vid}", []) if l.lower().startswith("name ")), "")
            if ok:
                add(f"VLAN {vid} is named {vname}", got.lower() == vname.lower(), f"named {got or 'nothing'}",
                    f"vlan {vid}\nname {vname}")
        for intf in re.findall(r"(?:make|configure|set)\s+([GF]\w*\d[\d/]*)\s+(?:as\s+)?(?:a\s+)?trunk", low, re.I):
            if f"interface {_norm_intf(intf)}" in ctx_done:
                continue
            lines = sec.get(f"interface {_norm_intf(intf)}", [])
            add(f"{intf} is a trunk", any(l.lower() == "switchport mode trunk" for l in lines),
                "switchport mode trunk missing", f"interface {intf}\nswitchport mode trunk")
    if not is_switch and re.search(r"configure ospf|router ospf|ospf process|enable ospf", low) \
            and "router ospf" not in done:
        add("OSPF is running", any(k.startswith("router ospf") for k in sec), "no router ospf section",
            "router ospf 1\nnetwork <network> <wildcard> area 0")
    if re.search(r"\bssh\b", low) and "transport input ssh" not in done:
        vty = [l.lower() for k, v in sec.items() if k.startswith("line vty") for l in v]
        add("SSH only on the vty lines", "transport input ssh" in vty, "transport input ssh missing",
            "line vty 0 4\ntransport input ssh\nlogin local")
    if re.search(r"\bssh\b", low):
        add("SSH keys can be made (ip domain-name set)", any(re.match(r"ip domain[- ]name", l, re.I) for l in glob),
            "set ip domain-name, then crypto key generate rsa",
            "ip domain-name ccna-lab.com\ncrypto key generate rsa general-keys modulus 2048")
    checks_text = [
        (r"enable secret|privileged.{0,30}password", "enable secret", "enable secret is set",
         lambda: any(l.lower().startswith("enable secret") for l in glob), "enable secret <password>"),
        (r"password-encryption|encrypt (all )?(the )?(plain|clear)", "service password-encryption",
         "passwords encrypted", lambda: any(l.lower() == "service password-encryption" for l in glob),
         "service password-encryption"),
        (r"banner", "banner motd", "banner motd is set", lambda: any(l.lower().startswith("banner motd") for l in glob),
         "banner motd #Authorized access only#"),
        (r"domain[- ]lookup", "no ip domain", "no ip domain-lookup",
         lambda: any(re.match(r"no ip domain[- ]lookup", l, re.I) for l in glob), "no ip domain-lookup"),
    ]
    for rx, seen_key, goal, test, fix in checks_text:
        if re.search(rx, low) and seen_key not in done:
            add(goal, test(), f"{seen_key} missing", fix)
    return checks


EXEC = re.compile(r"^((en(able)?|disable|end|exit|reload|wr(ite)?(\s+mem(ory)?)?|dir|\?)$|conf(igure)?(\s+t(erminal)?)?$|"
                  r"(copy|show|sh|ping|traceroute|tracert|erase|do|debug|undebug|terminal|delete)\s|"
                  r"clock\s+set|crypto\s+key)", re.I)


def lab_commands(lab_text, device):
    """(section, command) for every configuration command the lab shows typed on `device`
    (lines like "R1(config-if)# ip address ..."; the section follows interface / line / vlan / router)."""
    out, host, ctx, label = [], None, "global", ""
    for raw in lab_text.split("\n"):
        m = PROMPT.match(raw.strip())
        if not m or m.group(4) not in "#>":
            continue
        host, sub, cmd = m.group(1), m.group(3), m.group(5).strip()
        if not device or host.lower() != device.lower() or not cmd:
            continue
        if not sub:
            ctx = "global"
            continue
        if EXEC.match(cmd):
            if re.match(r"(exit|end)$", cmd, re.I):
                ctx = "global"
            continue
        head = re.match(r"(interface|int|router|line|vlan|ip dhcp pool|ip access-list \S+)\s+(.+)", cmd, re.I)
        if head and sub == "config" or head and sub and re.match(r"(interface|int)\s", cmd, re.I):
            kind = head.group(1).lower()
            kind = "interface" if kind in ("int", "interface") else kind
            name = _norm_intf(head.group(2)) if kind == "interface" else re.sub(r"\s+", " ", head.group(2).strip())
            ctx = f"{kind} {name}"
            label = head.group(2).strip() if kind == "interface" else ctx
            if kind == "vlan":
                out.append((ctx, cmd, label))
            continue
        if sub == "config":
            ctx, label = "global", ""
        out.append((ctx, cmd, label))
    return out


def _expect(ctx, cmd, label=""):
    """(goal text, test(lines) -> bool, fix) for one lab command, or (None, ...) to skip it."""
    c = re.sub(r"\s+", " ", cmd.strip())
    lc = c.lower()
    where = "" if ctx == "global" else (label or ctx.replace("interface ", "")) + ": "
    fix_head = "" if ctx == "global" else (ctx.split(" ", 1)[0] + " " + (label if ctx.startswith("interface") and label
                                                                          else ctx.split(" ", 1)[1])) + "\n"
    if ctx.startswith("vlan ") and lc.startswith("vlan "):
        return f"{ctx.upper()} exists", lambda lines: True, c
    if re.match(r"no sh(ut(down)?)?$", lc):
        return f"{where}switched on (no shutdown)", lambda lines: "shutdown" not in [l.lower() for l in lines], \
            fix_head + "no shutdown"
    if re.match(r"(enable secret|username \S+ (privilege \d+ )?secret|password )", lc):
        pre = " ".join(lc.split()[:2]) if not lc.startswith("username") else " ".join(lc.split()[:2])
        return f"{where}{pre} is set", lambda lines: any(l.lower().startswith(pre) for l in lines), fix_head + c
    if lc.startswith("no ip domain"):
        return "no ip domain-lookup", lambda lines: any(re.match(r"no ip domain[- ]lookup", l, re.I)
                                                        for l in lines), "no ip domain-lookup"
    if lc.startswith("banner motd"):
        return "banner motd is set", lambda lines: any(l.lower().startswith("banner motd") for l in lines), c
    if re.match(r"(description|desc) ", lc):
        return f"{where}has a description", lambda lines: any(l.lower().startswith("description") for l in lines), \
            fix_head + c
    full = _expand(c)
    return f"{where}{full}", lambda lines: any(_expand(l).lower() == full.lower() for l in lines), fix_head + full


ABBR = [(r"^ip add\b", "ip address"), (r"^sw\b", "switchport"), (r"^switchport mode tr\b", "switchport mode trunk"),
        (r"^switchport mode acc\b", "switchport mode access"), (r"^ip def\w* ", "ip default-gateway "),
        (r"^desc\b", "description")]


def _expand(cmd):
    c = re.sub(r"\s+", " ", cmd.strip())
    for rx, full in ABBR:
        c = re.sub(rx, full, c, flags=re.I)
    return c


def checklist_scene(checks, device, sid="CHECK"):
    bad = [c for c in checks if not c["ok"]]
    say = (f"{len(checks) - len(bad)} of {len(checks)} goals are done on {device}. " +
           (" ".join(f"Not yet: {c['goal']}, because {c['why']}." for c in bad[:5]) if bad else "Everything matches."))
    return {"id": sid, "title": f"Lab check: {device}", "idea_kind": "check", "visual_type": "checklist",
            "visuals": [{"type": "checklist", "items": checks}], "narration": say, "source": {"pages": []}}


# ====================================================================== drawings

def _cap(s):
    return s[:1].upper() + s[1:] if s else s


def _short(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n - 1].rsplit(" ", 1)[0] + "…"


def register():
    import visuals
    if "ios_cli" in visuals.BUILDERS:
        return
    from canvas import INK, MUTED, fit_text
    from drawlib import _Track

    def mono(el):
        if el:
            el["fontFamily"] = 3
        return el

    def terminal(cv, x, y, w, h, step, title):
        cv.rect(x, y, w, h, step, "#212529", "#495057", 2)
        cv.rect(x, y, w, 30, step, "#495057", "#495057", 1)
        for i, c in enumerate(("#fa5252", "#fab005", "#40c057")):
            cv.ellipse(x + 12 + i * 20, y + 9, 12, 12, step, c, c, 1)
        cv.text(x + w / 2, y + 15, title, step, 15, "#f8f9fa", "center", "middle", math=False)

    def build_ios_cli(cv, v, box, step):
        steps = [s for s in v.get("steps") or [] if isinstance(s, dict) and s.get("cmd")][:12]
        if not steps:
            return step
        x0, y0, x1, y1 = box
        W, H = x1 - x0, y1 - y0
        tw = W * 0.56
        lh = min(40, (H - 60) / len(steps))
        longest = max(len(s["prompt"]) for s in steps) + 2 + max(len(s["cmd"]) for s in steps)
        fs = max(12, min(21, lh * 0.62, (tw - 40) / max(longest, 1) / 0.6))
        terminal(cv, x0, y0, tw, H, step, "Cisco IOS")
        step += 1
        rx, rw = x0 + tw + 34, x1 - (x0 + tw + 34)
        ladder = ["user", "priv", "global", "sub"]
        host = (PROMPT.match(steps[-1]["prompt"]) or PROMPT.match("R1#")).group(1)
        names = {"user": f"User EXEC  ({host}>)", "priv": f"Privileged EXEC  ({host}#)",
                 "global": f"Global config  ({host}(config)#)", "sub": "Sub-config  (interface, line, router, vlan)"}
        bh = min(58, (H * 0.5) / 4 - 10)
        cv.text(rx, y0, "mode", step - 1, 18, MUTED, "left", "top", math=False)
        for i, m in enumerate(ladder):
            cv.rect(rx, y0 + 28 + i * (bh + 10), rw, bh, step - 1, "#f8f9fa", "#adb5bd", 1.5)
            cv.text(rx + 14, y0 + 28 + i * (bh + 10) + bh / 2, names[m], step - 1, 17, MUTED, "left", "middle",
                    math=False)
        n = len(steps)
        col = x0 + 16 + max(len(s["prompt"]) for s in steps) * fs * 0.6 + fs * 0.8   # commands in one column
        for k, s in enumerate(steps):
            y = y0 + 44 + k * lh
            mono(cv.text(x0 + 16, y, s["prompt"], step, fs, "#69db7c", "left", "top", math=False))
            mono(cv.text(col, y, s["cmd"], step, fs, "#f8f9fa", "left", "top", math=False))
            until = None if k == n - 1 else step + 1
            t = _Track(cv)
            hl = cv.rect(x0 + 6, y - 4, tw - 12, lh, step, "#fab005", "#fab005", 1)
            hl["opacity"] = 22
            mi = ladder.index(s.get("mode", "user")) if s.get("mode") in ladder else 0
            cv.rect(rx, y0 + 28 + mi * (bh + 10), rw, bh, step, "#d3f9d8", "#2f9e44", 2.5)
            cv.text(rx + 14, y0 + 28 + mi * (bh + 10) + bh / 2, names[s.get("mode", "user")], step, 17,
                    "#2b8a3e", "left", "middle", math=False)
            ny = y0 + 28 + 4 * (bh + 10) + 16
            cv.text(rx, ny, f"command {k + 1} of {n}", step, 16, MUTED, "left", "top", math=False)
            note, nsz = fit_text(s.get("note") or "", rw, max(60, y1 - ny - 30), 24, 15)
            cv.text(rx, ny + 28, note, step, nsz, INK, "left", "top", math=False)
            t.tag(until=until, fade=True)
            step += 1
        return step

    def build_show_explain(cv, v, box, step):
        lines = [str(l) for l in (v.get("lines") or [])][:18]
        steps = [s for s in v.get("steps") or [] if isinstance(s, dict)][:8]
        if not lines or not steps:
            return step
        x0, y0, x1, y1 = box
        W, H = x1 - x0, y1 - y0
        tw = W * 0.62
        lh = min(32, (H - 50) / len(lines))
        fs = max(11, min(18, lh * 0.66, (tw - 30) / max(len(max(lines, key=len)), 1) / 0.6))
        terminal(cv, x0, y0, tw, H, step, v.get("command") or "show")
        for i, l in enumerate(lines):
            mono(cv.text(x0 + 14, y0 + 42 + i * lh, l.replace("\t", "    ") or " ", step, fs, "#f8f9fa", "left",
                         "top", math=False))
        step += 1
        rx, rw = x0 + tw + 30, x1 - (x0 + tw + 30)
        for k, s in enumerate(steps):
            i = int(s.get("line") or 0)
            until = None if k == len(steps) - 1 else step + 1
            t = _Track(cv)
            if 0 <= i < len(lines):
                hl = cv.rect(x0 + 6, y0 + 38 + i * lh, tw - 12, lh, step, "#fab005", "#fab005", 1)
                hl["opacity"] = 25
                cv.arrow(rx - 8, y0 + 38 + i * lh + lh / 2, x0 + tw - 4, y0 + 38 + i * lh + lh / 2, step,
                         color="#f08c00")
            cv.text(rx, y0, f"line {k + 1} of {len(steps)}", step, 16, MUTED, "left", "top", math=False)
            note, nsz = fit_text(s.get("note") or "", rw, H - 60, 24, 15)
            cv.text(rx, y0 + 34, note, step, nsz, INK, "left", "top", math=False)
            t.tag(until=until, fade=True)
            step += 1
        return step

    def build_subnet_steps(cv, v, box, step):
        lines = [str(l) for l in v.get("lines") or []][:9]
        if not lines:
            return step
        x0, y0, x1, y1 = box
        W, H = x1 - x0, y1 - y0
        f = v.get("facts") or {}
        bar = bool(f.get("block") and "value" in f)
        lh = min(56, (H - (150 if bar else 10)) / len(lines))
        for i, l in enumerate(lines):
            cv.ellipse(x0, y0 + i * lh + 4, 30, 30, step, "#e7f5ff", "#1971c2", 1.5)
            cv.text(x0 + 15, y0 + i * lh + 19, str(i + 1), step, 16, "#1971c2", "center", "middle", math=False)
            txt, sz = fit_text(l, W - 60, lh - 6, 26, 14)
            cv.text(x0 + 46, y0 + i * lh + 4, txt, step, sz, "#2f9e44" if i == len(lines) - 1 else INK, "left",
                    "top", math=False)
            step += 1
        if bar:                                       # the octet as a number line cut into blocks
            by = y1 - 110
            block = int(f["block"])
            cuts = list(range(0, 257, block))
            if len(cuts) > 17:                         # small blocks: show the area around the value only
                lo = max(0, f["start"] - 4 * block)
                cuts = [c for c in cuts if lo <= c <= lo + 16 * block]
            a, b = cuts[0], cuts[-1]
            span = max(1, b - a)
            octn = ["1st", "2nd", "3rd", "4th"][int(f.get("octet", 3))]
            cv.text(x0, by - 34, f"the {octn} number, cut into blocks of {block}", step, 17, MUTED, "left", "top",
                    math=False)
            for c0, c1 in zip(cuts, cuts[1:]):
                xa = x0 + (c0 - a) / span * W
                xb = x0 + (c1 - a) / span * W
                mine = c0 == f["start"]
                cv.rect(xa, by, xb - xa, 44, step, "#b2f2bb" if mine else "#f8f9fa", "#2f9e44" if mine else "#adb5bd",
                        2 if mine else 1, rounded=False)
                cv.text(xa + 2, by + 50, str(c0), step, 14, INK if mine else MUTED, "left", "top", math=False)
            vx = x0 + (f["value"] - a) / span * W
            if a <= f["value"] <= b:
                cv.arrow(vx, by - 2, vx, by + 40, step, color="#e03131")
                cv.text(vx, by - 6, str(f["value"]), step, 18, "#e03131", "center", "bottom", math=False)
            step += 1
        return step

    def build_checklist(cv, v, box, step):
        items = [c for c in v.get("items") or [] if isinstance(c, dict)][:12]
        if not items:
            return step
        x0, y0, x1, y1 = box
        lh = min(56, (y1 - y0) / len(items))
        for i, c in enumerate(items):
            y = y0 + i * lh
            ok = c.get("ok")
            cv.rect(x0, y, x1 - x0, lh - 8, step, "#ebfbee" if ok else "#fff5f5", "#2f9e44" if ok else "#e03131", 1.5)
            cv.text(x0 + 16, y + (lh - 8) / 2, "✓" if ok else "✗", step, 26, "#2f9e44" if ok else "#e03131", "left",
                    "middle", math=False)
            cv.text(x0 + 56, y + (lh - 8) / 2, _short(c.get("goal"), 60), step, 20, INK, "left", "middle", math=False)
            if not ok and c.get("why"):
                cv.text(x1 - 16, y + (lh - 8) / 2, _short(c["why"], 46), step, 16, "#c92a2a", "right", "middle",
                        math=False)
            step += 1
        return step

    visuals.BUILDERS.update({"ios_cli": build_ios_cli, "show_explain": build_show_explain,
                             "subnet_steps": build_subnet_steps, "checklist": build_checklist})
    visuals.ALIASES.update({"cisco_cli": "ios_cli", "ios": "ios_cli", "show_output": "show_explain",
                            "subnetting": "subnet_steps", "lab_check": "checklist"})
