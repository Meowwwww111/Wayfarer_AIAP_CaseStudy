"""Rebuild local draft artifacts. Requires python-docx, python-pptx and cairosvg."""
from pathlib import Path
import json, re, html
from docx import Document
from docx.shared import Inches as DI, Pt as DP, RGBColor as DC
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
import cairosvg
ROOT=Path(__file__).resolve().parents[1]

def diagram(name,title,nodes,edges,boundary):
 parts=['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900">', '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#92a8b7"/></marker></defs>', '<rect width="1600" height="900" fill="#14171b"/>',f'<text x="45" y="55" fill="#ffde59" font-family="sans-serif" font-size="30">{html.escape(title)}</text>', '<text x="45" y="90" fill="#b1bdc9" font-family="sans-serif" font-size="18">Draft • 19 Nov 2026 • Local PoC; real-data region and retention unqualified</text>']
 x,y,w,h,label=boundary
 parts += [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="none" stroke="#3dadc8" stroke-dasharray="9 6"/>',f'<text x="{x+15}" y="{y+28}" fill="#3dadc8" font-family="sans-serif" font-size="18">{label}</text>']
 for points,label,lx,ly in edges:
  parts += [f'<polyline points="{points}" fill="none" stroke="#92a8b7" stroke-width="2" marker-end="url(#arrow)"/>',f'<text x="{lx}" y="{ly}" fill="#d8dee6" font-family="sans-serif" font-size="16">{html.escape(label)}</text>']
 for x,y,w,h,lines,kind in nodes:
  fill='#27333b' if kind=='external' else '#20282e'
  parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{25 if kind=="store" else 8}" fill="{fill}" stroke="{"#ffde59" if kind=="human" else "#3dadc8"}" stroke-width="2"/>')
  if kind=='human':
   parts.append(f'<circle cx="{x+25}" cy="{y+27}" r="9" fill="none" stroke="#ffde59" stroke-width="2"/><path d="M{x+25},{y+36}v22 m-12,-13 h24" fill="none" stroke="#ffde59" stroke-width="2"/>')
  if kind=='store': parts.append(f'<ellipse cx="{x+w/2}" cy="{y+12}" rx="{w/2-3}" ry="10" fill="none" stroke="#3dadc8"/>')
  for i,line in enumerate(lines):
   parts.append(f'<text x="{x+18+(30 if kind=="human" else 0)}" y="{y+35+i*27}" fill="{"#ffffff" if i==0 else "#b9c6d1"}" font-family="sans-serif" font-size="{21 if i==0 else 17}">{html.escape(line)}</text>')
 parts.append('<text x="45" y="850" fill="#b1bdc9" font-family="sans-serif" font-size="17">Key: person icon = human • rounded store = persistence • dashed boundary = local scope • arrows = labeled data/actions</text></svg>')
 path=ROOT/'design/diagrams'/f'{name}.svg'; path.write_text('\n'.join(parts)); cairosvg.svg2png(url=str(path),write_to=str(path.with_suffix('.png')))

diagram('context','Wayfarer S2 Workflow — system context',[
(60,220,280,110,['Finance officer','Reviews and approves'],'human'),
(60,550,280,110,['AI Engineer','Maintains and evaluates'],'human'),
(570,350,430,140,['S2 Workflow application','Evidence, exact entitlement,','consent and audit'],'local'),
(1190,160,340,100,['Source systems','Drive/email; policy and HR'],'external'),
(1190,390,340,110,['Configured model provider','Candidate extraction only'],'external'),
(1190,620,340,110,['Accounting / operator','Imports and releases payment'],'external')],
[('340,275 460,275 460,390 570,390','1 Review / personal consent',350,250),('340,605 480,605 480,465 570,465','Maintenance / evaluation',350,635),('1190,210 1080,210 1080,380 1000,380','Permitted inputs',1000,185),('1000,415 1190,415','2 Permitted evidence',1005,400),('1190,465 1000,465','3 Candidate facts',1010,495),('1000,475 1090,475 1090,675 1190,675','4 Approved workbook',900,710)],(530,280,510,280,'Local PoC boundary'))
diagram('container','Wayfarer S2 Workflow — container view',[
(45,165,255,100,['Finance officer','Personal approval'],'human'),
(370,170,285,105,['React browser UI','Queue + original PDFs'],'local'),
(370,380,285,125,['Python application','Validation, roles, consent','Workbook / recovery'],'local'),
(810,380,285,125,['SQLite + file storage','Revisions, audit, PDFs','Approved export artifacts'],'store'),
(370,615,285,125,['Python processing CLI','Intake / evidence / rules','Fixed extraction pipeline'],'local'),
(45,615,260,125,['Approved source inputs','Drive/email / local pack','Policy and reference data'],'external'),
(1220,615,330,125,['Configured Azure API','Candidate extraction','No payment authority'],'external'),
(1220,170,330,125,['Accounting / operator','Import and release','Separate external evidence'],'external'),
(810,170,285,105,['Offline evaluator','Frozen outputs + labels','Independent scoring'],'local')],
[('300,215 370,215','1 Review / consent',200,150),('510,275 510,380','2 Authorized requests',525,325),('655,420 810,420','3 Write revisions',663,402),('810,470 655,470','Read current state',660,495),('305,670 370,670','Read',312,650),('510,615 510,505','4 Validated candidates',520,560),('655,655 1220,655','5 Permitted passages; bounded calls / usage logged',700,635),('1220,715 655,715','6 Candidate facts; schema + evidence checked before admission',685,760),('655,385 720,385 720,310 1380,310 1380,295','7 Consent-gated workbook; Accounting import/release is separate',745,340),('655,625 760,625 760,220 810,220','Frozen outputs to scoring',775,580)],(345,125,780,685,'Local application and offline tools • no production region approval'))

# Overview is a comparison map, not a claim that the systems are integrated.
diagram('systems-overview','Wayfarer — three submitted systems, two source directories',[
(80,210,435,160,['S1 Agent | Agent contributor','Agent-part / llm_comparison','Model chooses permitted tools','Python validates and calculates'],'local'),
(580,210,435,160,['S2 Workflow | Workflow contributor','Workflow-part','Programmed processing + review','Consent, export and recovery'],'local'),
(1080,210,435,160,['S3 Baseline | Baseline contributor','Agent-part / Wayfarer_baseline','Deterministic readers and rules','No model calls'],'local'),
(340,570,900,150,['Shared evaluation task (planned matched comparison)','Permitted cases + policy + independent expected outcomes','Amount / evidence quality, referrals, latency, calls and human effort','Score S2-only application controls separately'],'local')],
[('295,370 295,485 500,485 500,570','S1 frozen outputs',315,465),
 ('795,370 795,570','S2 frozen outputs',815,485),
 ('1295,370 1295,485 1100,485 1100,570','S3 frozen outputs',1120,465)],
(50,140,1490,650,'Comparison boundary: alternatives, not connected runtime services'))

def clean(s): return re.sub(r'\*\*|`','',s)
def append_md(doc,path):
 lines=path.read_text().splitlines(); i=0
 while i<len(lines):
  line=lines[i]
  if line.startswith('|'):
   rows=[]
   while i<len(lines) and lines[i].startswith('|'):
    row=[clean(c.strip()) for c in lines[i].strip('|').split('|')]
    if not all(re.match(r'^:?-+:?$',c) for c in row): rows.append(row)
    i+=1
   table=doc.add_table(rows=1,cols=len(rows[0])); table.style='Light Shading Accent 1'
   for j,c in enumerate(rows[0]): table.rows[0].cells[j].text=c
   for row in rows[1:]:
    cells=table.add_row().cells
    for j,c in enumerate(row): cells[j].text=c
   continue
  if line.startswith('# '): doc.add_heading(line[2:],0)
  elif line.startswith('## '): doc.add_heading(line[3:],1)
  elif line.startswith('- '): doc.add_paragraph(clean(line[2:]),style='List Bullet')
  elif line.strip(): doc.add_paragraph(clean(line))
  i+=1

doc=Document(); sec=doc.sections[0]; sec.top_margin=DI(.7); sec.bottom_margin=DI(.7)
style=doc.styles['Normal']; style.font.name='Calibri'; style.font.size=DP(10)
style.paragraph_format.space_after=DP(6)
for name in ['Title','Heading 1','Heading 2']: doc.styles[name].font.color.rgb=DC.from_string('247C90')
sec.header.paragraphs[0].text='WAYFARER  /  PROJECT CASE  /  DRAFT FOR REVIEW'
sec.footer.paragraphs[0].text='19 November 2026 • Proposed criteria and owners require confirmation'
append_md(doc,ROOT/'scope/project-case.md'); doc.add_page_break(); append_md(doc,ROOT/'scope/evidence-log.md')
doc.save(ROOT/'scope/wayfarer-project-case-draft.docx')

prs=Presentation(); prs.slide_width=Inches(13.333); prs.slide_height=Inches(7.5)
BG='14171B'; TEXT='D8DEE6'; YELLOW='FFDE59'; TEAL='3DADC8'
def box(slide,x,y,w,h,text,size,color=TEXT,bold=False):
 sh=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h)); tf=sh.text_frame; tf.word_wrap=True; tf.margin_left=0; tf.margin_right=0; tf.margin_top=0; tf.margin_bottom=0
 for idx,line in enumerate(text.split('\n')):
  p=tf.paragraphs[0] if idx==0 else tf.add_paragraph(); p.text=line; p.space_before=Pt(0); p.space_after=Pt(0); p.line_spacing=1.1; p.font.name='Aptos'; p.font.size=Pt(size); p.font.bold=bold; p.font.color.rgb=RGBColor.from_string(color)
 return sh
