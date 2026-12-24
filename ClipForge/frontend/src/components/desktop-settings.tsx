"use client";
import {useState,useEffect} from "react";
import {useRouter} from "next/navigation";
import {api,desktop} from "@/lib/api";
import {useApi} from "@/lib/hooks";
import {fmtBytes} from "@/lib/format";

type Preferences={profile:string;niche:string;interval:number;discovery:boolean;output:string;setup:boolean;model_dir:string};
export type State={preferences:Preferences;state:string;notice:string;api:string;youtube:boolean;qwen:boolean;download:{state:string;bytes:number;size:number}};
type Storage={usage:Record<string,number>;free:number;sources:{id:string;title:string}[]};
type Native={startup:boolean;agent:boolean;tray:boolean;close:string};
type Bridge={postMessage:(v:unknown)=>void;addEventListener:(name:string,cb:(v:MessageEvent)=>void)=>void;removeEventListener:(name:string,cb:(v:MessageEvent)=>void)=>void};
function bridge(){return (window as unknown as {chrome?:{webview?:Bridge}}).chrome?.webview}
function send(action:string,value?:unknown){bridge()?.postMessage({action,value})}
function Info({data}:{data:Record<string,string>}){
 return <div className="d-info">{Object.entries(data).map(([k,v])=><div key={k}><small>{k}</small><div>{v}</div></div>)}</div>
}
export function Welcome(){
 const status=useApi<State>(desktop?"/studio/status":null);
 const details=useApi<Record<string,string>>(status.data&&!status.data.preferences.setup?"/studio/diagnostics":null);
 const router=useRouter(),[err,setErr]=useState("");
 if(!status.data||status.data.preferences.setup)return null;
 async function finish(custom:boolean){
   try{await api.post("/studio/preferences",{setup:true});await status.reload();if(custom)router.push("/settings")}
   catch(e){setErr((e as Error).message)}
 }
 return <div className="desk fixed inset-0 z-50 grid place-items-center overflow-auto bg-black/80 p-5">
 <section role="dialog" aria-modal="true" className="max-w-xl"><div className="d-row"><span className="sc-mark"/><h1 className="text-xl font-semibold">Welcome to ClipScout AI</h1></div>
 <p>Balanced uses the available hardware automatically. Your clips stay on this PC. No API key is needed for local clipping.</p>
 {details.data?<Info data={Object.fromEntries(Object.entries(details.data).filter(([key])=>["CPU","RAM","GPU","Free disk","Encoder","Whisper","Local review","FFmpeg"].includes(key)))}/>:<p>{details.error||"Checking your hardware…"}</p>}
 <p>Exports go to {status.data.preferences.output}. Optional Qwen review needs a 1.11 GB download if missing.</p>
 <div className="d-row"><button className="primary" onClick={()=>finish(false)}>Use Recommended Settings</button><button onClick={()=>finish(true)}>Customize Settings</button></div>
 {err&&<p role="alert">{err}</p>}</section></div>
}

