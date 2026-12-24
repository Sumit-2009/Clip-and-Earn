"use client";
import Link from "next/link";
import { useState } from "react";
import { Bot, ShieldCheck } from "lucide-react";
import { useApi } from "@/lib/hooks";
import { api } from "@/lib/api";
import { type State } from "@/components/desktop-settings";

type Item = {id:string;title:string;status:string;run:string;message:string;attempts:number};
export default function Agent(){
 const state=useApi<State>("/studio/status",3000), queue=useApi<Item[]>("/studio/queue",3000);
 const [source,setSource]=useState(""),[niche,setNiche]=useState<string>(),[msg,setMsg]=useState(""),[working,setWorking]=useState(false);
 const s=state.data;
 async function action(action:string,url="",authorized=false){
   if(working)return;
   setWorking(true);setMsg("");
   try{
     if(niche!==undefined && ["save","start","discover"].includes(action)){
       await api.post("/studio/preferences",{niche:niche.trim()});
       setNiche(undefined);
     }
     if(action!=="save") await api.post("/studio/agent",{action,source:url,authorized});
     if(action==="add"&&url===source)setSource("");
     await Promise.all([state.reload(),queue.reload()]);
   }catch(e){setMsg((e as Error).message)}finally{setWorking(false)}
 }
 return <div className="desk mx-auto max-w-5xl px-5 py-9 md:px-10">
 <div className="d-row"><Bot size={26} color="#aa89ff"/><h1 className="text-2xl font-semibold">Automatic Agent</h1><strong className="d-badge">{s?.state??"Connecting"}</strong></div>
 <p>Process approved videos one at a time. Keep ClipScout open or in the tray.</p>
 <section><div className="d-row">
 {s?.state!=="running"?<button className="primary" disabled={!s||working} onClick={()=>action(s?.state==="paused"?"resume":"start")}>{s?.state==="paused"?"Resume":"Start agent"}</button>:<button disabled={working} onClick={()=>action("pause")}>Pause after this job</button>}
 <button disabled={!s||working||s.state==="stopped"} onClick={()=>action("stop")}>Stop agent</button>
 <Link href="/history">Processing history</Link>
 </div>
 {s?.notice&&<p>{s.notice}</p>}
 <label>Discovery niche<input maxLength={90} placeholder="Gaming, interviews, education…" value={niche??s?.preferences.niche??""} onChange={e=>setNiche(e.target.value)}/></label>
 <div className="d-row"><button disabled={!niche?.trim()||working} onClick={()=>action("save")}>Save niche</button>
 {s?.preferences.discovery?<><button disabled={working||s.state!=="running"} onClick={()=>action("discover")}>Search now</button>{s.api}</>:<Link href="/settings">Set up optional YouTube discovery</Link>}</div>
 </section>
 <section><div className="d-row"><ShieldCheck color="#ab91ff" size={19}/><h2>Approved sources</h2></div>
 <p>Queue only videos you can retrieve and edit. Search results need your approval. A matching local download is reused automatically.</p>
 <form className="d-row" onSubmit={e=>{e.preventDefault();void action("add",source,true)}}><input aria-label="Authorized YouTube URL" placeholder="Paste an authorized YouTube link" value={source} onChange={e=>setSource(e.target.value)}/><button className="primary" disabled={!source.trim()||working}>Approve &amp; queue</button></form></section>
 {(msg||state.error||queue.error)&&<p role="alert">{msg||state.error||queue.error}</p>}
 <h2>Queue &amp; activity</h2>
 {queue.data?.length===0&&<p>Ready for your first approved video.</p>}
 {queue.data?.map(r=><section key={r.id}><div className="d-row"><b className="min-w-0 flex-1 break-words">{r.title}</b><strong className="d-badge">{r.status}</strong></div>
 <p>youtu.be/{r.id} · {r.attempts} attempts {r.message}</p><div className="d-row">
 {["review","dismissed","failed","stopped"].includes(r.status)&&<button disabled={working} onClick={()=>action(r.status==="failed"?"retry":"add","youtu.be/"+r.id,true)}>{r.status==="failed"?"Retry":"Approve & queue"}</button>}
 {["review","queued"].includes(r.status)&&<button onClick={()=>action("dismiss","youtu.be/"+r.id)}>Dismiss</button>}
 {r.run&&<Link href={"/results/"+r.run}>View run</Link>}</div></section>)}
 </div>
}
