#!/usr/bin/env python3
"""Builds src/data/btb-students.json (git-ignored) from the BTB Attendance sheet.
Rule: a session counts when total minutes in the call (rejoins added up) >= 70.
Under 70 but joined = 'partial' (Joined but didn't attend in full)."""
import json, subprocess, collections, datetime, re, sys, difflib
SHEET = '1Jv49Tu17TKbd6DJNTkpcUYMIBCJoS4tNOJxTGZGsfdk'
ACC = 'ea.gautham@gmail.com'
THRESH = 70
SESS = [  # date, topic, tab?
 ('2026-11-03', 2), ('2026-11-10', 3), ('2026-11-17', 3), ('2026-12-08', 3), ('2026-12-15', 3)]
def get(rng):
    out = subprocess.run(['gog','sheets','get',SHEET,rng,'-a',ACC,'-j'],capture_output=True,text=True,check=True).stdout
    d = json.loads(out); return d.get('values') or d.get('rows') or []
def fmt(iso):
    t = datetime.date.fromisoformat(iso); return f"{t.day} {t.strftime('%b')}"
prog = get('Progress!A1:L400'); body = [r+['']*(12-len(r)) for r in prog[4:] if r and r[0]]
al = {r[0].strip().lower(): r[1].strip().lower() for r in get('Aliases!A1:B300')[1:] if len(r)>1 and r[0]}
byname = {r[0].strip().lower(): r for r in body}; byemail = {r[3].strip().lower(): r for r in body}
def find(n):
    n = n.strip().lower()
    if n in byname: return byname[n]
    a = al.get(n)
    if a == 'ignore': return 'ignore'
    if a: return byemail.get(a)
    return None
STAFF = ('gautham', 'aruna kesavan')
cred = {r[0]: [None]*5 for r in body}
for r in body:   # keep Metabase check-in credits from the sheet
    for i in range(5):
        c = r[4+i]; m = re.match(r'Done (\d{4}-\d\d-\d\d) \(check-in\)', c)
        if m: cred[r[0]][i] = {'s':'checkin','d':fmt(m[1])}
