"""Generate the IEEE paper and repository report without starting the application.
Run with Python 3.12 and python-docx, reportlab, pillow, pypdf installed.
Source inspection uses AST; algorithm checks execute unchanged function/class bodies
on synthetic objects, without importing application/database/provider dependencies.
"""
from pathlib import Path
import ast, asyncio, math, heapq, json, hashlib, subprocess, re, sys, typing
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass, asdict
from types import SimpleNamespace
from copy import deepcopy
from xml.sax.saxutils import escape
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, Preformatted, CondPageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/tera_documents'; OUT.mkdir(parents=True,exist_ok=True)
BASE=Path('/Users/rahul/Documents/ssc_cgl_mains')
TEMPLATE=BASE/'Transactions-template-and-instructions-on-how-to-create-your-article-formatted (4) 2.docx'
TITLE='TERA OPTIMA: A Mathematical Optimization Framework for Emergency Ambulance Dispatch and Hospital Resource Allocation'
AUTHORS=[('Beesabattini Chakradhar','25006'),('Lingareddy Prasanth Reddy','25024'),('Reddygari Sai Manideep Reddy','25052'),('G Durgeswan','25057')]
AFFILIATION='Amrita Vishwa Vidyapeetham, Bengaluru Campus, School of Engineering'

def inventory():
    tables=[]; routes=[]; modules=[]
    for p in sorted((ROOT/'backend/app').rglob('*.py')):
        text=p.read_text(); tree=ast.parse(text); rel=str(p.relative_to(ROOT))
        modules.append({'file':rel,'lines':len(text.splitlines()),'functions':[n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]})
        prefix=''
        for n in tree.body:
            if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=='APIRouter':
                prefix=next((ast.literal_eval(k.value) for k in n.value.keywords if k.arg=='prefix'),'')
            if isinstance(n,ast.ClassDef):
                name=next((ast.literal_eval(a.value) for a in n.body if isinstance(a,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='__tablename__' for t in a.targets)),None)
                if name and p.name == "models.py":
                    cols=[]
                    if any(ast.unparse(b)=='Identity' for b in n.bases):
                        cols=[{'name':'id','type':'String(36)','flags':'PK; Python uid default'}, {'name':'created_at','type':'DateTime(timezone=True)','flags':'Python now default'}]
                    for a in n.body:
                        if isinstance(a,ast.AnnAssign) and isinstance(a.value,ast.Call) and ast.unparse(a.value.func)=='mapped_column':
                            args=a.value.args; kws=a.value.keywords
                            cols.append({'name':a.target.id,'type':ast.unparse(args[0]) if args and not (isinstance(args[0],ast.Call) and ast.unparse(args[0].func)=='ForeignKey') else ast.unparse(a.annotation).replace('Mapped[','').rstrip(']'), 'flags':'; '.join([ast.unparse(x) for x in args if isinstance(x,ast.Call) and ast.unparse(x.func)=='ForeignKey']+[k.arg+'='+ast.unparse(k.value) for k in kws if k.arg not in ('default','server_default','onupdate')])})
                    constraints=[ast.unparse(a.value) for a in n.body if isinstance(a,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='__table_args__' for t in a.targets)]
                    tables.append({'name':name,'class':n.name,'file':rel,'line':n.lineno,'columns':cols,'constraints':constraints})
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                for d in n.decorator_list:
                    if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr in ('get','post','put','patch','delete','websocket') and d.args and isinstance(d.args[0],ast.Constant):
                        path=d.args[0].value
                        roles=[]
                        for sub in ast.walk(n.args):
                            if isinstance(sub,ast.Call) and ast.unparse(sub.func)=='roles':roles.append(', '.join(ast.unparse(a) for a in sub.args))
                        routes.append({'method':d.func.attr.upper(),'path':path if d.func.value.id=='app' else '/api/v1'+prefix+path,'function':n.name,'source':rel+':'+str(n.lineno),'access':'; '.join(roles) or 'See dependency/body checks','router':d.func.value.id})
    result={'tables':tables,'routes':routes,'modules':modules,'revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
    (OUT/'repository_inventory.json').write_text(json.dumps(result,indent=2))
    return result

def execute_source_checks():
    ns={'__name__':'tera_isolated_algorithm_check','__builtins__':__builtins__, 'math':math,'heapq':heapq,'datetime':datetime,'timezone':timezone,'dataclass':dataclass,'asdict':asdict,'Incident':SimpleNamespace,'Ambulance':SimpleNamespace,'Mission':SimpleNamespace,'RoutingService':object,'RouteResult':object}
    ns.update(vars(typing))
    def load(file,names):
        path=ROOT/file; tree=ast.parse(path.read_text()); nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name in names or isinstance(n,(ast.Assign,ast.AnnAssign)) and any(isinstance(x,ast.Name) and x.id in names for x in ([n.target] if isinstance(n,ast.AnnAssign) else n.targets))]
        assert len(nodes)==len(names),(file,names)
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),ns)
    load('backend/app/optimization/priority.py', ['PriorityWeights','SEVERITY_SCALE','URGENCY_SCALE','calculate_severity_score','calculate_waiting_time_score','calculate_patient_count_score','calculate_resource_urgency_score','calculate_incident_priority'])
    load('backend/app/optimization/dijkstra.py',['haversine_distance_meters','RoadEdge','RoadGraph','build_demonstration_road_graph'])
    load('backend/app/optimization/allocation.py',['calculate_travel_estimate','compute_assignment_cost','allocate_ambulances_to_incidents'])
    fixed=datetime(2026,11,19,6,0,tzinfo=timezone.utc)
    def inc(i,**kw):
        d=dict(id=i,case_id=i,priority='critical',category='cardiac',casualties_count=2,created_at=fixed-timedelta(minutes=10),latitude=13.6495,longitude=79.4085);d.update(kw);return SimpleNamespace(**d)
    def amb(i,**kw):
        d=dict(id=i,registration=i,active=True,current_latitude=13.642,current_longitude=79.413,patient_capacity=2,equipment_level='ALS',vehicle_type='Advanced Life Support (ALS)',driver_name='',driver_phone='');d.update(kw);return SimpleNamespace(**d)
    priority=ns['calculate_incident_priority'](inc('P'),now_dt=fixed)
    assert priority['priority_score']==77.5
    g=ns['RoadGraph']()
    for n,lat in zip('ABCD',[13.6288,13.6335,13.642,13.6495]):g.add_node(n,lat,79.4192)
    for u,v,d in [('A','B',1000),('B','D',2000),('A','C',800),('C','D',900)]:g.add_edge(u,v,distance_meters=d,speed_kmh=40)
    path=g.dijkstra('A','D',weight_metric='distance');assert path['path']==['A','C','D'] and path['distance_meters']==1700
    cap=asyncio.run(ns['allocate_ambulances_to_incidents']([inc('M',casualties_count=3),inc('L',priority='medium',category='medical_emergency',casualties_count=1)],[amb('A1'),amb('A2'),amb('A3',patient_capacity=1,vehicle_type='Basic Life Support (BLS)')],now_dt=fixed))
    assert len({a['ambulance_id'] for a in cap['assignments']})==len(cap['assignments'])
    assert cap['allocated_patients']==4
    shortage=asyncio.run(ns['allocate_ambulances_to_incidents']([inc('S',casualties_count=3)],[amb('A1')],now_dt=fixed))
    mismatch=asyncio.run(ns['allocate_ambulances_to_incidents']([inc('C',casualties_count=1)],[amb('B',patient_capacity=1,vehicle_type='Basic Life Support (BLS)')],now_dt=fixed))
    assert shortage['unallocated'][0]['unserved_patients']==1
    assert mismatch['assignments'][0]['ambulance_id']=='B'
    # Exhaustive arithmetic for the guide's two-by-two worked scenario.
    worked=[{'assignment':'A1-I1; A2-I2','times':[5,4],'weighted':3*5+4},{'assignment':'A2-I1; A1-I2','times':[7,8],'weighted':3*7+8}]
    assert [w['weighted'] for w in worked]==[19,29]
    # A separate contention counterexample to priority-first sequential choice.
    contention={'times':[[5,6],[6,20]],'priority':[3,1],'greedy':3*5+20,'joint':3*6+6}
    assert contention['greedy']==35 and contention['joint']==24
    result={'execution':'Unchanged AST-extracted source function/class bodies on SimpleNamespace synthetic fixtures; no application imports or database.','python':sys.version,'fixed_time':fixed.isoformat(),'priority_score':priority['priority_score'],'dijkstra':path,'capacity_check':cap,'shortage_check':shortage,'capability_counterexample':mismatch,'worked':worked,'contention':contention,'checks_passed':7}
    (OUT/'controlled_checks.json').write_text(json.dumps(result,indent=2))
    return result

