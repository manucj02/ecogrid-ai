from core import *
import time

def tick():
 # A single worker owns the queue. ATLAS waits for all delegated specialists before auditing.
 for t in rows("SELECT * FROM tasks WHERE agent='ATLAS' AND status='In Progress'"):
  children=rows('SELECT * FROM tasks WHERE parent=?',(t['id'],))
  if children and all(x['status'] in ['Completed','Blocked'] for x in children):
   try: change(t['id'],status='Completed',completed=now(),output=ai('Audit these specialist outputs and summarize limitations: '+json.dumps(children)))
   except Exception as e: change(t['id'],status='Blocked',reason=str(e)[:500])
 t=rows("SELECT * FROM tasks WHERE status='Queued' ORDER BY CASE priority WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END,created LIMIT 1")
 if not t:return
 t=t[0]; id=t['id']; change(id,status='In Progress',started=now())
 try:
  if t['agent']=='ATLAS':
   for a in list(ROLES)[1:]: create(a,t['title'],t['description'],t['priority'],t['deadline'],'ATLAS',id)
  else:
   m=metrics()
   if not m: raise ValueError('Upload real energy readings before analysis')
   output=ai(f"You are {t['agent']}, {ROLES[t['agent']]}. Task: {t['title']} {t['description']}. Verified numerical inputs: {json.dumps(m)}. Give role-specific findings, evidence, and limitations. The 10% scenario is hypothetical, not verified savings.")
   change(id,status='Completed',completed=now(),output=output)
 except Exception as e: change(id,status='Blocked',reason=str(e)[:500])
if __name__=='__main__':
 while True:
  try:
   tick(); meta('sheet_status',sync())
  except Exception as e: meta('sheet_status','Worker/sync error: '+str(e)[:500])
  try:
   if now()[11:16]>='18:00' and meta('email_day')!=now()[:10] and os.getenv('SMTP_USER'):
    email_report(); meta('email_day',now()[:10]); meta('email_status','Sent '+now())
  except Exception as e: meta('email_status','Error: '+str(e)[:500])
  time.sleep(10)
