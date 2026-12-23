import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import './App.css'

type IconName = 'pulse'|'grid'|'server'|'alert'|'chart'|'plus'|'check'|'offline'|'help'|'clock'|'search'|'chevron'|'refresh'|'router'|'switch'|'desktop'|'shield'|'dots'|'close'|'edit'|'trash'|'logout'|'menu'|'location'|'activity'
const paths: Record<IconName, string> = {
 pulse:'M2 12h4l3-8 5 16 3-8h5',grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 server:'M3 4h18v7H3z M3 14h18v7H3z M7 7.5h.01 M7 17.5h.01',
 alert:'M12 3 2 20h20L12 3z M12 9v4 M12 16h.01',chart:'M3 3v18h18 M7 15l4-5 4 3 6-8',
 plus:'M12 5v14 M5 12h14',check:'M20 7 9 18l-5-5',offline:'M5 5l14 14 M9 9a5 5 0 0 0 7 7 M12 7a5 5 0 0 1 5 5',
 help:'M9 9a3 3 0 1 1 5 2c-2 1-2 2-2 3 M12 17h.01 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
 clock:'M12 8v5l3 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
 search:'M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',chevron:'M9 18l6-6-6-6',
 refresh:'M20 8a9 9 0 0 0-15-3L2 8 M2 3v5h5 M4 16a9 9 0 0 0 15 3l3-3 M22 21v-5h-5',
 router:'M3 14h18v6H3z M6 14V7 M18 14V7 M7 17h.01 M11 17h.01',
 switch:'M3 7h18v10H3z M6 11h2 M11 11h2 M16 11h2 M6 14h2',
 desktop:'M3 3h18v14H3z M8 21h8 M12 17v4',shield:'M12 2 3 6v6c0 5 5 8 9 10 4-2 9-5 9-10V6z',
 dots:'M5 12h.01 M12 12h.01 M19 12h.01',close:'M6 6l12 12 M18 6 6 18',
 edit:'M4 20l4-1L20 7l-4-4L4 15z',trash:'M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',
 logout:'M10 4H4v16h6 M9 12h12 M16 7l5 5-5 5',menu:'M3 6h18 M3 12h18 M3 18h18',
 location:'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0z M15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0',activity:'M2 12h5l3-7 4 14 3-7h5'
}
function Icon({name,size=20}:{name:IconName;size?:number}){return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]}/></svg>}
type Device={id:number;name:string;ip_address:string|null;device_type:string;operating_system:string|null;location:string;status:string;last_checked:string|null;response_time_ms:number|null;consecutive_failures:number}
type Point={id:number;device_id:number;measured_at:string;status:string;response_time_ms:number|null;packet_loss:number|null;error:string|null}
type Incident={id:number;incident_type:string;severity:string;status:string;first_detected:string;recovered_at:string|null;resolved_at:string|null;device_ids:number[];device_names:string[]}
type Page='Dashboard'|'Devices'|'Incidents'|'Monitoring'
type Meta={demo:boolean;interval_seconds:number}
const nav:{name:Page;icon:IconName}[]=[{name:'Dashboard',icon:'grid'},{name:'Devices',icon:'server'},{name:'Incidents',icon:'alert'},{name:'Monitoring',icon:'chart'}]
const kinds=['Server','Workstation','Router','Switch','Firewall','Other']
const kindIcon=(kind:string):IconName=>({Server:'server',Workstation:'desktop',Router:'router',Switch:'switch',Firewall:'shield'} as Record<string,IconName>)[kind]||'server'
const date=(s:string)=>new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s)?s:s+'Z')
const ago=(s:string|null)=>{if(!s)return 'Never';const m=Math.max(0,Math.floor((Date.now()-date(s).getTime())/60000));return m<1?'Just now':m<60?m+' min ago':m<1440?Math.floor(m/60)+' hr ago':Math.floor(m/1440)+' d ago'}
const label=(s:string)=>s.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
async function api<T>(path:string,options:RequestInit={}):Promise<T>{
 const token=sessionStorage.getItem('netops_token')
 const res=await fetch('/api/ops'+path,{...options,headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{}),...options.headers}})
 if(!res.ok){const body=await res.json().catch(()=>({}));throw new Error(typeof body.detail==='string'?body.detail:'Request failed ('+res.status+')')}
 return res.status===204?undefined as T:res.json()
}
function Badge({status}:{status:string}){return <span className={'badge '+status}><i/>{label(status)}</span>}
function Chart({points,hours}:{points:Point[];hours:number}){
 const data=useMemo(()=>{
  const end=Date.now(),start=end-hours*3600000, bins=24
  const groups=Array.from({length:bins},()=>[] as number[])
  points.forEach(p=>{const t=date(p.measured_at).getTime();const i=Math.floor((t-start)/(end-start)*bins);if(i>=0&&i<bins&&p.response_time_ms!==null)groups[i].push(p.response_time_ms)})
  return groups.map(g=>g.length?g.reduce((a,b)=>a+b,0)/g.length:null)
 },[points,hours])
 const max=Math.max(20,Math.ceil(Math.max(...data.map(v=>v??0))/10)*10)
 const coords=data.map((v,i)=>v===null?null:[44+i*704/23,164-v/max*140])
 let segments:string[]=[];let current=''
 coords.forEach(p=>{if(!p){if(current)segments.push(current);current='';return}current+=(current?' L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)})
 if(current)segments.push(current)
 return <div className="chart"><svg viewBox="0 0 770 195" role="img" aria-label="Average response time over the selected period">
 <defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#17a48b" stopOpacity=".22"/><stop offset="1" stopColor="#17a48b" stopOpacity=".01"/></linearGradient></defs>
 {[0,1,2,3,4].map(i=><g key={i}><line x1="44" x2="748" y1={24+i*35} y2={24+i*35} stroke="#e6ebef" strokeDasharray={i===4?'0':'4 4'}/><text x="34" y={28+i*35} textAnchor="end">{Math.round(max*(4-i)/4)}</text></g>)}
 {segments.map((s,i)=>{const nums=s.match(/[\d.]+/g)?.map(Number)||[];return <g key={i}><path d={s+' L'+nums[nums.length-2]+' 164 L'+nums[0]+' 164 Z'} fill="url(#fill)"/><path d={s} fill="none" stroke="#11977f" strokeWidth="2.8" strokeLinejoin="round" strokeLinecap="round"/></g>})}
 {!segments.length&&<text x="390" y="95" textAnchor="middle">No response measurements in this period</text>}
 {[0,1,2,3,4].map(i=><text key={i} x={44+i*176} y="188" textAnchor={i===0?'start':i===4?'end':'middle'}>{new Date(Date.now()-hours*3600000*(1-i/4)).toLocaleString([],hours>24?{month:'short',day:'numeric'}:{hour:'2-digit',minute:'2-digit',hour12:false})}</text>)}
 </svg></div>
}
function App(){
 const [page,setPage]=useState<Page>('Dashboard'),[devices,setDevices]=useState<Device[]>([]),[incidents,setIncidents]=useState<Incident[]>([]),[points,setPoints]=useState<Point[]>([]),[meta,setMeta]=useState<Meta|null>(null)
 const [error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[hours,setHours]=useState(24),[search,setSearch]=useState(''),[filter,setFilter]=useState('all')
 const [modal,setModal]=useState<'new'|'edit'|'detail'|null>(null),[selected,setSelected]=useState<Device|null>(null),[form,setForm]=useState({name:'',ip_address:'',device_type:'Server',operating_system:'',location:''})
 const [login,setLogin]=useState(false),[username,setUsername]=useState(''),[password,setPassword]=useState(''),[mobile,setMobile]=useState(false),[updated,setUpdated]=useState<Date|null>(null)
 const load=useCallback(async()=>{try{
  const [d,i,h]=await Promise.all([api<Device[]>('/devices'),api<Incident[]>('/incidents'),api<Point[]>('/history?hours='+hours+'&limit=10000')])
  setDevices(d);setIncidents(i);setPoints(h);setUpdated(new Date());setError('');setLogin(false)
 }catch(e){setError((e as Error).message);if((e as Error).message.toLowerCase().includes('auth')||(e as Error).message.toLowerCase().includes('token'))setLogin(true)}finally{setLoading(false)}},[hours])
 useEffect(()=>{api<Meta>('/meta').then(setMeta).catch(()=>{});void load();const t=setInterval(()=>void load(),30000);return()=>clearInterval(t)},[load])
 const action=async(fn:()=>Promise<void>)=>{setBusy(true);setError('');try{await fn();await load()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 const navigate=(p:Page)=>{setPage(p);setSearch('');setFilter('all');setMobile(false)}
 const openForm=(d?:Device)=>{setSelected(d||null);setForm(d?{name:d.name,ip_address:d.ip_address||'',device_type:d.device_type,operating_system:d.operating_system||'',location:d.location}:{name:'',ip_address:'',device_type:'Server',operating_system:'',location:''});setModal(d?'edit':'new')}
 const submit=(e:FormEvent)=>{e.preventDefault();void action(async()=>{await api('/devices'+(modal==='edit'?'/'+selected!.id:''),{method:modal==='edit'?'PUT':'POST',body:JSON.stringify(form)});setModal(null)})}
 const online=devices.filter(d=>d.status==='online').length,unreachable=devices.filter(d=>['unreachable','offline'].includes(d.status)).length,other=devices.length-online-unreachable
 const active=incidents.filter(i=>i.status!=='resolved')
 const health=devices.length?Math.round(online/devices.length*100):0
 const visible=devices.filter(d=>(filter==='all'||d.status===filter)&&[d.name,d.ip_address,d.device_type,d.location].join(' ').toLowerCase().includes(search.toLowerCase()))
 const values=points.flatMap(p=>p.response_time_ms===null?[]:[p.response_time_ms])
 const avg=values.length?(values.reduce((a,b)=>a+b,0)/values.length).toFixed(1):'—'
 const losses=points.flatMap(p=>p.packet_loss===null?[]:[p.packet_loss])
 const loss=losses.length?(losses.reduce((a,b)=>a+b,0)/losses.length).toFixed(1):'—'
 const table=(rows:Device[])=> <div className="tablewrap"><table><thead><tr><th>Device name</th><th>Type</th><th>IP address</th><th>Status</th><th>Response</th><th></th></tr></thead><tbody>{rows.map(d=><tr key={d.id}><td><button className="deviceName" onClick={()=>{setSelected(d);setModal('detail')}}><span className="deviceIcon"><Icon name={kindIcon(d.device_type)} size={19}/></span>{d.name}</button></td><td>{d.device_type}</td><td className="mono">{d.ip_address||'—'}</td><td><Badge status={d.status}/></td><td>{d.response_time_ms===null?'—':d.response_time_ms.toFixed(1)+' ms'}</td><td><button className="iconButton" aria-label={'View '+d.name} onClick={()=>{setSelected(d);setModal('detail')}}><Icon name="chevron" size={17}/></button></td></tr>)}</tbody></table>{!rows.length&&<p className="empty">No devices found.</p>}</div>
 const period=<select aria-label="History period" value={hours} onChange={e=>setHours(Number(e.target.value))}><option value={1}>Last hour</option><option value={24}>Last 24 hours</option><option value={168}>Last 7 days</option><option value={720}>Last 30 days</option></select>
 const incidentList=(rows:Incident[])=> <div className="incidentList">{rows.map(i=><div className="incidentRow" key={i.id}><span className="incidentIcon"><Icon name="alert" size={19}/></span><div className="incidentText"><strong>{i.incident_type}</strong><p>{i.device_names.join(', ')||'No linked devices'} · {ago(i.first_detected)}</p></div><Badge status={i.status}/>{page==='Incidents'&&<select aria-label={'Status for incident '+i.id} value={i.status} disabled={busy} onChange={e=>{const status=e.target.value;void action(async()=>{await api('/incidents/'+i.id,{method:'PATCH',body:JSON.stringify({status})})})}}><option value="open">Open</option><option value="monitoring">Monitoring</option><option value="resolved">Resolved</option></select>}</div>)}{!rows.length&&<p className="empty">No incidents to display.</p>}</div>
 return <div className="shell">
 <aside className={mobile?'sidebar shown':'sidebar'}><div className="brand"><span className="brandMark"><Icon name="pulse" size={26}/></span><span>NetOps<span className="brandDot">.</span></span></div>
 <div className="navLabel">WORKSPACE</div><nav>{nav.map(n=><button key={n.name} className={page===n.name?'navItem active':'navItem'} onClick={()=>navigate(n.name)}><Icon name={n.icon}/>{n.name}{n.name==='Incidents'&&active.length>0&&<span className="navCount">{active.length}</span>}</button>)}</nav>
 <div className="sideBottom"><div className="sideStatus"><span className="liveDot"/> <span>{meta?.demo?'Demo workspace':'Operations workspace'}</span></div><p>{meta?.demo?'Simulated monitoring':'Network monitoring'}</p></div></aside>
 <main><header className="topbar"><div className="crumb"><button className="mobileMenu iconButton" onClick={()=>setMobile(!mobile)} aria-label="Toggle navigation"><Icon name="menu"/></button><span>Workspace</span><Icon name="chevron" size={14}/><strong>{page}</strong></div><div className="topRight"><span className="liveDot"/><span>{meta?.demo?'Demo environment':'NetOps workspace'}</span></div></header>
 <div className="content"><div className="pageHead"><div><div className="eyebrow">NETWORK OPERATIONS</div><h1>{page==='Dashboard'?'Infrastructure overview':page}</h1><p>{({Dashboard:'Monitor device health and network activity across your infrastructure.',Devices:'Manage your infrastructure inventory and device details.',Incidents:'Track and resolve infrastructure incidents.',Monitoring:'Explore historical network performance and reachability.'})[page]}</p></div>
 <button className="primary" onClick={()=>openForm()}><Icon name="plus" size={18}/> Add device</button></div>
 {error&&<div className="error" role="alert">{error} <button onClick={()=>void load()}>Retry</button></div>}
 {login?<form className="panel login" onSubmit={async e=>{e.preventDefault();setBusy(true);try{const r=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username,password})});if(!r.ok)throw new Error('Invalid username or password');const data=await r.json();sessionStorage.setItem('netops_token',data.access_token);await load()}catch(err){setError((err as Error).message)}finally{setBusy(false)}}}><h2>Sign in</h2><input placeholder="Username" value={username} onChange={e=>setUsername(e.target.value)} required/><input type="password" placeholder="Password" value={password} onChange={e=>setPassword(e.target.value)} required/><button className="primary" disabled={busy}>Sign in</button></form>:<>
 {page==='Dashboard'&&<>
 <div className="metrics">{([
 ['Total devices',devices.length,'Across all locations','server','blue'],
 ['Online',online,'Reachable devices','check','green'],
 ['Unreachable',unreachable,'Devices needing attention','offline','red'],
 ['Unknown / error',other,'Awaiting valid checks','help','amber']
 ] as [string,number,string,IconName,string][]).map(([title,num,sub,icon,color])=><div className="metric" key={title}><div className="metricTop"><span>{title}</span><span className={'metricIcon '+color}><Icon name={icon}/></span></div><strong>{num}</strong><p>{sub}</p></div>)}</div>
 <div className="overviewGrid"><section className="panel performance"><div className="panelHead"><div><h2>Network performance</h2><p>Average response time over time</p></div>{period}</div><div className="chartStat"><strong>{avg}</strong><span>ms average RTT</span></div><Chart points={points} hours={hours}/><div className="legend"><i/> Response time <span>·</span> milliseconds</div></section>
 <section className="panel health"><div className="panelHead"><div><h2>Device health</h2><p>Current reachability</p></div><Icon name="activity" size={19}/></div>
 <div className="donut" style={{background:devices.length?'conic-gradient(#159b81 0 '+health+'%, #e16b66 '+health+'% '+(health+unreachable/devices.length*100)+'%, #e4b65a 0 100%)':'#e5e9ec'}}><div><strong>{health}%</strong><span>Online</span></div></div>
 <div className="healthRows">{[['Online',online,'green'],['Unreachable',unreachable,'red'],['Unknown / error',other,'amber']].map(([n,v,c])=><div key={n}><span><i className={'dot '+c}/>{n}</span><strong>{v}</strong></div>)}</div></section></div>
 <section className="panel"><div className="panelHead"><div><h2>Device inventory</h2><p>Latest device status across your network</p></div><button className="textButton" onClick={()=>navigate('Devices')}>View all devices <Icon name="chevron" size={16}/></button></div>{table(devices.slice(0,5))}</section>
 <section className="panel"><div className="panelHead"><div><h2>Open incidents</h2><p>Issues requiring operational review</p></div><button className="textButton" onClick={()=>navigate('Incidents')}>View incidents <Icon name="chevron" size={16}/></button></div>{incidentList(active.slice(0,4))}</section>
 </>}
 {page==='Devices'&&<section className="panel"><div className="panelHead"><div><h2>Device inventory</h2><p>{visible.length} devices</p></div><div className="tools"><div className="search"><Icon name="search" size={17}/><input placeholder="Search devices" value={search} onChange={e=>setSearch(e.target.value)}/></div><select value={filter} onChange={e=>setFilter(e.target.value)} aria-label="Filter status"><option value="all">All statuses</option>{['online','unreachable','unknown','monitoring_error'].map(s=><option key={s} value={s}>{label(s)}</option>)}</select></div></div>{table(visible)}</section>}
 {page==='Incidents'&&<section className="panel"><div className="panelHead"><div><h2>Incident register</h2><p>{incidents.length} recorded incidents</p></div><select value={filter} onChange={e=>setFilter(e.target.value)} aria-label="Filter incidents"><option value="all">All statuses</option>{['open','monitoring','resolved'].map(s=><option key={s} value={s}>{label(s)}</option>)}</select></div>{incidentList(incidents.filter(i=>filter==='all'||i.status===filter))}</section>}
 {page==='Monitoring'&&<><section className="panel"><div className="panelHead"><div><h2>Response time history</h2><p>Average RTT across monitored devices</p></div>{period}</div><div className="chartStat"><strong>{avg}</strong><span>ms average RTT</span></div><Chart points={points} hours={hours}/></section><section className="panel"><div className="panelHead"><div><h2>Recent measurements</h2><p>Average packet loss {loss}% · {points.length} checks in view</p></div></div><div className="tablewrap"><table><thead><tr><th>Device</th><th>Checked</th><th>Status</th><th>RTT</th><th>Packet loss</th></tr></thead><tbody>{points.slice(-30).reverse().map(p=><tr key={p.id}><td>{devices.find(d=>d.id===p.device_id)?.name||p.device_id}</td><td>{ago(p.measured_at)}</td><td><Badge status={p.status}/></td><td>{p.response_time_ms??'—'}{p.response_time_ms!==null?' ms':''}</td><td>{p.packet_loss??'—'}{p.packet_loss!==null?'%':''}</td></tr>)}</tbody></table>{!points.length&&<p className="empty">No measurements yet.</p>}</div></section></>}
 </>}
 <footer><span>{loading?'Loading workspace…':updated?'Updated '+updated.toLocaleTimeString(): 'Waiting for API'}</span><button className="textButton" onClick={()=>void load()}><Icon name="refresh" size={15}/> Refresh</button>{!meta?.demo&&sessionStorage.getItem('netops_token')&&<button className="textButton" onClick={()=>{sessionStorage.removeItem('netops_token');setLogin(true)}}><Icon name="logout" size={15}/> Sign out</button>}</footer>
 </div></main>
 {modal&&<div className="overlay" onMouseDown={e=>{if(e.target===e.currentTarget)setModal(null)}}><div className="dialog" role="dialog" aria-modal="true" aria-label="Device details"><div className="dialogHead"><h2>{modal==='new'?'Add device':modal==='edit'?'Edit device':'Device details'}</h2><button className="iconButton" onClick={()=>setModal(null)} aria-label="Close"><Icon name="close"/></button></div>
 {error&&<p className="error">{error}</p>}
 {modal==='detail'&&selected?<><div className="detailTitle"><span className="deviceIcon"><Icon name={kindIcon(selected.device_type)}/></span><strong>{selected.name}</strong><Badge status={selected.status}/></div><dl>{[['IP address',selected.ip_address],['Type',selected.device_type],['Operating system',selected.operating_system],['Location',selected.location],['Last checked',ago(selected.last_checked)],['Response time',selected.response_time_ms===null?'—':selected.response_time_ms+' ms']].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v||'—'}</dd></div>)}</dl><div className="actions"><button className="danger" disabled={busy} onClick={()=>{if(confirm('Delete '+selected.name+' and its monitoring history?'))void action(async()=>{await api('/devices/'+selected.id,{method:'DELETE'});setModal(null)})}}><Icon name="trash" size={16}/> Delete</button><button className="secondary" disabled={busy} onClick={()=>void action(async()=>{const d=await api<Device>('/devices/'+selected.id+'/check',{method:'POST'});setSelected(d)})}>Check now</button><button className="primary" onClick={()=>openForm(selected)}>Edit</button></div></>:<form onSubmit={submit} className="deviceForm">
 {([['name','Device name'],['ip_address','IP address'],['operating_system','Operating system'],['location','Location']] as const).map(([key,title])=><label key={key}>{title}<input required={key!=='operating_system'} value={form[key]} onChange={e=>setForm({...form,[key]:e.target.value})}/></label>)}
 <label>Device type<select value={form.device_type} onChange={e=>setForm({...form,device_type:e.target.value})}>{kinds.map(k=><option key={k}>{k}</option>)}</select></label>
 <div className="actions"><button type="button" className="secondary" onClick={()=>setModal(null)}>Cancel</button><button className="primary" disabled={busy}>{modal==='new'?'Create device':'Save changes'}</button></div></form>}
 </div></div>}
 </div>
}
export default App