def el(tag,**attrs):
    e=OxmlElement(tag)
    for k,v in attrs.items():e.set(qn('w:'+k),str(v))
    return e

def configure_style(s,size=10,bold=False,italic=False):
    s.font.name='Times New Roman';s.font.size=Pt(size);s.font.bold=bold;s.font.italic=italic;s.font.color.rgb=RGBColor(0,0,0)
    s.element.get_or_add_rPr().append(el('w:rFonts',ascii='Times New Roman',hAnsi='Times New Roman',eastAsia='Times New Roman'))
    pf=s.paragraph_format;pf.space_before=Pt(0);pf.space_after=Pt(0);pf.line_spacing=1.0

def make_paper(content):
    # Work from the retained template and preserve its style/theme/numbering package.
    d=Document(TEMPLATE)
    defaults=d.styles.element.find(qn('w:docDefaults'))
    if defaults is not None:
        for size in defaults.iter(qn('w:sz')):size.set(qn('w:val'),'20')
    body=d._element.body
    sects=[deepcopy(s._sectPr) for s in d.sections]
    for node in list(body):body.remove(node)
    body.append(sects[-1])
    for s in d.styles:
        if s.type==1:
            s.font.color.rgb=RGBColor(0,0,0)
    from docx.enum.style import WD_STYLE_TYPE
    if 'Caption' not in d.styles:d.styles.add_style('Caption',WD_STYLE_TYPE.PARAGRAPH)
    for name,size,bold,italic in [('Normal',10,False,False),('Text',10,False,False),('Title',24,False,False),('Authors',10,False,False),('Abstract',9,True,False),('References',8,False,False),('Equation',10,False,False),('Heading 1',10,False,False),('Heading 2',10,False,True),('Caption',8,False,False)]:configure_style(d.styles[name],size,bold,italic)
    d.styles['Text'].paragraph_format.first_line_indent=Inches(.14)
    for name in ['Heading 1','Heading 2','Caption']:
        d.styles[name].paragraph_format.keep_with_next=True
        d.styles[name].paragraph_format.space_before=Pt(7 if name=='Heading 1' else 5)
        d.styles[name].paragraph_format.space_after=Pt(3)
    d.styles['Heading 1'].paragraph_format.alignment=WD_ALIGN_PARAGRAPH.CENTER
    num=el('w:numPr');num.append(el('w:numId',val=0));d.styles['References'].element.get_or_add_pPr().append(num)
    d.styles['References'].paragraph_format.keep_together=True
    d.styles['References'].paragraph_format.left_indent=Inches(.19);d.styles['References'].paragraph_format.first_line_indent=Inches(-.19);d.styles['References'].paragraph_format.space_after=Pt(4)
    # User asks 10-point body and 24-point title. Template geometry is retained.
    for section in d.sections:
        for h in section.header.paragraphs:h.clear()
    title=d.add_paragraph(TITLE,'Title');title.alignment=WD_ALIGN_PARAGRAPH.CENTER;title.paragraph_format.space_after=Pt(10)
    p=d.add_paragraph(style='Authors');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    for j,(name,num) in enumerate(AUTHORS):
        if j:p.add_run('\n')
        r=p.add_run(name);r.bold=True
        p.add_run(' — '+AFFILIATION+'\n'+'bl.sc.u4cse'+num+'@bl.students.amrita.edu')
    p.paragraph_format.space_after=Pt(10)
    # Insert the source template's full-width title section, then two body columns.
    boundary=d.add_paragraph();boundary.paragraph_format.space_after=Pt(0);boundary.paragraph_format.line_spacing=Pt(1);boundary.paragraph_format.space_before=Pt(0)
    boundary._p.get_or_add_pPr().append(sects[0])
    for sec in d.sections:
        cols=sec._sectPr.find(qn('w:cols'))
        if cols is not None and cols.get(qn('w:num'))=='2':
            cols.set(qn('w:space'),'288')
    def para(text,style='Text'):
        p=d.add_paragraph(style=style);p.paragraph_format.widow_control=True
        cursor=0
        for match in re.finditer(r'([A-Za-zθβα])_([A-Za-z0-9]+)',text):
            p.add_run(text[cursor:match.start()]);r=p.add_run(match[1]);r.italic=True
            r=p.add_run(match[2]);r.italic=True;r.font.subscript=True;cursor=match.end()
        p.add_run(text[cursor:])
        if style=='Text':p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
        return p
    def math_run(value):
        r=OxmlElement('m:r')
        pr=OxmlElement('m:rPr');sty=OxmlElement('m:sty');sty.set(qn('m:val'),'i' if value.isalpha() and value!='min' else 'p');pr.append(sty);r.append(pr)
        wp=OxmlElement('w:rPr');wp.append(el('w:rFonts',ascii='Times New Roman',hAnsi='Times New Roman'));wp.append(el('w:sz',val=20));r.append(wp)
        t=OxmlElement('m:t');t.text=value;t.set('{http://www.w3.org/XML/1998/namespace}space','preserve');r.append(t);return r
    def math_content(parent,text):
        # Small transparent OMML tokenizer: actual editable subscripts/superscripts.
        i=0
        while i<len(text):
            char=text[i];i+=1
            if char.isdigit():
                while i<len(text) and (text[i].isdigit() or text[i]=='.'):char+=text[i];i+=1
            elif char=='m' and text[i:i+2]=='in':char='min';i+=2
            node=math_run(char)
            while i<len(text) and text[i] in '_^':
                marker=text[i];i+=1
                if i<len(text) and text[i]=='{':
                    j=text.index('}',i);value=text[i+1:j];i=j+1
                else:
                    j=i
                    while i<len(text) and text[i].isalnum():i+=1
                    value=text[j:i]
                outer=OxmlElement('m:sSub' if marker=='_' else 'm:sSup');base=OxmlElement('m:e');base.append(node);outer.append(base)
                sub=OxmlElement('m:sub' if marker=='_' else 'm:sup');math_content(sub,value);outer.append(sub);node=outer
            parent.append(node)
    def eq(text,num):
        t=d.add_table(rows=1,cols=2);t.autofit=False
        t.columns[0].width=Inches(3.20);t.columns[1].width=Inches(.30)
        row=t.rows[0];row._tr.get_or_add_trPr().append(el('w:cantSplit'))
        for c,w in zip(row.cells,[3.20,.30]):
            c.width=Inches(w)
            mar=el('w:tcMar')
            for edge in ['top','bottom','left','right']:mar.append(el('w:'+edge,w=0,type='dxa'))
            c._tc.get_or_add_tcPr().append(mar)
        p=row.cells[0].paragraphs[0];p.style=d.styles['Equation'];p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        mark=el('w:rPr');mark.append(el('w:sz',val=20));p._p.get_or_add_pPr().append(mark)
        p.paragraph_format.space_before=Pt(4);p.paragraph_format.space_after=Pt(4)
        for lineidx,line in enumerate(text.split('\n')):
            if lineidx:p.add_run().add_break()
            mathnode=OxmlElement('m:oMath');math_content(mathnode,line);p._p.append(mathnode)
        n=row.cells[1].paragraphs[0];n.style=d.styles['Equation'];n.alignment=WD_ALIGN_PARAGRAPH.RIGHT;n.add_run('('+str(num)+')')
        from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
        row.cells[1].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
        borders=el('w:tblBorders')
        for edge in ['top','bottom','insideH','left','right','insideV']:borders.append(el('w:'+edge,val='nil'))
        t._tbl.tblPr.append(borders)
    def table(title,headers,rows,widths):
        para(title,'Caption').alignment=WD_ALIGN_PARAGRAPH.CENTER
        t=d.add_table(rows=1,cols=len(headers));t.autofit=False
        for c,w in zip(t.columns,widths):c.width=Inches(w)
        for c,v,w in zip(t.rows[0].cells,headers,widths):c.width=Inches(w);c.text=v
        for row in rows:
            for c,v,w in zip(t.add_row().cells,row,widths):c.width=Inches(w);c.text=str(v)
        for ri,row in enumerate(t.rows):
            row._tr.get_or_add_trPr().append(el('w:cantSplit'))
            if ri==0:row._tr.get_or_add_trPr().append(el('w:tblHeader'))
            for c in row.cells:
                margins=el('w:tcMar');margins.append(el('w:top',w=50,type='dxa'));margins.append(el('w:bottom',w=50,type='dxa'));margins.append(el('w:left',w=50,type='dxa'));margins.append(el('w:right',w=50,type='dxa'));c._tc.get_or_add_tcPr().append(margins)
                for p in c.paragraphs:
                    p.style=d.styles['Caption'];p.paragraph_format.keep_with_next=False;p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(0)
                    for r in p.runs:r.font.size=Pt(8);r.bold=(ri==0)
        borders=el('w:tblBorders')
        for edge in ['top','bottom','insideH']:borders.append(el('w:'+edge,val='single',sz=4,color='000000'))
        for edge in ['left','right','insideV']:borders.append(el('w:'+edge,val='nil'))
        t._tbl.tblPr.append(borders)
        para('','Caption').paragraph_format.space_before=Pt(0)
    for b in content['paper']:
        kind=b[0]
        if kind=='p':para(b[1])
        elif kind=='abstract':para('Abstract—'+b[1],'Abstract')
        elif kind=='index':para('Index Terms—'+b[1],'Abstract')
        elif kind=='h1':para(b[1],'Heading 1')
        elif kind=='h2':para(b[1],'Heading 2')
        elif kind=='eq':eq(b[1],b[2])
        elif kind=='table1':table('TABLE I\nPROPOSED ROLES OF THE SIX OPTIMIZATION TECHNIQUES', ['Technique','Variables','Role and update'],content['table1'],[.83,.65,2.02])
        elif kind=='table2':table('TABLE II\nILLUSTRATIVE DISPATCH AND HOSPITAL ALLOCATION', ['Candidate','Inputs / decisions','Weighted total / status'],content['table2'],[.57,1.73,1.20])
        elif kind=='refs':
            para('REFERENCES','Heading 1')
            for i,r in enumerate(content['references'],1):para(f'[{i}] '+r['citation'],'References')
    # Balance the final two columns at a continuous section boundary.
    from docx.enum.section import WD_SECTION_START
    d.add_section(WD_SECTION_START.CONTINUOUS)
    # No publisher placeholder header, biography or sample figure is retained.
    for sec in d.sections:
        for h in sec.header.paragraphs:h.clear()
    d.core_properties.title=TITLE;d.core_properties.author='; '.join(a[0] for a in AUTHORS);d.core_properties.subject='Emergency dispatch optimization framework and controlled worked scenarios'
    dest=ROOT/'TERA_OPTIMA_IEEE_Paper.docx';d.save(dest)
    return dest