slides=json.loads((ROOT/'deck/slides.json').read_text())
# Keep the readable narration synchronized with the PowerPoint source.
slide_markdown = '# Wayfarer — 10-slide draft\n\n19 November 2026. Three submitted systems; import the PowerPoint into Google Slides.\n\n'
slide_markdown += '\n\n---\n\n'.join(
    f"## {i}. {d['title'].replace(chr(10), ' — ')}\n\n" +
    '\n'.join('- ' + bullet for bullet in d['bullets']) +
    '\n\n**Speaker notes:** ' + d['notes']
    for i, d in enumerate(slides, 1))
(ROOT/'deck/wayfarer-10-slides.md').write_text(slide_markdown + '\n')

for i,d in enumerate(slides,1):
 slide=prs.slides.add_slide(prs.slide_layouts[6]); slide.background.fill.solid(); slide.background.fill.fore_color.rgb=RGBColor.from_string(BG)
 shape=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(.55),Inches(.5),Inches(.55),Inches(.055)); shape.fill.solid(); shape.fill.fore_color.rgb=RGBColor.from_string(YELLOW); shape.line.fill.background()
 box(slide,.55,.72,12,.3,d['kicker'],12,TEAL,True)
 box(slide,.55,1.13,12.1,1.35 if i==1 else .85,d['title'],40 if i==1 else 32,TEXT,True)
 if i==6:
  slide.shapes.add_picture(str(ROOT/'design/diagrams/container.png'),Inches(.55),Inches(2.0),width=Inches(12.15),height=Inches(4.7))
 else:
  start=2.9 if i==1 else 2.35
  step=.76 if len(d['bullets'])==5 else .9
  for j,bullet in enumerate(d['bullets']):
   box(slide,.6,start+j*step,.22,.4,'•',20,YELLOW)
   box(slide,.98,start+j*step,11.65,step-.05,bullet,20 if len(d['bullets'])==5 else 23)
 box(slide,.55,7.02,11.5,.25,'WAYFARER  •  DRAFT 19 NOV 2026  •  Sources and caveats in speaker notes / scope evidence log',10,'9EACB9')
 box(slide,12.25,6.97,.5,.35,f'{i:02}',16,TEAL)
 slide.notes_slide.notes_text_frame.text=d['notes']
prs.save(ROOT/'deck/wayfarer-10-slides-draft.pptx')
validation_doc = Document()
validation_doc.styles['Normal'].font.name = 'Calibri'
validation_doc.styles['Normal'].font.size = DP(11)
validation_doc.sections[0].header.paragraphs[0].text = 'WAYFARER TEAM / SCOPING SKILL VALIDATION'
validation_doc.sections[0].footer.paragraphs[0].text = 'Brightwater is a separate practice case, not the team implementation project.'
append_md(validation_doc, ROOT/'skill/validation/brightwater-walkthrough.md')
validation_doc.save(ROOT/'skill/validation/brightwater-skill-test-draft.docx')
print('Built Word scope, cross-case skill-test Word report, 10-slide PowerPoint and architecture diagrams.')
