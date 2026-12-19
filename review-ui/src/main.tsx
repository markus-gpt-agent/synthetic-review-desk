import React, {useEffect, useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";

type Item = {id:string; subject:string; body:string; currency:string|null; owner:string; status:string; team:string; rule:string|null; reason:string; routed_by:string; copies:number};
type Conflict = {id:string; changes:Record<string,{original:string|number|null;incoming:string|number|null}>};
type Queue = {items:Item[]; conflicts:Conflict[]; summary:{received:number; duplicates:number; triage:number}; query:string};
async function request<T>(path:string, data?:object):Promise<T> {
  const response = await fetch("/api/" + path, data === undefined ? {} : {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)
  });
  if (!response.ok) throw new Error((await response.json()).error || "Request failed");
  return response.json();
}

function DocumentRow({item, busy, assign}:{item:Item; busy:boolean; assign:(id:string,team:string)=>void}) {
  const [team,setTeam] = useState("");
  const triage = item.routed_by === "fallback";
  return <article>
    <header><span className={triage ? "pill attention" : "pill"}>{triage ? "Needs triage" : item.rule ? "Rule matched" : "Reviewer assigned"}</span><code>{item.id}</code></header>
    <h2>{item.subject}</h2><p>{item.body}</p>
    <dl><dt>Routing reason</dt><dd>{item.rule ? "Matched the “"+item.rule+"” rule." : triage ? "No routing rule matched. No model was called." : item.reason}</dd>
    <dt>Current owner</dt><dd>{item.owner}</dd>
    <dt>Approval</dt><dd>{item.status.replaceAll("_"," ")}</dd>
    {item.copies > 0 && <><dt>Duplicate intake</dt><dd>{item.copies} linked copy excluded from the queue.</dd></>}</dl>
    {triage && <form onSubmit={e=>{e.preventDefault();assign(item.id,team)}}>
      <label>Assign to team<select value={team} onChange={e=>setTeam(e.target.value)} required><option value="">Choose team</option>
      <option value="finance">Finance</option><option value="legal">Legal</option><option value="bizops">BizOps</option></select></label>
      <button disabled={busy || !team}>Assign team</button></form>}
  </article>;
}

function Desk(){
  const [queue,setQueue]=useState<Queue|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [onlyTriage,setOnlyTriage]=useState(false);
  async function load(){setQueue(await request<Queue>("queue"))}
  async function perform(action:()=>Promise<void>){
    setBusy(true); setError(""); setNotice("");
    try { await action() } catch(e){setError(e instanceof Error ? e.message : "Desk unavailable")}
    finally {setBusy(false)}
  }
  useEffect(()=>{void perform(load)},[]);
  function assign(id:string,team:string){void perform(async()=>{
    const result=await request<{status:string}>("assign",{id,team});
    await load();setNotice("Assigned to "+team+". Approval status: "+result.status.replaceAll("_"," ")+".");
  })}
  function replay(){void perform(async()=>{
    const r=await request<{already_seen:number;new:number}>("intake",{});
    await load();setNotice(r.already_seen+" repeat events ignored. "+r.new+" new queue items.");
  })}
  function correction(){void perform(async()=>{
    await request("correction",{});
    await load();setNotice("Correction held for review. The original and its approval status are unchanged.");
  })}
  const items=queue?.items.filter(x=>!onlyTriage || x.routed_by==="fallback");
  return <main><div className="brand">Operations / Stockholm showcase</div>
    <div className="title"><div><h1>Intake review desk</h1><p>Synthetic document intake · Local session</p></div><div><button disabled={busy} onClick={replay}>Replay sample intake</button>{" "}<button disabled={busy} onClick={correction}>Send sample correction</button></div></div>
    {error && <aside role="alert">{error} <button disabled={busy} onClick={()=>void perform(load)}>Reload queue</button></aside>}
    <div role="status">{notice || (busy ? "Loading…" : "")}</div>
    {queue && <>
    {queue.conflicts.length > 0 && <section aria-label="Intake conflicts" className="conflicts">
      <h2>Correction needs review</h2>
      {queue.conflicts.map(({id,changes},i)=>{
        const original=queue.items.find(item=>item.id===id);
        const cols=["original","incoming"] as const;
        const fields=Object.entries(changes).sort(([a],[b])=>a==="amount" ? -1 : b==="amount" ? 1 : a.localeCompare(b));
        return <article className="conflict" key={id+":"+i}>
          <header><code>{id}</code><strong className="pill attention">Approval blocked</strong></header>
          <p>Same intake ID, changed content. The original is unchanged.</p>
          <div className="comparison">{cols.map(col=><div key={col}>
            <h3>{col==="original" ? "Original kept" : "Incoming correction"}</h3>
            <dl>{fields.map(([field,change])=>{
              const value=change[col];
              const currency=changes.currency ? changes.currency[col] : original?.currency;
              return <React.Fragment key={field}><dt>{field==="amount" ? "Amount" : field.replaceAll("_"," ")}</dt>
                <dd>{typeof value==="number" ? new Intl.NumberFormat("en").format(value) : String(value ?? "—")}{field==="amount" && value!==null && typeof currency==="string" && currency ? " "+currency : ""}</dd>
              </React.Fragment>
            })}</dl>
          </div>)}</div>
          {original && <p className="original-state">Original status: {original.status.replaceAll("_"," ")}.</p>}
        </article>
      })}</section>}
    <section aria-label="SQL queue summary" className="metrics">
    {Object.entries({"Intake records":queue.summary.received,"Linked duplicates":queue.summary.duplicates,"Awaiting triage":queue.summary.triage}).map(([key,val])=><div key={key}><strong>{val}</strong><span>{key}</span></div>)}</section>
    <details><summary>Read-only SQL summary</summary><pre>{queue.query}</pre></details>
    <section><div className="toolbar"><h2>Review queue</h2><label><input type="checkbox" checked={onlyTriage} onChange={e=>setOnlyTriage(e.target.checked)}/> Triage only</label></div>
    <p className="boundary">Reviewers assign a team. Requests involving money still require a separate authorized approver.</p>
    <div className="cards">{items?.map(item=><DocumentRow key={item.id} item={item} busy={busy} assign={assign}/>)}</div>
    {!items?.length && <p>No items await triage. Clear the filter to see assigned documents.</p>}</section></>}
  </main>
}
createRoot(document.getElementById("root")!).render(<Desk/>);
