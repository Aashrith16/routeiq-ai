import { useState } from "react";
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { useResource } from "../lib/resource";
import { Empty, Loading, Metric, Notice, PageTitle, PanelHeading, modelName, ms, number, percent } from "../components";
import type { Benchmark, Classifier, Comparison } from "../types";

const experimentalNames = new Set(["refined_ml", "ml", "Experimental ML"]);

const names: Record<string, string> = {
  day2_reference:"Day 2 router", refined_ml:"Refined ML", ml:"Trained router", rule:"Rule-based",
  random:"Seeded random", oracle:"Offline oracle",
};
function policyName(name: string) {
  if (name.startsWith("fixed_qwen")) return "Fixed " + modelName(name.slice(6)).replace("Qwen ", "");
  return names[name] ?? (name.startsWith("qwen2.5:") ? modelName(name) : name.replaceAll("_", " "));
}
const shades = ["var(--text)", "var(--muted)", "var(--chrome-dark)"];
const modelOrder = ["qwen2.5:1.5b", "qwen2.5:3b", "qwen2.5:7b"];

function ComparisonTable({run}: {run: Benchmark}) {
  const live = run.kind === "live_probe";
  const heldOut = run.kind === "held_out";
  return <div className="table-wrap" tabIndex={0} role="region" aria-label="Benchmark comparison">
    <table><thead><tr><th>{live ? "Probe" : "Policy"}</th>{live ? <th>Condition</th> : <th className="numeric">Answer accuracy</th>}
      {heldOut && <><th className="numeric">Strict success</th><th className="numeric">Observed tokens</th></>}
      <th className="numeric">{live ? "Client wall" : "Model latency"}</th>
      {live && <th className="numeric">Model load</th>}<th className="numeric">Samples</th></tr></thead>
      <tbody>{run.rows.map(row => <tr key={row.name} className={experimentalNames.has(row.name) ? "selected-row" : undefined}><td className="comparison-name">{policyName(row.name)}</td>
        {live ? <td>{row.condition ?? "—"}</td> : <td className="numeric tabular">{percent(row.accuracy)}</td>}
        {heldOut && <><td className="numeric tabular">{percent(row.strict_success)}</td><td className="numeric tabular">{number(row.observed_tokens)}</td></>}
        <td className="numeric tabular">{ms(row.latency_ms)}</td>{live && <td className="numeric tabular">{ms(row.load_ms)}</td>}
        <td className="numeric tabular">{number(row.samples)}</td></tr>)}</tbody></table>
  </div>;
}

function Tradeoff({rows, latencyLabel}: {rows: Comparison[]; latencyLabel: string}) {
  const data = rows.filter(row => row.accuracy != null && row.latency_ms != null).map(row => ({
    id: row.name, name: policyName(row.name), latency: row.latency_ms!, accuracy: row.accuracy! * 100,
  }));
  if (!data.length) return null;
  const lower = Math.max(0, Math.floor((Math.min(...data.map(row => row.accuracy)) - 5) / 5) * 5);
  const upper = Math.min(100, Math.ceil((Math.max(...data.map(row => row.accuracy)) + 5) / 5) * 5);
  return <section className="surface glass tradeoff">
    <PanelHeading title="Speed and quality" detail={latencyLabel + " against answer accuracy"}/>
    <div className="chart-area scatter-area" aria-label="Latency versus answer accuracy scatter plot">
      <ResponsiveContainer width="100%" height="100%"><ScatterChart margin={{top:12,right:18,bottom:18,left:8}}>
        <CartesianGrid stroke="var(--line)" strokeDasharray="3 5"/>
        <XAxis type="number" dataKey="latency" name="Latency" unit=" ms" tick={{fill:"var(--muted)",fontSize:12}} axisLine={false} tickLine={false}/>
        <YAxis type="number" dataKey="accuracy" name="Accuracy" unit="%" domain={[lower,upper]} width={47}
          tick={{fill:"var(--muted)",fontSize:12}} axisLine={false} tickLine={false}/>
        <Tooltip cursor={{stroke:"var(--chrome-dark)"}} content={({active,payload}) => {
          const point = payload?.[0]?.payload as (typeof data)[number] | undefined;
          return active && point ? <div className="chart-tooltip">{data.filter(row =>
            Math.abs(row.latency - point.latency) < 80 && Math.abs(row.accuracy - point.accuracy) < 2.5
          ).map(row => <div key={row.id}><strong>{row.name}</strong>
            <div>{number(row.accuracy,1)}% · {ms(row.latency)}</div></div>)}</div> : null;
        }}/>
        <Scatter data={data} fill="var(--text)" isAnimationActive={false} shape={point => {
          const {cx, cy, payload} = point as {cx: number; cy: number; payload:(typeof data)[number]};
          const experimental = experimentalNames.has(payload.id);
          const fixed = payload.id.startsWith("qwen") || payload.id.startsWith("fixed_") || payload.id.startsWith("Fixed ");
          const label = experimental ? payload.name : (payload.id.endsWith(":3b") || payload.id === "Fixed 3B") ? "3B baseline" : "";
          return <g>{experimental
            ? <path d={`M ${cx} ${cy-6} l 6 6 -6 6 -6 -6 Z`} fill="var(--accent)"/>
            : <circle cx={cx} cy={cy} r={5} fill={fixed ? "var(--text)" : "var(--chrome-dark)"} stroke={fixed ? "none" : "var(--muted)"}/>}
            {label && <text className="scatter-label" x={cx} y={cy - 12} textAnchor="middle"
              fill={experimental ? "var(--accent)" : "var(--text)"} fontSize={11}>{label}</text>}
          </g>;
        }}/>
      </ScatterChart></ResponsiveContainer>
    </div>
  </section>;
}

