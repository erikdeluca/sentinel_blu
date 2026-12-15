"""Embed app/assets/food_web.html (the sourced trophic network) in the Italian app: Italian names, controls and side
panel hidden.

The page is used as is: only its node names, band names, tooltip words and styling are rewritten here at load time,
so app/assets/food_web.html stays the single source of the network.
"""
from pathlib import Path
import json
import re

SRC = Path(__file__).resolve().parents[2] / 'app/assets/food_web.html'

NOMI_RETE = {
    'A_LIGHT': 'Luce', 'A_O2': 'Ossigeno', 'A_SAL': 'Salinità', 'A_STRAT': 'Stratificazione', 'A_TEMP': 'Temperatura',
    'A_TURB': 'Torbidità', 'B_DET': 'Detrito organico', 'B_DIN': 'Azoto inorganico', 'B_DOM': 'Sostanza org. disciolta',
    'B_MUC': 'Mucillagini', 'B_NH4': 'Ammonio', 'B_NO3': 'Nitrati', 'B_PO4': 'Fosfati', 'B_SI': 'Silicati',
    'C_BAC': 'Batteri', 'C_CIL': 'Ciliati', 'C_HDINO': 'Dinoflag. eterotrofi', 'C_HNF': 'Nanoflagellati',
    'C_MICZ': 'Microzooplancton', 'C_MICZ_OTHER': 'Altro microzoo.', 'C_NANO': 'Nanofitoplancton', 'C_NOCT': 'Noctiluca',
    'C_PICO': 'Picofitoplancton', 'D_BENTH': 'Piante del fondale', 'D_DIAT': 'Diatomee', 'D_DINO': 'Dinoflagellati',
    'D_MACRO': 'Macroalghe', 'D_PHYTO': 'Fitoplancton', 'D_SEAG': 'Fanerogame', 'E_APP': 'Appendicolarie',
    'E_CHAET': 'Chetognati', 'E_CLAD': 'Cladoceri', 'E_COP': 'Copepodi', 'E_DECL': 'Larve di decapodi',
    'E_ICHT': 'Uova e larve di pesci', 'E_MEROB': 'Meroplancton', 'E_MESOZ': 'Mesozooplancton', 'E_MESOZ_OTHER': 'Altro mesozoo.',
    'E_MOLL': 'Larve di molluschi', 'E_THAL': 'Salpe e dolioli', 'F_AUR': 'Medusa quadrifoglio', 'F_CTEN_OTHER': 'Ctenofori',
    'F_GEL': 'Organismi gelatinosi', 'F_HYD': 'Idromeduse', 'F_MNEM': 'Noce di mare', 'F_RHIZ': 'Polmone di mare',
    'G_BIV': 'Bivalvi', 'G_BIV_OTHER': 'Altri bivalvi', 'G_BIV_SUS': 'Bivalvi filtratori', 'G_CRU': 'Crostacei',
    'G_CRU_DEP': 'Crost. detritivori', 'G_CRU_OTHER': 'Altri crostacei', 'G_CRU_PRED': 'Crost. predatori',
    'G_ECH': 'Echinodermi', 'G_ECH_OTHER': 'Altri echinodermi', 'G_ECH_SUS': 'Echin. filtratori', 'G_MYT': 'Mitili',
    'G_OTHER': 'Altro benthos', 'G_POLY': 'Policheti', 'G_POLY_OTHER': 'Altri policheti', 'G_POLY_PRED': 'Polich. predatori',
    'G_POLY_SDEP': 'Polich. detritivori', 'G_POLY_SSDEP': 'Polich. scavatori', 'G_POLY_SUS': 'Polich. filtratori',
    'H_ANCH': 'Acciuga', 'H_DEM': 'Pesci di fondo', 'H_PRED': 'Pesci predatori', 'H_SARD': 'Sardina',
    'H_SPEL': 'Altri piccoli pelagici', 'H_TURS': 'Tursiope'}

SCRIPT = [  # (English in app/assets/food_web.html, Italian)
    ("['H','Higher consumers'],['G','Benthos'],['F','Gelatinous'],['E','Zooplankton'],['D','Producers'],['C','Microbial'],"
     "['B','Nutrients & organic matter'],['A','Environment']",
     "['H','Pesci e mammiferi'],['G','Fondale'],['F','Meduse'],['E','Zooplancton'],['D','Produttori primari'],['C','Microbi'],"
     "['B','Nutrienti e sostanza organica'],['A','Ambiente']"),
    ("${fin} food sources · ${fout} consumers shown<br><span class=\"sub\">Click for details and sources</span>",
     "${fin} fonti di cibo · ${fout} consumatori<br><span class=\"sub\">Clicca per evidenziare i collegamenti</span>"),
    ("${n.kind==='group'?' · group of '+", "${n.kind==='group'?' · gruppo di '+"),
    ("${esc(TNAME[e.type])} · ${esc(e.status)} · confidence ${esc(e.conf)}",
     "${esc(TNAME[e.type])} · ${esc(({established:'documentato',hypothetical:'ipotetico',candidate:'candidato'})[e.status]||e.status)}"
     " · affidabilità ${esc(({high:'alta',medium:'media',low:'bassa',hypothetical:'ipotetica'})[e.conf]||e.conf)}"),
    ("'<div>No source yet</div>'", "'<div>Fonte non ancora disponibile</div>'"),
    ("'<div>Unweighted: '", "'<div>Senza peso: '"),
    ("' more</div>'", "' altre</div>'"),
]
TNAME = {'predation': 'predazione', 'grazing': 'pascolo', 'filter_feeding': 'filtrazione', 'detritivory': 'detritivoria',
         'cannibalism': 'cannibalismo', 'within_group_feeding': 'alimentazione nel gruppo', 'bacterial_uptake': 'assorbimento batterico',
         'resource_dependency': 'dipende dalla risorsa', 'organic_matter_production': 'produce sostanza organica',
         'decomposition': 'decomposizione', 'nutrient_recycling': 'riciclo dei nutrienti', 'environmental_stress': 'effetto ambientale',
         'seasonal_association': 'associazione stagionale', 'candidate_feeding': 'alimentazione candidata',
         'candidate_detritivory': 'detritivoria candidata'}
