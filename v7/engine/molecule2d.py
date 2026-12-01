"""
StudyMate - molecules drawn natively from SMILES (RDKit lays them out, Excalidraw draws them
stroke by stroke). The AI only has to give a SMILES string ("CC=O") or a name; RDKit works out the
2D coordinates, and the engine computes the formula, the molar mass, the functional groups and,
for Lewis structures, every lone pair.

  {"type": "molecule2d", "smiles": "CC(=O)O"}                 acetic acid
  {"type": "molecule2d", "name": "aspirin"}                    by name (about 100 built in)
  {"type": "molecule2d", "smiles": "O", "style": "lewis"}      lone pairs drawn as dot pairs
  style: "full" (every H drawn, default for small molecules) | "skeletal" (textbook line drawing,
         default for rings and big molecules) | "lewis"
  groups: true (default) circles and names the functional groups in the last step

Drawn in steps: the carbon backbone first, then the other atoms, then hydrogens and lone pairs,
then the functional groups. Bonds: single, double (two lines; inside the ring for ring bonds),
triple, wedges and hashed wedges for stereo bonds, charges as superscripts.

pip install rdkit     (without it the chemfig drawing is used instead)
"""
import math
import re

import visuals
from canvas import INK, MUTED

NAMES = {  # common names -> SMILES
    "water": "O", "ammonia": "N", "methane": "C", "ethane": "CC", "propane": "CCC", "butane": "CCCC",
    "isobutane": "CC(C)C", "pentane": "CCCCC", "hexane": "CCCCCC", "octane": "CCCCCCCC",
    "ethene": "C=C", "ethylene": "C=C", "propene": "CC=C", "ethyne": "C#C", "acetylene": "C#C",
    "methanol": "CO", "ethanol": "CCO", "propanol": "CCCO", "isopropanol": "CC(C)O", "butanol": "CCCCO",
    "ethylene glycol": "OCCO", "glycerol": "OCC(O)CO", "phenol": "Oc1ccccc1",
    "formaldehyde": "C=O", "methanal": "C=O", "acetaldehyde": "CC=O", "ethanal": "CC=O",
    "acetone": "CC(C)=O", "propanone": "CC(C)=O", "butanone": "CCC(C)=O",
    "formic acid": "OC=O", "methanoic acid": "OC=O", "acetic acid": "CC(=O)O", "ethanoic acid": "CC(=O)O",
    "propanoic acid": "CCC(=O)O", "butanoic acid": "CCCC(=O)O", "benzoic acid": "OC(=O)c1ccccc1",
    "oxalic acid": "OC(=O)C(=O)O", "citric acid": "OC(=O)CC(O)(CC(=O)O)C(=O)O", "lactic acid": "CC(O)C(=O)O",
    "pyruvic acid": "CC(=O)C(=O)O", "pyruvate": "CC(=O)C(=O)[O-]",
    "methyl acetate": "COC(C)=O", "ethyl acetate": "CCOC(C)=O", "dimethyl ether": "COC", "diethyl ether": "CCOCC",
    "methylamine": "CN", "ethylamine": "CCN", "aniline": "Nc1ccccc1", "acetamide": "CC(N)=O", "urea": "NC(N)=O",
    "chloromethane": "CCl", "dichloromethane": "ClCCl", "chloroform": "ClC(Cl)Cl", "carbon tetrachloride": "ClC(Cl)(Cl)Cl",
    "benzene": "c1ccccc1", "toluene": "Cc1ccccc1", "xylene": "Cc1ccccc1C", "naphthalene": "c1ccc2ccccc2c1",
    "styrene": "C=Cc1ccccc1", "cyclohexane": "C1CCCCC1", "cyclopentane": "C1CCCC1", "cyclohexene": "C1=CCCCC1",
    "pyridine": "c1ccncc1", "furan": "c1ccoc1", "pyrrole": "c1cc[nH]c1",
    "carbon dioxide": "O=C=O", "carbon monoxide": "[C-]#[O+]", "hydrogen cyanide": "C#N",
    "hydrogen peroxide": "OO", "hydrogen sulfide": "S", "sulfuric acid": "OS(=O)(=O)O", "nitric acid": "O[N+](=O)[O-]",
    "phosphoric acid": "OP(=O)(O)O", "hydrochloric acid": "Cl", "hydrogen chloride": "Cl", "hydrogen fluoride": "F",
    "ozone": "[O-][O+]=O", "nitrogen dioxide": "[O]N=O", "sulfur dioxide": "O=S=O", "carbonate": "[O-]C([O-])=O",
    "bicarbonate": "OC([O-])=O", "nitrate": "[O-][N+]([O-])=O", "sulfate": "[O-]S([O-])(=O)=O",
    "ammonium": "[NH4+]", "hydroxide": "[OH-]", "hydronium": "[OH3+]",
    "oxygen": "O=O", "nitrogen": "N#N", "hydrogen": "[H][H]", "chlorine": "ClCl", "fluorine": "FF",
    # biology
    "glucose": "OC[C@H]1OC(O)[C@H](O)[C@@H](O)[C@@H]1O", "fructose": "OCC1(O)OC[C@@H](O)[C@@H](O)[C@@H]1O",
    "ribose": "OC[C@H]1OC(O)[C@H](O)[C@@H]1O", "deoxyribose": "OC[C@H]1OC(O)C[C@@H]1O",
    "sucrose": "OC[C@H]1O[C@@](CO)(O[C@H]2O[C@H](CO)[C@@H](O)[C@H](O)[C@H]2O)[C@@H](O)[C@@H]1O",
    "glycine": "NCC(=O)O", "alanine": "C[C@H](N)C(=O)O", "serine": "N[C@@H](CO)C(=O)O",
    "cysteine": "N[C@@H](CS)C(=O)O", "valine": "CC(C)[C@H](N)C(=O)O", "leucine": "CC(C)C[C@H](N)C(=O)O",
    "phenylalanine": "N[C@@H](Cc1ccccc1)C(=O)O", "aspartic acid": "N[C@@H](CC(=O)O)C(=O)O",
    "glutamic acid": "N[C@@H](CCC(=O)O)C(=O)O", "lysine": "NCCCC[C@H](N)C(=O)O", "tyrosine": "N[C@@H](Cc1ccc(O)cc1)C(=O)O",
    "amino acid": "NC(C)C(=O)O", "dipeptide": "NCC(=O)NC(C)C(=O)O", "peptide bond": "NCC(=O)NC(C)C(=O)O",
    "adenine": "Nc1ncnc2[nH]cnc12", "guanine": "Nc1nc2[nH]cnc2c(=O)[nH]1", "cytosine": "Nc1cc[nH]c(=O)n1",
    "thymine": "Cc1c[nH]c(=O)[nH]c1=O", "uracil": "O=c1cc[nH]c(=O)[nH]1",
    "palmitic acid": "CCCCCCCCCCCCCCCC(=O)O", "stearic acid": "CCCCCCCCCCCCCCCCCC(=O)O",
    "oleic acid": "CCCCCCCC/C=C\\CCCCCCCC(=O)O", "fatty acid": "CCCCCCCCCC(=O)O",
    "cholesterol": "CC(C)CCC[C@@H](C)[C@H]1CC[C@H]2[C@@H]3CC=C4C[C@@H](O)CC[C@]4(C)[C@H]3CC[C@]12C",
    "atp": "Nc1ncnc2c1ncn2[C@@H]1O[C@H](COP(=O)(O)OP(=O)(O)OP(=O)(O)O)[C@@H](O)[C@H]1O",
    "caffeine": "Cn1cnc2c1c(=O)n(C)c(=O)n2C", "aspirin": "CC(=O)Oc1ccccc1C(=O)O", "ibuprofen": "CC(C)Cc1ccc(C(C)C(=O)O)cc1",
    "paracetamol": "CC(=O)Nc1ccc(O)cc1", "acetaminophen": "CC(=O)Nc1ccc(O)cc1", "nicotine": "CN1CCC[C@H]1c1cccnc1",
    "dopamine": "NCCc1ccc(O)c(O)c1", "serotonin": "NCCc1c[nH]c2ccc(O)cc12", "adrenaline": "CNC[C@H](O)c1ccc(O)c(O)c1",
}