function Distributions({rows}: {rows: Comparison[]}) {
  const visible = rows.filter(row => Object.keys(row.selections).length);
  return <section className="surface distribution">
    <PanelHeading title="Model selections" detail="Share of evaluated requests by model"/>
    <div className="model-bars">
      {visible.map(row => {
        const total = Object.values(row.selections).reduce((sum, count) => sum + count, 0);
        return <div key={row.name}><div className="bar-label"><span>{policyName(row.name)}</span>
          <span className="tabular muted">{modelOrder.map(model => row.selections[model] ?? 0).join(" / ")}</span></div>
          <div className="bar-track stacked" aria-label={modelOrder.map(model => modelName(model) + " " + (row.selections[model] ?? 0)).join(", ")}>
            {modelOrder.map((model,i) => <span key={model} style={{width: total ? ((row.selections[model] ?? 0) / total * 100) + "%" : "0%",
              background: shades[i]}}/>)}</div>
        </div>;
      })}
      <div className="distribution-legend">{modelOrder.map((model,i) =>
        <span key={model}><i style={{background:shades[i]}}/>{modelName(model)}</span>)}</div>
    </div>
  </section>;
}

function ClassifierPanel({run}: {run: Benchmark}) {
  const [selected, setSelected] = useState(run.classifiers[0]?.name ?? "");
  const item: Classifier | undefined = run.classifiers.find(model => model.name === selected);
  if (!item) return null;
  const max = Math.max(1,...item.confusion.flat());
  return <>
    <details className="surface classifier-disclosure">
      <summary>Classifier comparisons <span className="muted">{run.classifiers.length} recorded configurations</span></summary>
      <PanelHeading title="Classifier evaluation" detail="Predicting the model-relative complexity label"/>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Classifier metrics">
        <table><thead><tr><th>Classifier</th><th className="numeric">Accuracy</th><th className="numeric">Macro F1</th>
          <th className="numeric">Weighted F1</th></tr></thead>
          <tbody>{run.classifiers.map(model => <tr key={model.name}><td>{model.name}</td>
            <td className="numeric tabular">{percent(model.accuracy)}</td><td className="numeric tabular">{number(model.macro_f1,3)}</td>
            <td className="numeric tabular">{number(model.weighted_f1,3)}</td></tr>)}</tbody></table>
      </div>
    </details>
    <section className="surface matrix-panel">
      <PanelHeading title="Confusion matrix" detail={percent(item.accuracy) + " accuracy · " + number(item.macro_f1, 3)
        + " macro F1 · Actual classes in rows"}
        action={<select aria-label="Confusion matrix classifier" value={selected} onChange={event => setSelected(event.target.value)}>
          {run.classifiers.map(model => <option key={model.name}>{model.name}</option>)}</select>}/>
      <div className="table-wrap matrix-wrap" tabIndex={0} role="region" aria-label="Confusion matrix">
        <table><thead><tr><th>Actual / predicted</th>{run.labels.map(label => <th key={label} className="numeric">{label}</th>)}</tr></thead>
          <tbody>{run.labels.map((label,i) => <tr key={label}><th scope="row">{label}</th>
            {(item.confusion[i] ?? []).map((count,j) => <td className="numeric tabular" key={j}
              style={{backgroundColor:"color-mix(in srgb, var(--accent) " + (count / max * 24) + "%, var(--panel))"}}>{count}</td>)}</tr>)}</tbody></table>
      </div>
    </section>
  </>;
}