unmatched = []; sess_out = {}; arr = collections.Counter(); stay = collections.Counter(); drops = collections.Counter()
partial_seen = collections.defaultdict(lambda: [0]*5)
for date, topic in SESS:
    rows = get(f"'{date}'!A1:L150"); hdr = next((i for i,r in enumerate(rows) if r and r[0]=='Registered name'), None)
    upd = rows[0][4] if len(rows[0])>4 else ''
    ppl = [r+['']*(9-len(r)) for r in rows[hdr+1:] if r and len(r)>6 and r[2].strip()] if hdr is not None else []
    ppl = [r for r in ppl if not r[2].strip().lower().startswith(STAFF) and r[2].strip().lower() != 'l' or False]
    att = full = 0
    for r in ppl:
        mins = int(r[6]) if r[6].isdigit() else 0
        row = find(r[2])
        if row == 'ignore': continue
        att += 1
        if mins >= THRESH: full += 1
        if date in ('2026-11-10','2026-11-17','2026-12-08'):
            h, m = r[3].lower().replace(' pm','').split(':'); mm = (int(h)+12)*60+int(m)
            arr[(mm-(19*60+50))//5] += 1
            stay[min(mins//10*10, 90) if mins>=60 else (0 if mins<15 else 15 if mins<30 else 30 if mins<45 else 45 if mins<60 else 60)] += 0
            drops[min(int(r[5]) if r[5].isdigit() else 0, 2)] += 1
        if row is None:
            unmatched.append({'date':fmt(date),'name':r[2].strip(),'min':mins}); continue
        n = row[0]; i = topic-1
        if mins >= THRESH:
            cur = cred[n][i]
            if not cur or cur['s'] in ('checkin','partial') : cred[n][i] = {'s':'done','d':fmt(date),'m':mins}
        elif mins > 0:
            if cred[n][i] is None or cred[n][i]['s']=='partial' and mins > cred[n][i]['m']:
                cred[n][i] = {'s':'partial','d':fmt(date),'m':mins}
    sess_out[date] = {'attended':att,'full':full,'upd':upd}
# pooled minute bins for the Meet-logged complete sessions
mins_all = []
for date in ('2026-11-10','2026-11-17','2026-12-08'):
    rows = get(f"'{date}'!A1:L150"); hdr = next(i for i,r in enumerate(rows) if r and r[0]=='Registered name')
    for r in rows[hdr+1:]:
        r = r+['']*9
        if r[2].strip() and not r[2].strip().lower().startswith(STAFF) and find(r[2]) != 'ignore' and r[6].isdigit(): mins_all.append(int(r[6]))
edges = [(0,15,'Under 15 min'),(15,30,'15 to 29'),(30,45,'30 to 44'),(45,60,'45 to 59'),(60,70,'60 to 69'),(70,80,'70 to 79'),(80,90,'80 to 89'),(90,999,'90+')]
stayed = [{'label':l,'count':sum(1 for m in mins_all if a<=m<b),'under':b<=70} for a,b,l in edges]
def suggest(n):
    n = n.strip().lower(); names = list(byname.keys())
    hits = difflib.get_close_matches(n, names, n=1, cutoff=0.6)
    if hits: return byname[hits[0]][0]
    toks = [t for t in re.split(r'[^a-z]+', n) if len(t) > 2]
    cand = [byname[k][0] for k in names if any(t in k.split() or k.startswith(t) for t in toks)]
    return ' / '.join(cand[:2]) if cand else ''
for u in unmatched: u['maybe'] = suggest(u['name'])
students = []
for r in body:
    t = cred[r[0]]; done = sum(1 for c in t if c and c['s'] in ('done','checkin'))
    risk = not (t[0] and t[0]['s'] in ('done','checkin') and t[1] and t[1]['s'] in ('done','checkin'))
    students.append({'name':r[0],'role':'Lead' if r[1]=='Campus Lead' else 'Coordinator','campus':r[2],'t':t,'done':done,'risk':risk,'partial':any(c and c['s']=='partial' for c in t)})
students.sort(key=lambda x: (-x['done'], x['name'].lower()))
n = len(students); risk = sum(s['risk'] for s in students)
dist = collections.Counter(s['done'] for s in students)
camp = collections.defaultdict(list)
for s in students: camp[s['campus']].append(s['done'])
roles = collections.defaultdict(list)
for s in students: roles[s['role']].append(s['done'])
out = {
 'asOf': 'As of ' + datetime.datetime.now().strftime('%-d %b, %H:%M') + ' IST',
 'threshold': THRESH, 'students': students,
 'sess': sess_out, 'enrolled': n, 'atRisk': risk,
 'byTopicsDone': [dist.get(k,0) for k in range(6)],
 'finishedPerTopic': [sum(1 for s in students if s['t'][i] and s['t'][i]['s'] in ('done','checkin')) for i in range(5)],
 'partialStudents': sum(s['partial'] for s in students),
 'arrivals': [{'label':l,'count':sum(c for k,c in arr.items() if k in ks)} for l,ks in (('7:50 to 7:54',{0}),('7:55 to 7:59',{1}),('8:00 to 8:04',{2}))],
 'dropOffs': [{'label':'Never dropped','count':drops[0]},{'label':'Once','count':drops[1]},{'label':'2 or more times','count':drops[2]}],
 'stayed': stayed,
 'campuses': {'total':len(camp),'none':sum(1 for v in camp.values() if sum(v)==0)},
 'roles': [{'label':'Campus Leads','n':len(roles['Lead']),'avg':sum(roles['Lead'])/max(1,len(roles['Lead']))},{'label':'Learning Coordinators','n':len(roles['Coordinator']),'avg':sum(roles['Coordinator'])/max(1,len(roles['Coordinator']))}],
 'unmatched': unmatched,
 'checkinDuplicates': sum(1 for r in body if r[6].startswith('Done') and 'check-in' in r[6] and r[5].startswith('Done') and 'check-in' in r[5]),
}
json.dump(out, open('src/data/btb-students.json','w'), ensure_ascii=False)
print('students',n,'at risk',risk,'(sheet said 87)','dist',[dist.get(k,0) for k in range(6)])
print('sessions',{k:(v['attended'],v['full']) for k,v in sess_out.items()},'| updated:',sess_out['2026-12-15']['upd'])
print('finished/topic',out['finishedPerTopic'],'partial students',out['partialStudents'])
print('unmatched',len(unmatched),'(>=70 min:',sum(1 for u in unmatched if u['min']>=THRESH),')')
for u in unmatched: print('  ',u)
print('stayed',[(s['label'],s['count']) for s in stayed]); print('arrivals',out['arrivals'],'drops',out['dropOffs'])
