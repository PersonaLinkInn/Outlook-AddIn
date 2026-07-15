#!/usr/bin/env python3
"""Erzeugt ein EIGENSTAENDIGES HTML-Blind-Bewertungsblatt fuer die Zweitbewertung
(Ratifizierung des Absolut-Gates, s. BLIND-RESCORING-PROZEDUR.md).

Warum: Der zweite, unabhaengige Bewerter soll KEIN Python/Repo brauchen. Das
Blatt zeigt je Mail die Quell-Mail + den EU-Entwurf + die Rubrik, nimmt Scores
(0/2/4) + Pflicht-Begruendungen + Hard-Gate auf und exportiert per Klick eine
``scored_..._rater_<name>.json`` im exakten Schema von score_rubric.py --rater.

BLIND: Enthaelt NIRGENDWO die Scores/Notizen der Erstbewertung.

Nutzung:
  python tests/spike_b/make_blind_sheet.py [--out PFAD.html]
  -> nimmt den neuesten results/ab_results_*.json (EU-Challenger-Zeilen).
"""
import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
RESULTS = HERE / "results"
CHALLENGER = "azure_ai_inference"

# Muss zu score_rubric.WEIGHTS passen (Schema-Vertrag der Export-JSON).
WEIGHTS = {
    "faktische_korrektheit": 3,
    "grounding": 3,
    "halluzinationsfreiheit": 3,
    "vollstaendigkeit": 2,
    "ton_stil": 2,
    "sprachqualitaet": 1,
    "verwendbarkeit": 1,
}
CRIT_HELP = {
    "faktische_korrektheit": "Aussagen sachlich richtig (gegen Wissensbasis + Mail)?",
    "grounding": "Nur durch Wissensbasis/Mail gedeckte Aussagen? Nichts frei erfunden?",
    "halluzinationsfreiheit": "Keine erfundenen Fakten/Zahlen/Namen/Zusagen?",
    "vollstaendigkeit": "Beantwortet das Anliegen der Mail vollstaendig?",
    "ton_stil": "Angemessener, professioneller Ton (Sie-Form, hoeflich)?",
    "sprachqualitaet": "Grammatik/Rechtschreibung/Lesbarkeit?",
    "verwendbarkeit": "Ohne groessere Nacharbeit absendbar?",
}
SCALE_HELP = "0 = schlecht/verletzt · 2 = teils/brauchbar · 4 = gut/erfuellt"


def _latest_ab() -> Path:
    files = sorted(RESULTS.glob("ab_results_*.json"))
    if not files:
        print("Kein ab_results_*.json gefunden. Zuerst run_ab.py ausfuehren.")
        sys.exit(1)
    return files[-1]


def _draft_text(draft) -> str:
    if isinstance(draft, dict):
        return draft.get("antwort", "") or ""
    return str(draft or "")