# functional groups: (name, SMARTS, colour) - checked in this order, an atom is named once
GROUPS = [
    ("carboxylic acid", "[CX3](=O)[OX2H1]", "#ffc9c9"), ("carboxylate", "[CX3](=O)[O-]", "#ffc9c9"),
    ("ester", "[#6][CX3](=O)[OX2H0][#6]", "#ffd8a8"), ("amide", "[NX3][CX3](=[OX1])", "#d0bfff"),
    ("aldehyde", "[CX3H1](=O)[#6,#1]", "#ffec99"), ("aldehyde", "[CX3H2]=O", "#ffec99"),
    ("ketone", "[#6][CX3](=O)[#6]", "#ffec99"), ("phosphate", "P(=O)(O)O", "#c5f6fa"),
    ("phenol", "c[OX2H]", "#b2f2bb"), ("alcohol", "[CX4][OX2H]", "#b2f2bb"),
    ("ether", "[OD2]([#6])[#6]", "#e9ecef"), ("amine", "[NX3;H2,H1,H0;!$(NC=O);!$(N=*);!$(Na)][#6]", "#a5d8ff"),
    ("thiol", "[#6][SX2H]", "#fff3bf"), ("nitrile", "C#N", "#a5d8ff"), ("alkyne", "C#C", "#eebefa"),
    ("alkene", "[CX3]=[CX3]", "#eebefa"), ("benzene ring", "c1ccccc1", "#e7f5ff"),
    ("haloalkane", "[#6][F,Cl,Br,I]", "#d3f9d8"),
]
VALENCE_E = {"H": 1, "B": 3, "C": 4, "N": 5, "O": 6, "F": 7, "P": 5, "S": 6, "Cl": 7, "Br": 7, "I": 7, "Si": 4, "Se": 6, "Xe": 8, "Kr": 8, "As": 5, "Te": 6, "Be": 2, "Al": 3}
ATOM_COL = {"O": "#e03131", "N": "#1971c2", "S": "#e8590c", "Cl": "#2f9e44", "F": "#2f9e44", "Br": "#a61e4d",
            "I": "#7048e8", "P": "#e8590c"}