function ProbeMetrics({title, values}: {title: string; values: Record<string, number | null>}) {
  if (!Object.keys(values).length) return null;
  return <section className="surface"><PanelHeading title={title}/>
    <dl className="details">{Object.entries(values).map(([name, value]) => <div key={name}>
      <dt>{name.replaceAll("_", " ")}</dt><dd>{name.endsWith("_ms") ? ms(value) : number(value)}</dd>
    </div>)}</dl>
  </section>;
}

function Day5Details({run}: {run: Benchmark}) {
  return <>
    {!!run.limitations?.length && <section className="surface">
      <PanelHeading title="Evaluation limitations"/>
      <ul className="details muted">{run.limitations.map(note => <li key={note}>{note}</li>)}</ul>
    </section>}
    {run.probes && <>
      <ProbeMetrics title="Cache correctness" values={run.probes.cache}/>
      {Object.entries(run.probes.cascading).map(([mode, values]) =>
        <ProbeMetrics key={mode} title={"Cascading / " + mode} values={values}/>)}
      {([["Live routing", run.probes.live], ["Cold and warm residency", run.probes.residency]] as const).map(([title, rows]) =>
        rows.length > 0 && <section className="surface" key={title}><PanelHeading title={title}/>
          <div className="table-wrap" role="region" tabIndex={0} aria-label={title}>
            <table><thead><tr>{["Model / policy", "Condition", "Client", "Gateway", "Load", "Router", "Tokens", "Answer"].map(label => <th key={label}>{label}</th>)}</tr></thead>
              <tbody>{rows.map((row, index) => <tr key={index}>
                <td>{policyName(row.mode)}</td><td>{row.condition ?? "?"}</td><td>{ms(row.client_ms)}</td>
                <td>{ms(row.gateway_ms)}</td><td>{ms(row.load_ms)}</td><td>{ms(row.routing_duration_ms)}</td>
                <td>{number(row.observed_tokens)}</td><td>{row.correct == null ? "?" : row.correct ? "Correct" : "Incorrect"}</td>
              </tr>)}</tbody></table>
          </div>
        </section>)}
    </>}
  </>;
}

export default function BenchmarkLab() {
  const {data, error, loading, refresh} = useResource(api.benchmarks);
  const [selected, setSelected] = useState("");
  const run = data?.find(item => item.id === selected) ?? data?.find(item => item.id === "day3") ?? data?.[0];
  return <>
    <PageTitle title="Benchmark lab" description="Review recorded experiments and compare routing quality with latency.">
      {run && <select aria-label="Benchmark run" value={run.id} onChange={event => setSelected(event.target.value)}>
        {data?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>}
    </PageTitle>
    {error && <Notice message={error} retry={refresh}/>}
    {loading && !run && <Loading label="Reading recorded benchmark artifacts…"/>}
    {run?.kind === "held_out" && !run.evaluation_status && <section className="surface"><Empty title="Held-out results pending">{run.methodology}</Empty></section>}
    {run && (run.kind !== "held_out" || run.evaluation_status) && <>
    {run.evaluation_status && <div className="surface glass metrics benchmark-metrics">
      <Metric label="Evaluation status" value={run.evaluation_status === "complete" ? "Complete" : "Partial"} detail="Held-out workload"/>
      <Metric label="Recorded generations" value={number(run.completed_generations)} detail={number(run.scheduled_generations) + " scheduled"}/>
      <Metric label="Common scored questions" value={number(run.reliable_samples)} detail={number(run.samples) + " questions with all three outcomes"}/>
    </div>}
    {!run.evaluation_status && <div className="surface glass metrics benchmark-metrics">
        <Metric label="Evaluation run" value={run.name} detail={(run.kind === "validation" || run.kind === "held_out") ? "Offline policy replay" : run.kind === "pilot" ? "Pilot evaluation" : "Live gateway measurements"}/>
        <Metric label={run.kind === "live_probe" ? "Recorded probes" : "Evaluation questions"} value={number(run.samples)}
          detail={run.kind === "live_probe" ? "Individual development checks" : "Shared cohort within this run"}/>
        <Metric label="Latency metric" value={run.latency_label} detail={run.kind === "live_probe" ? "Timing observed by the client" : "Measured during model evaluation"}/>
      </div>}
      {run.kind !== "live_probe" && <div className="overview-grid">
        <Tradeoff rows={run.rows} latencyLabel={run.latency_label}/><Distributions rows={run.rows}/>
      </div>}
      <section className="surface"><PanelHeading title="Run comparison" detail={run.methodology}/><ComparisonTable run={run}/></section>
      {!!run.classifiers.length && <ClassifierPanel run={run} key={run.id}/>}
      {run.evaluation_status && <Day5Details run={run}/>}
    </>}
  </>;
}