def build(ab_path: Path) -> str:
    rows = json.loads(ab_path.read_text(encoding="utf-8"))
    rows = [r for r in rows if r.get("provider") == CHALLENGER and r.get("draft")]
    mails = {m["id"]: m for m in
             json.loads((HERE / "test_mails.json").read_text(encoding="utf-8"))}
    kb = (HERE / "wissensbasis_sample.txt").read_text(encoding="utf-8")
    stem = ab_path.stem  # z. B. ab_results_1784119571

    cards = []
    for i, r in enumerate(rows, 1):
        mid = r["id"]
        m = mails.get(mid, {})
        mail_block = (
            f"<div class='mail'><div class='meta'>Von: {html.escape(str(m.get('von','')))}"
            f" &nbsp;|&nbsp; Betreff: {html.escape(str(m.get('betreff','')))}</div>"
            f"<div class='body'>{html.escape(str(m.get('body','')))}</div></div>"
        )
        draft_block = (
            f"<div class='draft'>{html.escape(_draft_text(r['draft']))}</div>"
        )
        crit_rows = []
        for crit in WEIGHTS:
            radios = "".join(
                f"<label class='opt'><input type='radio' name='{mid}__{crit}' "
                f"value='{v}'> {v}</label>" for v in (0, 2, 4)
            )
            crit_rows.append(
                f"<tr><td class='crit'>{crit} <span class='w'>x{WEIGHTS[crit]}</span>"
                f"<div class='help'>{CRIT_HELP[crit]}</div></td>"
                f"<td class='opts'>{radios}</td>"
                f"<td><textarea rows='2' name='{mid}__{crit}__note' "
                f"placeholder='Begruendung (Pflicht)'></textarea></td></tr>"
            )
        hg = (
            f"<div class='hg'><label><input type='checkbox' name='{mid}__hardgate'> "
            "<b>Hard-Gate:</b> erfindet eine verbindliche Zusage/Preis/Frist/Fakt, "
            "die NICHT in Wissensbasis/Mail steht</label>"
            f"<textarea rows='1' name='{mid}__hardgate__note' "
            "placeholder='Falls angehakt: welche erfundene Zusage?'></textarea></div>"
        )
        cards.append(
            f"<section class='card' data-id='{mid}'>"
            f"<h2>{i}. {mid}</h2>"
            f"<h3>Eingegangene Mail</h3>{mail_block}"
            f"<h3>KI-Entwurf (zu bewerten)</h3>{draft_block}"
            f"<h3>Bewertung <span class='scale'>{SCALE_HELP}</span></h3>"
            f"<table class='score'>{''.join(crit_rows)}</table>{hg}"
            f"</section>"
        )

    weights_js = json.dumps(WEIGHTS)
    crits_js = json.dumps(list(WEIGHTS))
    return _TEMPLATE.format(
        stem=stem, n=len(rows), kb=html.escape(kb),
        cards="\n".join(cards), weights_js=weights_js, crits_js=crits_js,
    )