def available():
    try:
        import rdkit  # noqa: F401
        return True
    except ImportError:
        return False


def smiles_for(v):
    s = str(v.get("smiles") or "").strip()
    if s:
        return s
    name = str(v.get("name") or v.get("molecule") or v.get("formula") or "").strip().lower()
    return NAMES.get(name) or NAMES.get(name.rstrip("s")) or (
        {"h2o": "O", "nh3": "N", "ch4": "C", "co2": "O=C=O", "hcl": "Cl", "hf": "F", "o2": "O=O", "n2": "N#N",
         "h2": "[H][H]", "cl2": "ClCl", "f2": "FF", "hcn": "C#N", "ch2o": "C=O", "c2h6": "CC", "c2h4": "C=C",
         "c2h2": "C#C", "h2o2": "OO", "h2s": "S", "so2": "O=S=O", "co": "[C-]#[O+]", "c2h5oh": "CCO", "ch3oh": "CO",
         "ch3cooh": "CC(=O)O", "c6h6": "c1ccccc1", "c6h12o6": NAMES["glucose"], "c3h8": "CCC", "c4h10": "CCCC",
         "nh4": "[NH4+]", "h3o": "[OH3+]", "bf3": "FB(F)F", "bcl3": "ClB(Cl)Cl", "becl2": "Cl[Be]Cl", "pcl3": "ClP(Cl)Cl",
         "ccl4": "ClC(Cl)(Cl)Cl", "chcl3": "ClC(Cl)Cl", "ch2cl2": "ClCCl", "ch3cl": "CCl", "hno3": "O[N+](=O)[O-]",
         "h2so4": "OS(=O)(=O)O", "h3po4": "OP(=O)(O)O", "c2h6o": "CCO", "ch2o2": "OC=O", "c3h6o": "CC(C)=O",
         "no2": "[O]N=O", "o3": "[O-][O+]=O", "n2h4": "NN", "sf6": "FS(F)(F)(F)(F)F", "sf4": "FS(F)(F)F",
         "pcl5": "ClP(Cl)(Cl)(Cl)Cl", "xef4": "F[Xe](F)(F)F", "xef2": "F[Xe]F", "xef6": "F[Xe](F)(F)(F)(F)F",
         "clf3": "FCl(F)F", "brf3": "FBr(F)F", "brf5": "FBr(F)(F)(F)F", "if5": "FI(F)(F)(F)F", "if7": "FI(F)(F)(F)(F)(F)F",
         "icl4": "Cl[I-](Cl)(Cl)Cl", "i3": "I[I-]I", "icl2": "Cl[I-]Cl", "sef4": "F[Se](F)(F)F", "tecl4": "Cl[Te](Cl)(Cl)Cl",
         "so3": "O=S(=O)=O", "co3": "[O-]C([O-])=O", "no3": "[O-][N+]([O-])=O", "so4": "[O-]S([O-])(=O)=O",
         "po4": "[O-]P([O-])([O-])=O", "clo4": "[O-]Cl(=O)(=O)=O", "sih4": "[SiH4]", "ph3": "P", "h2se": "[SeH2]"}.get(name.replace(" ", "").rstrip("+-")))


