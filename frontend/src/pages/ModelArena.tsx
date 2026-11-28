import {useEffect, useState} from "react";
import Markdown from "react-markdown";
import {api} from "../lib/api";
import {useResource} from "../lib/resource";
import {Details, Empty, Notice, PageTitle, PanelHeading, modelName, ms, number, percent} from "../components";
import type {ArenaResult, ArenaSession, ArenaSettings} from "../types";

const models = ["qwen2.5:1.5b", "qwen2.5:3b", "qwen2.5:7b"];
const label = (status: string) => status.replaceAll("_", " ");

function ResultCards({results}: {results: ArenaResult[]}) {
  return <div className="arena-results">{results.map((result, index) => {
    const metrics = result.metrics;
    const gpu = metrics?.resource?.hardware;
    return <section className="surface" key={result.model + index}>
      <PanelHeading title={modelName(result.model)} detail={label(result.status)}/>
      {result.reason && <p className="muted arena-copy">{result.reason}</p>}
      <div className="arena-copy markdown">{result.response === null
        ? <p className="muted">No response text available.</p> : <Markdown skipHtml>{result.response}</Markdown>}</div>
      {metrics ? <div className="arena-metrics"><Details items={[
        ["Wall time", ms(metrics?.latency_ms)], ["Queue time", ms(metrics?.delivery?.queue_ms)],
        ["Model load", ms(metrics?.load_ms)], ["Generation", ms(metrics?.generation_ms)],
        ["First content", ms(metrics?.delivery?.ttft_ms)],
        ["Output tokens", number(metrics?.output_tokens)], ["Input tokens", number(metrics?.input_tokens)],
        ["Throughput (tokens/s)", number(metrics?.tokens_per_second, 1)],
        ["Finish", metrics?.done_reason], ["Cache", metrics?.cache_status],
        ["Before dispatch", gpu?.state],
        ["GPU temperature", gpu?.temperature_c == null ? null : number(gpu.temperature_c) + " C"],
        ["Free VRAM (MiB)", number(gpu?.free_mib)],
        ["Resident models", gpu?.resident?.map(item => modelName(item.model)).join(", ")],
        ["After generation", metrics?.resource?.hardware_after?.state], ["Measured at", result.timestamp],
        ["Reference score", result.scoring?.matched == null ? "Unavailable"
          : (result.scoring.matched ? "Match" : "No match") + " / " + label(result.scoring.method)],
      ]}/></div> : <p className="arena-copy muted">No measurements recorded.</p>}
    </section>;
  })}</div>;
}