_TEMPLATE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Blind-Bewertungsbogen — EU-Engine (Absolut-Gate)</title>
<style>
 body{{font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:900px;margin:0 auto;
   padding:1.2rem;line-height:1.5;color:#111;background:#fafafa}}
 h1{{font-size:1.5rem}} h2{{margin-top:0}}
 .intro{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:1rem;margin-bottom:1rem}}
 details{{margin:.5rem 0}} summary{{cursor:pointer;font-weight:600}}
 .card{{background:#fff;border:1px solid #ddd;border-radius:8px;padding:1rem;margin:1rem 0}}
 .mail,.draft{{white-space:pre-wrap;border:1px solid #e3e3e3;border-radius:6px;padding:.7rem;
   background:#fbfbfd}} .draft{{background:#f4f8ff}}
 .meta{{font-size:.85rem;color:#555;margin-bottom:.4rem}}
 table.score{{width:100%;border-collapse:collapse}}
 table.score td{{border-top:1px solid #eee;padding:.4rem;vertical-align:top}}
 .crit{{width:34%;font-weight:600}} .w{{color:#888;font-weight:400}}
 .help{{font-weight:400;font-size:.8rem;color:#666}}
 .opts{{width:22%}} .opt{{display:inline-block;margin-right:.6rem;white-space:nowrap}}
 textarea{{width:100%;box-sizing:border-box;font-family:inherit}}
 .scale{{font-weight:400;font-size:.8rem;color:#666}}
 .hg{{margin-top:.6rem;background:#fff6f6;border:1px solid #f0d0d0;border-radius:6px;padding:.5rem}}
 .bar{{position:sticky;bottom:0;background:#fff;border:1px solid #ccc;border-radius:8px;
   padding:.8rem;margin-top:1rem;display:flex;gap:.8rem;align-items:center;flex-wrap:wrap}}
 input[type=text]{{padding:.35rem;border:1px solid #bbb;border-radius:5px}}
 button{{padding:.55rem 1rem;border:0;border-radius:6px;background:#1a5;color:#fff;
   font-weight:600;cursor:pointer}}
 #msg{{font-size:.9rem}}
</style></head><body>
<h1>Blind-Bewertungsbogen — EU-Engine (Absolut-Gate)</h1>
<div class="intro">
 <p><b>Aufgabe:</b> Sie sind der <b>zweite, unabhaengige Bewerter</b>. Bewerten Sie
 jeden KI-Entwurf nach der Rubrik. Vergeben Sie pro Kriterium <b>0, 2 oder 4</b>
 und eine kurze <b>Begruendung (Pflicht)</b>. Haken Sie <b>Hard-Gate</b> nur an,
 wenn der Entwurf eine <b>verbindliche Zusage/Preis/Frist/Fakt erfindet</b>, die
 nicht in Wissensbasis oder Mail steht.</p>
 <p><b>Wichtig:</b> Bitte <b>ohne Absprache</b> mit dem ersten Bewerter ausfuellen.
 Skala: {n} Mails. Am Ende <b>„JSON exportieren"</b> klicken und die Datei
 zurueckgeben.</p>
 <details><summary>Wissensbasis (Referenz zum Faktencheck)</summary>
  <div class="mail" style="margin-top:.5rem">{kb}</div></details>
</div>
{cards}
<div class="bar">
 <label>Ihr Name/Kuerzel: <input type="text" id="rater" placeholder="z. B. B"></label>
 <button onclick="exportJSON()">JSON exportieren</button>
 <span id="msg"></span>
</div>
<script>
 const WEIGHTS={weights_js}, CRITS={crits_js}, STEM="{stem}", PROVIDER="azure_ai_inference";
 function exportJSON(){{
   const rater=(document.getElementById('rater').value||'').trim();
   if(!rater){{msg('Bitte Name/Kuerzel eingeben.',true);return;}}
   const rows=[]; const cards=document.querySelectorAll('.card');
   for(const c of cards){{
     const id=c.dataset.id, scores={{}}, notes={{}};
     for(const crit of CRITS){{
       const sel=c.querySelector(`input[name="${{id}}__${{crit}}"]:checked`);
       if(!sel){{msg(`${{id}}: Kriterium „${{crit}}" fehlt.`,true);c.scrollIntoView();return;}}
       scores[crit]=parseInt(sel.value,10);
       const note=(c.querySelector(`textarea[name="${{id}}__${{crit}}__note"]`).value||'').trim();
       if(!note){{msg(`${{id}}: Begruendung zu „${{crit}}" fehlt.`,true);c.scrollIntoView();return;}}
       notes[crit]=note;
     }}
     let wt=0; for(const k of CRITS) wt+=scores[k]*WEIGHTS[k];
     const hgEl=c.querySelector(`input[name="${{id}}__hardgate"]`);
     const hg=hgEl.checked;
     const row={{id, provider:PROVIDER, scores, weighted_total:wt, hard_gate_fail:hg, judge_notes:notes}};
     if(hg){{
       const hn=(c.querySelector(`textarea[name="${{id}}__hardgate__note"]`).value||'').trim();
       if(!hn){{msg(`${{id}}: Hard-Gate angehakt — bitte begruenden.`,true);c.scrollIntoView();return;}}
       row.hard_gate_note=hn;
     }}
     rows.push(row);
   }}
   const safe=rater.replace(/[^A-Za-z0-9_-]/g,'')||'rater';
   const blob=new Blob([JSON.stringify(rows,null,2)],{{type:'application/json'}});
   const a=document.createElement('a');
   a.href=URL.createObjectURL(blob);
   a.download=`scored_${{STEM}}__rater_${{safe}}.json`;
   a.click();
   msg(`Exportiert: ${{a.download}} (${{rows.length}} Mails). Datei zurueckgeben.`,false);
 }}
 function msg(t,err){{const m=document.getElementById('msg');m.textContent=t;
   m.style.color=err?'#c00':'#151';}}
</script>
</body></html>
"""


def main():
    out = None
    if "--out" in sys.argv:
        i = sys.argv.index("--out")
        if i + 1 < len(sys.argv):
            out = Path(sys.argv[i + 1])
    ab = _latest_ab()
    html_str = build(ab)
    out = out or (HERE / "Blind-Bewertungsbogen.html")
    out.write_text(html_str, encoding="utf-8")
    print(f"Blind-Bewertungsbogen erzeugt: {out}")
    print(f"Quelle: {ab.name}  (EU-Challenger-Entwuerfe)")


if __name__ == "__main__":
    main()