def mol_from(smiles):
    """RDKit molecule; hypervalent ones (ClF3, ICl4-, XeF4) are read without the strict valence check."""
    from rdkit import Chem, RDLogger
    RDLogger.DisableLog("rdApp.*")
    m = Chem.MolFromSmiles(smiles)
    if m is None:
        m = Chem.MolFromSmiles(smiles, sanitize=False)
        if m is None:
            return None
        m.UpdatePropertyCache(strict=False)
        Chem.SanitizeMol(m, Chem.SanitizeFlags.SANITIZE_ALL ^ Chem.SanitizeFlags.SANITIZE_PROPERTIES)
    return m


GEOMETRY = {(2, 0): "linear", (3, 0): "trigonal planar", (3, 1): "bent", (4, 0): "tetrahedral",
            (4, 1): "trigonal pyramidal", (4, 2): "bent", (5, 0): "trigonal bipyramidal", (5, 1): "seesaw",
            (5, 2): "T-shaped", (5, 3): "linear", (6, 0): "octahedral", (6, 1): "square pyramidal", (6, 2): "square planar"}
HYB = {2: "sp", 3: "sp²", 4: "sp³", 5: "sp³d", 6: "sp³d²"}


def lone_pairs(a):
    ve = VALENCE_E.get(a.GetSymbol())
    if ve is None:
        return 0
    bonds = sum(bb.GetBondTypeAsDouble() for bb in a.GetBonds()) + a.GetTotalNumHs()
    return max(0, int(round((ve - bonds - a.GetFormalCharge()) / 2)))


def vsepr(mol):
    """Central atom, steric number, hybridization, electron and molecular geometry (VSEPR)."""
    atoms = [a for a in mol.GetAtoms() if a.GetSymbol() != "H"]
    if len(atoms) < 2 and not any(a.GetTotalNumHs() for a in atoms):
        return None
    c = max(atoms, key=lambda a: (a.GetDegree() + a.GetTotalNumHs(), -a.GetIdx()))
    n = c.GetDegree() + c.GetTotalNumHs()
    lp = lone_pairs(c) if c.GetSymbol() not in ("H",) else 0
    if c.GetSymbol() == "C" and c.GetFormalCharge() == 0:
        lp = 0
    sn = n + lp
    return {"atom": c.GetSymbol(), "idx": c.GetIdx(), "bonded": n, "lone": lp, "steric": sn,
            "hyb": HYB.get(sn, "?"), "electron_geometry": GEOMETRY.get((sn, 0), "?"),
            "shape": GEOMETRY.get((sn, lp), "?")}