export function DesktopSettings(){
 const app=useApi<State>("/studio/status",3000),diag=useApi<Record<string,string>>("/studio/diagnostics"),disk=useApi<Storage>("/studio/storage");
 const [native,setNative]=useState<Native>(),[changes,change]=useState<Partial<Preferences>>({}),[key,setKey]=useState(""),[msg,message]=useState("");
 const [selected,select]=useState("");
 useEffect(()=>{
   const b=bridge();
   function listener(e:MessageEvent){if(e.data.prefs)setNative(e.data.prefs);if(e.data.notice)message(e.data.notice)}
   b?.addEventListener("message",listener);send("get");
   return ()=>b?.removeEventListener("message",listener)
 },[]);
 const s=app.data;
 if(!s)return <p>{app.error||"Reading desktop settings…"}</p>;
 const p={...s.preferences,...changes},d=s.download;
 async function execute(work:()=>Promise<unknown>,success=""){
   message("Working…");try{await work();await app.reload();message(success)}catch(e){message((e as Error).message)}
 }
 function save(){void execute(async()=>{
   if(key.trim()){await api.put("/settings",{ai:{youtube_api_key:key.trim()}});setKey("")}
   const prefs=await api.post<Preferences>("/studio/preferences",changes);
   const old=JSON.parse(localStorage.getItem("scout.defaults")||"{}");
   localStorage.setItem("scout.defaults",JSON.stringify({...old,output:prefs.output,profile:prefs.profile}));
   change({});
 },"Desktop preferences saved.")}
 function clean(kind:string,id=""){
   if(!confirm("Remove "+kind+"? This cannot be undone. Removing a downloaded source prevents future editing of its project. Exports stay on disk."))return;
   void execute(async()=>{const r=await api.post<{removed:number}>("/studio/cleanup",{confirmed:true,kind,id});await disk.reload();select("");if(!r.removed)throw Error("No eligible files to remove.")},"Cleanup complete.")
 }
 return <div className="desk">
 <section><h2>Desktop &amp; processing</h2>
 <p>These defaults apply to Quick Clip and Automatic Agent. Advanced Settings can override them per video.</p>
 <div className="d-row">{[["fast","Eco"],["balanced","Balanced"],["quality","Quality"]].map(([id,label])=><button key={id} aria-pressed={p.profile===id} onClick={()=>change({...changes,profile:id})}>{label}</button>)}</div>
 <p>{{fast:"Lower CPU limits, smaller speech batches, fewer tracking samples. Accuracy may decrease.",balanced:"Recommended · automatic acceleration and five tracking samples per second.",quality:"More speech search and eight tracking samples per second. Takes longer."}[p.profile]}</p>
 <label>Export folder<input value={p.output} onChange={e=>change({...changes,output:e.target.value})}/></label>
 <details><summary>Optional integrations &amp; models</summary>
 <label>YouTube Data API key · {s.youtube?"saved":"optional"}<input type="password" autoComplete="off" value={key} onChange={e=>setKey(e.target.value)} placeholder="Only needed for niche searches"/></label>
 <label><input type="checkbox" checked={p.discovery} onChange={e=>change({...changes,discovery:e.target.checked})}/> Discover videos while the agent is running</label>
 <label>Search interval in minutes (30–1440)<input type="number" min="30" max="1440" value={p.interval} onChange={e=>change({...changes,interval:Number(e.target.value)})}/></label>
 <label>Optional Qwen storage folder<input value={p.model_dir} placeholder="Default local model folder" onChange={e=>change({...changes,model_dir:e.target.value})}/></label>
 <p>Save a new folder before downloading. Existing models stay where they are. Qwen uses 1.11 GB plus temporary space.</p>
 {s.qwen?<button onClick={()=>clean("model")}>Remove optional Qwen model</button>:<div className="d-row">
 <button disabled={changes.model_dir!==undefined} onClick={()=>execute(()=>api.post("/studio/model/"+(d.state==="downloading"?"pause":"download")))}>{d.state==="downloading"?"Pause download":"Download / resume Qwen"}</button>
 {d.state} · {fmtBytes(d.bytes)} / {fmtBytes(d.size)}</div>}</details>
 <button onClick={save} className="primary">Save desktop preferences</button>
 {native&&<details><summary>Windows startup &amp; tray</summary>
 {([["startup","Launch ClipScout AI when Windows starts"],["agent","Automatically start the clipping agent after login"],["tray","Minimize to tray"]] as const).map(([k,label])=><label key={k}><input type="checkbox" checked={native[k]} disabled={k==="agent"&&!native.startup} onChange={e=>send(k,e.target.checked)}/> {label}</label>)}
 <label>When closing during processing<select value={native.close} onChange={e=>send("close",e.target.value)}><option value="ask">Ask every time</option><option value="hide">Continue in tray</option><option value="exit">Stop and exit</option></select></label></details>}</section>
 <section><h2>Application health</h2>{diag.data?<Info data={diag.data}/>:<p>{diag.error||"Checking components…"}</p>}
 <div className="d-row"><button onClick={()=>execute(async()=>{await api.post("/system/redetect");await diag.reload()},"Checks finished.")}>Run diagnostics</button>
 {native&&<><button onClick={()=>send("repair")}>Repair application</button><button onClick={()=>send("logs")}>Open logs</button></>}
 <button disabled={!diag.data} onClick={()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(diag.data,null,2)],{type:"application/json"}));a.download="ClipScout-diagnostics.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}}>Export diagnostic report</button></div></section>
 <section><h2>Local storage</h2>
 {disk.data?<><Info data={Object.fromEntries(Object.entries({...disk.data.usage,Available:disk.data.free}).map(([k,v])=>[k,fmtBytes(v)]))}/>
 <div className="d-row">{native&&<><button onClick={()=>send("storage")}>Open storage folder</button><button onClick={()=>send("exports")}>Open exports</button></>}
 <button onClick={()=>clean("temporary")}>Clear old render files</button><button onClick={()=>clean("cache")}>Clear tracking cache</button></div>
 {!!disk.data.sources.length&&<div className="d-row"><select aria-label="Downloaded video" value={selected} onChange={e=>select(e.target.value)}><option value="">Select a downloaded source</option>{disk.data.sources.map(x=><option value={x.id} key={x.id}>{x.title} · {x.id}</option>)}</select>
 <button disabled={!selected} onClick={()=>clean("source",selected)}>Remove download</button></div>}</>:<p>{disk.error||"Measuring storage…"}</p>}</section>
 {msg&&<button className="d-alert" role="status" onClick={()=>message("")}>{msg} ×</button>}
 </div>
}
