from core import *
import streamlit as st
import pandas as pd
import hmac
st.set_page_config(page_title='EcoGrid AI',page_icon='⚡',layout='wide')
st.title('⚡ EcoGrid AI | Boss Command Center')
if not st.session_state.get('auth'):
 with st.form('login'):
  u=st.text_input('Username'); p=st.text_input('Password',type='password'); go=st.form_submit_button('Sign in')
 if go:
  if os.getenv('BOSS_PASSWORD') and hmac.compare_digest(u,os.getenv('BOSS_USER','boss')) and hmac.compare_digest(p,os.environ['BOSS_PASSWORD']): st.session_state.auth=True; st.rerun()
  else: st.error('Invalid credentials or password not configured')
 st.stop()
if st.sidebar.button('Sign out'): st.session_state.auth=False; st.rerun()
if st.sidebar.button('Refresh'): st.rerun()
st.sidebar.caption('Sheets: '+(meta('sheet_status') or 'Awaiting worker'))
st.sidebar.caption('Email: '+(meta('email_status') or 'Not sent'))
page=st.sidebar.radio('Navigation',['Overview & energy data','Assign task','Live task board','Reports','AI Chat','Employees'])
tasks=rows(); m=metrics()
if page=='Overview & energy data':
 st.subheader('Upload actual meter data')
 st.caption('CSV columns: date (YYYY-MM-DD), kwh, tariff (EUR/kWh), factor (kg CO2e/kWh), source (tariff and factor reference). One row per day. Upload replaces dataset.')
 f=st.file_uploader('Energy readings',type='csv')
 if f and st.button('Validate and save'):
  try:
   d=pd.read_csv(f); d=d[['date','kwh','tariff','factor','source']].dropna(); d['date']=pd.to_datetime(d.date,format='%Y-%m-%d').dt.strftime('%Y-%m-%d'); nums=d[['kwh','tariff','factor']].apply(pd.to_numeric); import numpy as np
   if d.empty or d.date.duplicated().any() or not np.isfinite(nums.to_numpy()).all() or (nums<0).any().any(): raise ValueError('Invalid or duplicate readings')
   d[['kwh','tariff','factor']]=nums
   with db() as c: c.execute('DELETE FROM readings'); c.executemany('INSERT INTO readings VALUES(?,?,?,?,?)',d.itertuples(index=False,name=None))
   st.rerun()
  except Exception as e: st.error(str(e))
 if m:
  for c,(label,key) in zip(st.columns(4),[('Energy kWh','kwh'),('Cost EUR','cost_eur'),('CO₂e kg','kg_co2e'),('Forecast kWh','next_day_kwh')]): c.metric(label,round(m[key],2))
  st.line_chart(pd.DataFrame(m['daily']).set_index('date')['kwh']); st.json({k:v for k,v in m.items() if k!='daily'})
 else: st.info('No energy data uploaded. No invented KPIs.')
elif page=='Assign task':
 with st.form('assign'):
  a=st.selectbox('Employee',list(ROLES),format_func=lambda x:x+' — '+ROLES[x]); title=st.text_input('Title'); desc=st.text_area('Description'); priority=st.selectbox('Priority',['Low','Medium','High','Critical']); deadline=st.date_input('Deadline'); go=st.form_submit_button('Assign')
 if go:
  try: st.success('Queued '+create(a,title,desc,priority,str(deadline)))
  except Exception as e: st.error(str(e))
elif page=='Live task board':
 a=st.selectbox('Employee',['All']+list(ROLES)); s=st.selectbox('Status',['All','Queued','In Progress','Blocked','Completed']); p=st.selectbox('Priority',['All','Low','Medium','High','Critical']); date=st.text_input('Creation date filter YYYY-MM-DD (optional)'); filtered=[t for t in tasks if (a=='All' or t['agent']==a) and (s=='All' or t['status']==s) and (p=='All' or t['priority']==p) and t['created'].startswith(date)]
 for t in filtered:
  with st.expander(f"{t['status']} | {t['agent']} | {t['title']} | {t['id']}",expanded=st.query_params.get('task')==t['id']): st.json(t); st.download_button('Download result',t['output'],t['id']+'.txt',key=t['id'])
 if not filtered: st.info('No matching tasks')
elif page=='Reports':
 period=st.radio('Period',['Daily','Weekly','All time']); cutoff=(dt.date.fromisoformat(now()[:10])-dt.timedelta(days=6 if period=='Weekly' else 0)).isoformat() if period!='All time' else ''; data=[t for t in tasks if t['created'][:10]>=cutoff or (t['completed'] and t['completed'][:10]>=cutoff)]; df=pd.DataFrame(report(data)); st.dataframe(df); st.bar_chart(df.set_index('agent')[['completed','pending','blocked']]); st.download_button('Export CSV',df.to_csv(index=False),'report.csv'); st.json({k:v for k,v in m.items() if k!='daily'}); st.caption('Energy KPIs cover the uploaded dataset, not the selected task period.')
elif page=='Employees':
 for a,r in ROLES.items():
  active=[t['title'] for t in tasks if t['agent']==a and t['status']=='In Progress']; done=sum(t['agent']==a and t['completed'].startswith(now()[:10]) for t in tasks)
  with st.container(border=True): st.subheader(a+' — '+r); st.write('Active' if active else 'Idle', ' | ', ', '.join(active) or 'No active task'); st.write('Outputs today:',done)
else:
 a=st.selectbox('Chat with',list(ROLES)); history=rows('SELECT * FROM chat WHERE agent=? ORDER BY id',(a,))
 for h in history:
  with st.chat_message(h['role']): st.write(h['message'])
 if q:=st.chat_input('Ask about live data or assign a task'):
  with db() as c: c.execute('INSERT INTO chat(agent,role,message) VALUES(?,?,?)',(a,'user',q))
  try:
   prompt=f"Agent {a}. Today {now()}. User question: {q}. Live tasks: {json.dumps(tasks)}. Energy metrics: {json.dumps(m)}. History: {json.dumps(history[-10:])}. If user requests a new assignment, return ONLY JSON with keys agent,title,description,priority,deadline (YYYY-MM-DD); valid agents {list(ROLES)}. Otherwise answer from actual data."
   ans=ai(prompt)
   if ans.strip().startswith('{'):
    cmd=json.loads(ans); id=create(cmd['agent'],cmd['title'],cmd['description'],cmd['priority'],cmd['deadline']); ans='Task queued: '+id
  except Exception as e: ans='Unable to complete request: '+str(e)[:500]
  with db() as c: c.execute('INSERT INTO chat(agent,role,message) VALUES(?,?,?)',(a,'assistant',ans))
  st.rerun()