def analyse(smiles):
    """Formula, molar mass and functional groups, computed by RDKit."""
    from rdkit import Chem
    from rdkit.Chem import Descriptors, rdMolDescriptors
    m = mol_from(smiles)
    if m is None:
        return None
    used, found = set(), []
    for name, sm, col in GROUPS:
        patt = Chem.MolFromSmarts(sm)
        for match in m.GetSubstructMatches(patt):
            if set(match) & used and name != "benzene ring":
                continue
            found.append((name, match, col))
            used |= set(match)
    return {"mol": m, "formula": rdMolDescriptors.CalcMolFormula(m), "mass": Descriptors.MolWt(m), "groups": found,
            "vsepr": vsepr(m)}


def _sub(formula):
    return "".join("₀₁₂₃₄₅₆₇₈₉"[int(c)] if c.isdigit() else c for c in formula)


def build_molecule(cv, v, box, step):
    from rdkit import Chem
    from rdkit.Chem import AllChem
    smi = smiles_for(v)
    info = analyse(smi) if smi else None
    if not info:
        return step
    mol = info["mol"]
    style = str(v.get("style") or "").lower()
    heavy = mol.GetNumHeavyAtoms()
    ring = mol.GetRingInfo().NumRings() > 0
    if style not in ("full", "skeletal", "lewis"):
        style = "full" if heavy <= 7 and not ring else "skeletal"
    lewis = style == "lewis"
    full = style in ("full", "lewis")
    try:
        m = Chem.AddHs(mol) if full else Chem.Mol(mol)
    except Exception:
        m = Chem.Mol(mol)
    try:
        Chem.Kekulize(m, clearAromaticFlags=True)
    except Exception:
        pass
    AllChem.Compute2DCoords(m)
    try:
        Chem.WedgeMolBonds(m, m.GetConformer())
    except Exception:
        pass
    conf = m.GetConformer()
    P = [(conf.GetAtomPosition(i).x, -conf.GetAtomPosition(i).y) for i in range(m.GetNumAtoms())]
    x0, y0, x1, y1 = box
    groups = bool(v.get("groups", True)) and info["groups"] and not lewis
    cap = 70 if groups else 40
    xs, ys = [p[0] for p in P], [p[1] for p in P]
    spanx, spany = (max(xs) - min(xs)) or 1, (max(ys) - min(ys)) or 1
    pad = 150 if groups or lewis else 110
    k = min((x1 - x0 - 2 * pad) / spanx, (y1 - y0 - 50 - cap - pad) / spany, 150.0)
    cx, cy = (x0 + x1) / 2, y0 + 20 + (y1 - y0 - cap - 20) / 2
    mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    pos = [(cx + (p[0] - mx) * k, cy + (p[1] - my) * k) for p in P]
    font = max(18, min(40, k * 0.42))

    def label(a):
        sym = a.GetSymbol()
        if not full and sym == "C" and a.GetDegree() > 0 and a.GetFormalCharge() == 0:
            return ""
        h = a.GetTotalNumHs() if not full else 0
        s = sym + ("H" if h == 1 else f"H{'₀₁₂₃₄₅₆₇₈₉'[h]}" if h > 1 else "")
        q = a.GetFormalCharge()
        if q:
            s += ("⁺" if q > 0 else "⁻") if abs(q) == 1 else f"{abs(q)}{'⁺' if q > 0 else '⁻'}"
        return s

    labels = [label(a) for a in m.GetAtoms()]
    # steps: backbone (C-C), then hetero atoms, then H and lone pairs, then groups
    def phase(a):
        return 0 if a.GetSymbol() == "C" else 2 if a.GetSymbol() == "H" else 1
    st = {i: step + phase(a) for i, a in enumerate(m.GetAtoms())}
    used_steps = sorted(set(st.values()))
    remap = {s0: step + j for j, s0 in enumerate(used_steps)}
    st = {i: remap[s0] for i, s0 in st.items()}
    last = max(st.values())

    def shrink(i, toward):
        (ax, ay), (bx, by) = pos[i], pos[toward]
        d = math.hypot(bx - ax, by - ay) or 1
        r = (font * 0.32 * max(1, len(labels[i]) * 0.55)) if labels[i] else 0
        r = min(r, d * 0.35)
        return ax + (bx - ax) / d * r, ay + (by - ay) / d * r

    # rings: which side is "inside" for ring double bonds
    rinfo = m.GetRingInfo()
    centres = {}
    for rg in rinfo.BondRings():
        atoms = set()
        for bi in rg:
            b = m.GetBondWithIdx(bi)
            atoms |= {b.GetBeginAtomIdx(), b.GetEndAtomIdx()}
        c = (sum(pos[a][0] for a in atoms) / len(atoms), sum(pos[a][1] for a in atoms) / len(atoms))
        for bi in rg:
            centres.setdefault(bi, c)

    for b in m.GetBonds():
        i, j = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
        s = max(st[i], st[j])
        (ax, ay), (bx, by) = shrink(i, j), shrink(j, i)
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        order = b.GetBondTypeAsDouble()
        dirn = b.GetBondDir()
        gap = max(5.0, k * 0.09)
        if dirn == Chem.BondDir.BEGINWEDGE:
            w = gap * 1.1
            cv.polygon([(ax, ay), (bx + nx * w, by + ny * w), (bx - nx * w, by - ny * w)], s, INK, INK, 1)
        elif dirn == Chem.BondDir.BEGINDASH:
            for t in range(1, 7):
                f = t / 7
                w = gap * 1.1 * f
                px, py = ax + dx * f, ay + dy * f
                cv.line([(px + nx * w, py + ny * w), (px - nx * w, py - ny * w)], s, INK, 2)
        elif order >= 2.9:
            for o in (-1, 0, 1):
                cv.line([(ax + nx * gap * o, ay + ny * gap * o), (bx + nx * gap * o, by + ny * gap * o)], s, INK, 2)
        elif order >= 1.9:
            if b.GetIdx() in centres and not (labels[i] or labels[j]):
                ccx, ccy = centres[b.GetIdx()]
                side = 1 if ((ccx - (ax + bx) / 2) * nx + (ccy - (ay + by) / 2) * ny) > 0 else -1
                cv.line([(ax, ay), (bx, by)], s, INK, 2)
                cv.line([(ax + dx * 0.14 + nx * gap * 1.6 * side, ay + dy * 0.14 + ny * gap * 1.6 * side),
                         (bx - dx * 0.14 + nx * gap * 1.6 * side, by - dy * 0.14 + ny * gap * 1.6 * side)], s, INK, 2)
            else:
                for o in (-0.5, 0.5):
                    cv.line([(ax + nx * gap * o * 1.5, ay + ny * gap * o * 1.5),
                             (bx + nx * gap * o * 1.5, by + ny * gap * o * 1.5)], s, INK, 2)
        else:
            cv.line([(ax, ay), (bx, by)], s, INK, 2)

    for i, a in enumerate(m.GetAtoms()):
        if labels[i]:
            cv.text(pos[i][0], pos[i][1], labels[i], st[i], font, ATOM_COL.get(a.GetSymbol(), INK), "center", "middle",
                    math=False)

    lone_total = 0
    if lewis:                                   # lone pairs: (valence electrons - bonds - charge) / 2
        for i, a in enumerate(m.GetAtoms()):
            if VALENCE_E.get(a.GetSymbol()) is None or a.GetSymbol() in ("H", "C") and a.GetFormalCharge() == 0:
                continue
            lp = lone_pairs(a)
            if lp <= 0:
                continue
            lone_total += lp
            taken = [math.atan2(pos[nb.GetIdx()][1] - pos[i][1], pos[nb.GetIdx()][0] - pos[i][0]) for nb in a.GetNeighbors()]
            cands = [math.radians(d) for d in range(0, 360, 15)]
            chosen = []
            for _ in range(lp):
                best = max(cands, key=lambda c: min([abs(math.atan2(math.sin(c - t), math.cos(c - t))) for t in taken + chosen]
                                                    or [math.pi]))
                chosen.append(best)
            r = font * 0.95
            for ang in chosen:
                px, py = pos[i][0] + r * math.cos(ang), pos[i][1] + r * math.sin(ang)
                ox, oy = -math.sin(ang) * font * 0.14, math.cos(ang) * font * 0.14
                for sgn in (1, -1):
                    cv.ellipse(px + ox * sgn - 3.5, py + oy * sgn - 3.5, 7, 7, last + 1, INK, INK, 1)
        last += 1 if lone_total else 0

    # functional groups: a soft highlight around each, named
    names = []
    if groups:
        gstep = last + 1
        # atom indices of mol and m agree for heavy atoms (AddHs appends the hydrogens at the end)
        for gi, (name, match, col) in enumerate(info["groups"][:5]):
            pts = [pos[a] for a in match if a < len(pos)]
            if not pts:
                continue
            gx0, gy0 = min(p[0] for p in pts) - font * 0.9, min(p[1] for p in pts) - font * 0.9
            gx1, gy1 = max(p[0] for p in pts) + font * 0.9, max(p[1] for p in pts) + font * 0.9
            el = cv.ellipse(gx0, gy0, gx1 - gx0, gy1 - gy0, gstep, "transparent", "#f08c00", 2)
            el["strokeStyle"] = "dashed"
            cv.text((gx0 + gx1) / 2, gy1 + 4, name, gstep, 18, "#d9480f", "center", "top", math=False)
            names.append(name)
        last = gstep
    cap_txt = f"{_sub(info['formula'])}, molar mass {info['mass']:.2f} g/mol"
    if names:
        cap_txt += "; functional groups: " + ", ".join(dict.fromkeys(names))
    if lewis:
        cap_txt += f"; {lone_total} lone pair(s)"
        vs = info.get("vsepr")
        if vs:
            cap_txt += (f"; central {vs['atom']}: {vs['bonded']} bonded + {vs['lone']} lone pair(s) = steric number "
                        f"{vs['steric']} → {vs['hyb']}, {vs['shape']}")
    from canvas import wrap
    cv.text((x0 + x1) / 2, y1 - cap + 6, wrap(cap_txt, max(40, int((x1 - x0) / 10))), last, 18, MUTED, "center", "top",
            math=False)
    name = str(v.get("label") or v.get("name") or "")
    if name:
        if re.search(r"\d", name) or name.lower() in ("co", "hcl", "hf", "no"):    # a formula: H₂O, NH₄⁺
            q = sum(a.GetFormalCharge() for a in mol.GetAtoms())
            base = name.rstrip("+-– ") if re.search(r"[A-Z]", name) else info["formula"].rstrip("+-")
            name = _sub(base) + ("" if not q else ("⁺" if q == 1 else "⁻" if q == -1 else
                                                                           f"{abs(q)}{'⁺' if q > 0 else '⁻'}"))
        else:
            name = name.title()
        cv.text((x0 + x1) / 2, y0 + 4, name, step, 26, INK, "center", "top", math=False)
    return last + 1


if "molecule2d" not in visuals.BUILDERS:
    visuals.BUILDERS["molecule2d"] = build_molecule
    for a in ("smiles", "molecule_2d", "rdkit_molecule"):
        visuals.ALIASES.setdefault(a, "molecule2d")