function Recorded() {
  const experiments = useResource(api.arenaExperiments);
  const [selected, setSelected] = useState("held-out");
  const [question, setQuestion] = useState("");
  const data = experiments.data;
  const report = data?.aggregates.find(item => item.id === selected);
  const probe = data?.probes.find(item => item.id === selected);
  const pair = data?.held_out_pairs.find(item => item.question_id === question) ?? data?.held_out_pairs[0];
  return <>
    {experiments.error && <Notice message={experiments.error} retry={experiments.refresh}/>}
    <section className="surface">
      <PanelHeading title="Recorded experiments" detail="Read-only historical evidence from saved benchmark reports and integration traces."/>
      <div className="arena-copy"><label>Experiment<select value={selected} onChange={event => setSelected(event.target.value)}>
        {data?.aggregates.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        {data?.probes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label></div>
      {report && <>
        <Details items={[
          ["Evaluation split", report.kind === "held_out" ? "Held-out test" : report.kind === "validation" ? "Validation" : "Pilot"],
          ["Coverage", report.kind === "held_out" && report.evaluation_status !== "complete" ? "Incomplete held-out evaluation" : "Historical run"],
          ["Question count", number(report.samples)],
          ["Generations", report.completed_generations == null ? null : number(report.completed_generations) + " of " + number(report.scheduled_generations)],
          ["Latency boundary", report.latency_label],
        ]}/>
        <p className="arena-copy muted">{report.methodology} Aggregate rows may represent routing policies.</p>
        <div className="table-wrap" tabIndex={0} role="region" aria-label="Recorded aggregate metrics"><table>
          <thead><tr><th>Policy or model</th><th>Accuracy</th><th>Mean latency</th><th>Samples</th></tr></thead>
          <tbody>{report.rows.map(row => <tr key={row.name}><td>{row.name}</td><td>{percent(row.accuracy)}</td>
            <td>{ms(row.latency_ms)}</td><td>{number(row.samples)}</td></tr>)}</tbody>
        </table></div>
      </>}
      {probe && <p className="arena-copy muted">{probe.split} / {number(probe.rows.length)} saved record(s). Observations are independent of model comparisons.</p>}
    </section>
    {probe && (probe.rows.length ? <ResultCards results={probe.rows}/> : <Empty title="No saved probe rows">This local artifact is unavailable.</Empty>)}
    {selected === "held-out" && pair && <section className="surface">
      <PanelHeading title="Paired generations" detail="Same held-out question ID and frozen generation fingerprint across all three models."/>
      <div className="arena-copy"><label>Recorded question<select value={pair.question_id} onChange={event => setQuestion(event.target.value)}>
        {data?.held_out_pairs.map(item => <option key={item.question_id} value={item.question_id}>
          {item.dataset} / {item.question_id.slice(0, 8)}</option>)}
      </select></label></div>
      <ResultCards results={pair.results}/>
    </section>}
  </>;
}

export default function ModelArena() {
  const hardware = useResource(api.resources);
  const history = useResource(api.arenaHistory);
  const [tab,setTab] = useState("live");
  const [selected,setSelected] = useState(models.slice(0,2));
  const [prompt,setPrompt] = useState("");
  const [reference,setReference] = useState("");
  const [limit,setLimit] = useState("64");
  const [temperature,setTemperature] = useState("0");
  const [session,setSession] = useState<ArenaSession>();
  const [issue,setIssue] = useState("");
  const [busy,setBusy] = useState(false);
  const safe = ["normal", "watch"].includes(hardware.data?.state ?? "");
  const valid = selected.length >= 2 && !!prompt.trim();
  const running = session?.status === "running";
  useEffect(() => {
    if (!running || !session) return;
    const controller = new AbortController();
    const id = session.id;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const updated = await api.arenaSession(id, controller.signal);
        if (controller.signal.aborted) return;
        setSession(updated);
        if (updated.status === "running") timer = setTimeout(poll, 850);
        else {history.refresh(); hardware.refresh();}
      } catch (error) {
        if (!controller.signal.aborted) setIssue((error as Error).message);
      }
    }
    timer = setTimeout(poll, 850);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [running, session?.id, history.refresh, hardware.refresh]);

  async function perform(operation: () => Promise<ArenaSession>) {
    setBusy(true); setIssue("");
    try {setSession(await operation()); history.refresh();}
    catch (error) {setIssue((error as Error).message);}
    finally {setBusy(false);}
  }

  async function create(start: boolean) {
    const settings: ArenaSettings = {models:selected,prompt,max_output_tokens:Number(limit),
      temperature:Number(temperature),reference:reference.trim() || null};
    await perform(async () => {
      const draft = await api.arenaCreate(settings);
      setSession(draft);
      return start ? api.arenaAction(draft.id,"start") : draft;
    });
  }

  return <>
    <PageTitle title="Model Arena" description="Compare local models with shared settings or review recorded experiments."/>
    <div className="arena-actions" aria-label="Arena view">
      {[["live","New comparison"],["recorded","Recorded experiments"],["history","Comparison history"]].map(([id,title]) =>
        <button key={id} type="button" className={"button " + (tab === id ? "primary" : "")}
          aria-pressed={tab === id} onClick={() => setTab(id)}>{title}</button>)}
    </div>
    {tab === "recorded" ? <Recorded/> : <>
      {issue && <Notice message={issue}/>}
      {tab === "live" && <>
        {!safe && <Notice message={hardware.data?.state === "paused" || hardware.data?.state === "stopped"
          ? "Live comparisons are blocked for thermal safety. Recorded experiments and saved comparisons remain available."
          : "Live comparisons require a current admissible hardware sample."} retry={hardware.refresh}/>}
        <section className="surface glass"><PanelHeading title="Comparison configuration" detail="Models run sequentially. Cache, fallback and cascading are disabled."/>
          <form className="arena-copy arena-form" onSubmit={event => {event.preventDefault(); if (safe && valid) void create(true);}}>
            <label>Shared prompt<textarea value={prompt} aria-label="Shared prompt" maxLength={8000} required
              onChange={event => setPrompt(event.target.value)}/></label>
            <fieldset><legend>Models</legend><div className="arena-actions">{models.map(model =>
              <label className="check" key={model}><input type="checkbox" checked={selected.includes(model)}
                onChange={event => setSelected(previous => event.target.checked
                  ? models.filter(item => previous.includes(item) || item === model) : previous.filter(item => item !== model))}/>
                {modelName(model)}</label>)}</div></fieldset>
            <div className="advanced-grid">
              <label>Maximum output tokens<input type="number" required min={1} max={1024} value={limit} onChange={event => setLimit(event.target.value)}/></label>
              <label>Temperature<input type="number" required min={0} max={2} step="0.1" value={temperature} onChange={event => setTemperature(event.target.value)}/></label>
            </div>
            <label>Reference answer (optional)<textarea value={reference} maxLength={8000} onChange={event => setReference(event.target.value)}/></label>
            <p className="muted">Reference scoring uses a case-sensitive exact match after trimming outer whitespace.</p>
            <div className="arena-actions">
              <button type="submit" className="button primary" disabled={!safe || !valid || busy || running}>Run comparison</button>
              <button type="button" className="button" disabled={!valid || busy || running}
                onClick={event => {if(event.currentTarget.form?.reportValidity()) void create(false);}}>Save draft</button>
            </div>
          </form>
        </section>
      </>}
      {tab === "history" && <section className="surface">
        <PanelHeading title="Comparison history" detail="Latest saved comparisons in this gateway"/>
        {history.error && <Notice message={history.error} retry={history.refresh}/>}
        <div className="arena-copy arena-actions">{history.data?.map(item =>
          <button type="button" key={item.id} className="button" onClick={() => void perform(() => api.arenaSession(item.id))}>
            {new Date(item.created).toLocaleString()} / {label(item.status)}</button>)}
          {history.data?.length === 0 && <p className="muted">No saved comparisons yet.</p>}
        </div>
      </section>}
      {session && <section className="surface">
        <PanelHeading title="Comparison results" detail={label(session.status) + " / " + number(session.settings.max_output_tokens) + " output tokens per model"}/>
        <div className="arena-copy arena-actions">
          {running && <button type="button" className="button" disabled={busy || session.cancel_requested}
            onClick={() => void perform(() => api.arenaAction(session.id,"cancel"))}>
            {session.cancel_requested ? "Cancellation requested" : "Cancel comparison"}</button>}
          {session.status === "created" && <button type="button" className="button" disabled={!safe || busy}
            onClick={() => void perform(() => api.arenaAction(session.id,"start"))}>Run saved draft</button>}
          {["csv","json"].map(format => <a key={format} className="button" download
            href={"/api/v1/comparisons/" + session.id + "/export?format=" + format}>Export {format.toUpperCase()}</a>)}
        </div>
        <p className="arena-copy muted">Model load and residency can differ between attempts. Wall time includes loading and gateway work.</p>
        <ResultCards results={session.results}/>
      </section>}
    </>}
  </>;
}