ROLE = {'leaf': 'simulato', 'aggregate': 'gruppo (somma dei membri)', 'forcing': 'fattore esterno', 'pool': 'riserva fisica',
        'diagnostic': 'diagnostico'}


TINT = """<script>
(()=>{const V=__V__,E=__E__,lim=__L__;
const mix=(a,b,t)=>'rgb('+a.map((x,i)=>Math.round(x+(b[i]-x)*t)).join(',')+')';
const col=v=>{const t=Math.sign(v)*Math.sqrt(Math.min(1,Math.abs(v)/lim));return t<0?mix([226,232,240],[220,38,38],-t):mix([226,232,240],[22,163,74],t)};
function tint(){
 document.querySelectorAll('#svg g.node').forEach(g=>{const id=g.dataset.id,c=g.querySelector('circle.dot');if(!c)return;
  if(id in V){c.style.fill=col(V[id]);c.style.fillOpacity=1;c.style.stroke='#ffffff';c.style.strokeDasharray='none'}
  else{c.style.fill='#e2e8f0';c.style.fillOpacity=1;c.style.stroke='#cbd5e1';g.style.opacity=.5}});
 document.querySelectorAll('#svg path.edge').forEach(p=>{const e=E[p.dataset.id];
  if(e&&(V[e[0]]??0)<-2&&(V[e[1]]??0)<-2){p.style.stroke='#dc2626';p.style.opacity=.95;p.style.strokeWidth='2.6px'}});}
new MutationObserver(()=>requestAnimationFrame(tint)).observe(document.getElementById('svg'),{childList:true});tint();})();
</script></body>"""


def html(dark, bg, card, values=None):
    """values: optional node id -> change in points; nodes are then coloured red (loss) to green (gain), grey if not simulated."""
    s = SRC.read_text(encoding='utf-8')
    m = re.search(r'(<script type="application/json" id="data">)(.*?)(</script>)', s, re.S)
    data = json.loads(m.group(2))
    # Drop points with no drawn link to any other point (candidate links are hidden, self-loops do not count).
    linked = {x for e in data['edges'] if e['status'] != 'candidate' and e['s'] != e['t'] for x in (e['s'], e['t'])}
    data['nodes'] = [n for n in data['nodes'] if n['id'] in linked]
    keep = {n['id'] for n in data['nodes']}
    data['edges'] = [e for e in data['edges'] if e['s'] in keep and e['t'] in keep]
    for n in data['nodes']:
        if n.get('parent') and n['parent'] not in keep:
            n['parent'] = None
        it = NOMI_RETE.get(n['id'])
        if it:
            n['short'] = n['label'] = it
            if values and n['id'] in values:
                n['label'] = f"{it}: {values[n['id']]:+.0f} punti".replace('-', '−')
    s = s[:m.start(2)] + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') + s[m.end(2):]
    for en, it in SCRIPT:
        if en in s:
            s = s.replace(en, it, 1)
    s = re.sub(r'const TNAME=\{.*?\};', 'const TNAME=' + json.dumps(TNAME, ensure_ascii=False) + ';', s, count=1, flags=re.S)
    s = re.sub(r'const ROLE=\{.*?\};', 'const ROLE=' + json.dumps(ROLE, ensure_ascii=False) + ';', s, count=1, flags=re.S)
    s = re.sub(r'<link[^>]*fonts\.g[^>]*>', '', s)  # offline-friendly: system font
    s = s.replace('<html lang="en">', f'<html lang="it" data-theme="{"dark" if dark else "light"}">', 1)
    css = (f"<style>header,#ctl-net,#ctl-hist,#panel,#caveat,#tbl,footer{{display:none!important}}"
           f".wrap{{grid-template-columns:minmax(0,1fr)!important;padding:0!important}}main{{max-width:none;padding:0}}"
           f":root{{--bg:{bg};--panel:{card}}}body{{background:transparent;font-family:system-ui,'Segoe UI',sans-serif}}"
           f".stage{{border-radius:14px}}.nlab{{font-size:11px}}</style></head>")
    s = s.replace('</head>', css, 1)
    if values:
        v = {k: round(float(x), 1) for k, x in values.items() if k in keep}
        edges = {e['id']: [e['s'], e['t']] for e in data['edges']}
        lim = max([5.0] + [abs(x) for x in v.values()])
        tint = TINT.replace('__V__', json.dumps(v)).replace('__E__', json.dumps(edges)).replace('__L__', str(lim))
        i = s.rindex('</body>')
        s = s[:i] + tint + s[i + len('</body>'):]
    return s