def make_report(content,inv,checks):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    fontdir=Path('/System/Library/Fonts/Supplemental')
    pdfmetrics.registerFont(TTFont('ReportArial',str(fontdir/'Arial.ttf')))
    pdfmetrics.registerFont(TTFont('ReportArialBold',str(fontdir/'Arial Bold.ttf')))
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='BodyT',fontName='ReportArial',fontSize=9.3,leading=13,spaceAfter=7))
    styles.add(ParagraphStyle(name='SmallT',fontName='ReportArial',fontSize=7.4,leading=10,spaceAfter=3))
    styles.add(ParagraphStyle(name='CellT',fontName='ReportArial',fontSize=7.2,leading=9))
    styles.add(ParagraphStyle(name='H1T',fontName='ReportArialBold',fontSize=17,leading=21,spaceAfter=12,spaceBefore=10,keepWithNext=True,textColor=colors.black))
    styles.add(ParagraphStyle(name='H2T',fontName='ReportArialBold',fontSize=11,leading=14,spaceAfter=7,spaceBefore=9,keepWithNext=True,textColor=colors.black))
    styles.add(ParagraphStyle(name='CodeT',fontName='Courier',fontSize=7.5,leading=10,spaceAfter=8))
    story=[]; W=A4[0]-88
    def p(t,style='BodyT'):story.append(Paragraph(escape(str(t)),styles[style]))
    def h(t):p(t,'H1T')
    def sub(t):p(t,'H2T')
    def tab(headers,rows,widths=None):
        data=[[Paragraph(escape(str(v)).replace('\n','<br/>'),styles['CellT']) for v in headers]]+[[Paragraph(escape(str(v)).replace('\n','<br/>'),styles['CellT']) for v in row] for row in rows]
        t=Table(data,colWidths=widths or [W/len(headers)]*len(headers),repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8edf1')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.3,colors.HexColor('#c5cdd3')),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f7f9fa')])]))
        story.append(t);story.append(Spacer(1,9))
    h('TERA and TERA OPTIMA')
    p('Complete Project Documentation','H1T')
    p('Repository architecture, implementation boundaries, mathematical design and reproducible worked examples. Prepared 19 November 2026.','BodyT')
    p('TERA contains a working coordination codebase and an experimental optimization module. The proposed TERA OPTIMA model adds hard feasibility rules and a joint planning objective. The current allocator is greedy; this report does not describe it as an ILP solver. No clinical outcome or field validation is established.','BodyT')
    tab(['Inspection item','Scope'],[['Checkout',inv['revision']],['Repository','Local TERA-2.O workspace; source inspection, not a deployed-system audit'],['Inventory',f"{len(inv['tables'])} mapped tables; {len(inv['routes'])} static route declarations including aliases; {len(inv['modules'])} Python application modules"],['Execution',checks['execution']],['Excluded execution','No database migrations, application startup, seed endpoints, account creation or external medical/routing provider calls were run.']],[105,W-105])
    sub('Reading map')
    for t in ['1. Architecture and user workflow','2. Implemented algorithms and research boundaries','3. Proposed mathematical framework','4. Controlled checks and worked scenarios','5. Setup and operations','6. Verification, limitations and source references','Appendix A. Complete mapped schema dictionary','Appendix B. FastAPI route catalog','Appendix C. Source module and migration inventory'] :p(t)
    report_started=False
    for block in content['report']:
        if block[0]=='page':
            if not report_started:story.append(PageBreak());report_started=True
        elif block[0]=='h1':h(block[1])
        elif block[0]=='h2':sub(block[1])
        elif block[0]=='p':p(block[1])
        elif block[0]=='code':story.append(Preformatted(block[1],styles['CodeT']))
        elif block[0]=='table':tab(block[1],block[2],block[3] if len(block)>3 else None)
    sub('Executed source checks')
    tab(['Synthetic check','Observed result'],[['Priority formula','Critical cardiac case; 2 patients; 10 min elapsed: 77.5 points'],['Dijkstra','A-C-D; 1700 m; 153 s at 40 km/h'],['Multi-patient allocation',f"{checks['capacity_check']['allocated_patients']}/4 patients assigned; no ambulance repeated"],['Fleet shortage','3 patients, one 2-place vehicle: one patient remains unserved'],['Capability counterexample','Critical cardiac case with only BLS available is still recommended; suitability is a penalty, not a hard filter'],['Guide example','Candidate A = 19 weighted minutes; candidate B = 29'],['Contention example','Sequential priority-first = 35; joint assignment = 24 weighted minutes']],[125,W-125])
    p('The seven checks cover local arithmetic and behavior of the selected source bodies. They are not the repository integration test suite and do not validate PostgreSQL transactions, API authorization, external providers, clinical suitability or deployment performance.')
    sub('Reference verification and corrections')
    p('All 15 draft entries were checked against publisher or author/institutional records. The paper renumbers entries in order of first citation. Several publisher pages use access controls; bibliographic verification does not imply unrestricted full-text access. Verification date: 19 November 2026.')
    for i,r in enumerate(content['references'],1):
        p(f"Paper [{i}] / draft [{r['original']}]. {r['citation']}",'SmallT');p('Verification: '+r['source']+' | '+r['note'],'SmallT')
    story.append(PageBreak());h('Appendix A. Complete mapped schema dictionary')
    p('Extracted from SQLAlchemy declarations in backend/app/models.py. Identity contributes id and created_at where inherited. Types referencing another key may be inferred by SQLAlchemy from that foreign key. Flags below are source declarations; omitted nullable is inferred from Mapped annotations by SQLAlchemy. Python defaults are not database server defaults. This is model metadata, not inspection of a running PostgreSQL catalog. Migration state can differ.')
    for t in inv['tables']:
        story.append(CondPageBreak(100));sub(t['name']+' ('+t['class']+')')
        p(t['file']+':'+str(t['line']),'SmallT')
        tab(['Column','Declared type','Key / options'],[[c['name'],c['type'],c['flags'] or 'See mapped annotation'] for c in t['columns']],[125,140,W-265])
        if t['constraints']:
            p('Table rules: '+ ' '.join(t['constraints']),'SmallT')
    story.append(PageBreak());h('Appendix B. FastAPI route catalog')
    p('Canonical /api/v1 routes are listed for included routers. main.py also mounts these routers under /api. Explicit health aliases are listed separately. This static catalog records decorators and explicit roles(...) dependencies; current(), scoped checks, token access, shared constants and helper checks must also be read in the cited function. A missing role list is not evidence of public access. Companion subrouters are mounted through companion/router.py.')
    for group in sorted(set(r['source'].split(':')[0] for r in inv['routes'])):
        story.append(CondPageBreak(100));sub(group);story[-1].keepWithNext=False
        rows=[]
        for r in inv['routes']:
            if r['source'].split(':')[0]==group:rows.append([r['method']+' '+r['path'],r['function']+'\n'+r['access']+'\nline '+r['source'].split(':')[-1]])
        tab(['Endpoint','Handler / explicit access'],rows,[W*.57,W*.43])
    story.append(PageBreak());h('Appendix C. Source module and migration inventory')
    p('Modules are listed to connect each implementation area to its source. Frontend files and infrastructure are summarized after the backend inventory. Secrets, passwords, tokens and private configuration contents are deliberately omitted.')
    tab(['Python application module','Lines / top-level functions'],[[m['file'],str(m['lines'])+'\n'+', '.join(m['functions'])] for m in inv['modules']],[W*.48,W*.52])
    sub('Alembic revisions')
    tab(['Migration file','Revision and parent'],[[str(f.relative_to(ROOT)), '; '.join(re.findall(r"^(?:revision|down_revision)\s*=.*$",f.read_text(),re.M))] for f in sorted((ROOT/'backend/alembic/versions').glob('*.py'))],[W*.7,W*.3])
    sub('Frontend and operational entry points')
    for folder,patterns in [('frontend/src',['*.tsx','*.ts']),('infrastructure',['*']),('scripts',['*.py','*.sh']),('api',['*.py']),('.github/workflows',['*.yml'])]:
        paths=sorted({str(p.relative_to(ROOT)) for pattern in patterns for p in (ROOT/folder).rglob(pattern) if p.is_file()})
        p(folder+': '+', '.join(paths),'SmallT')
    dest=ROOT/'TERA_Complete_Project_Documentation.pdf'
    def footer(c,doc):
        c.setFont('Helvetica',7);c.setFillColor(colors.HexColor('#555555'));c.drawString(44,24,'TERA and TERA OPTIMA | Technical project documentation');c.drawRightString(A4[0]-44,24,str(doc.page))
    SimpleDocTemplate(str(dest),pagesize=A4,rightMargin=44,leftMargin=44,topMargin=42,bottomMargin=42,title='TERA Complete Project Documentation',author='TERA project authors').build(story,onFirstPage=footer,onLaterPages=footer)
    return dest

if __name__=='__main__':
    data=json.loads((ROOT/'scripts/tera_document_content.json').read_text())
    inv=inventory();checks=execute_source_checks()
    print(make_paper(data));print(make_report(data,inv,checks))
