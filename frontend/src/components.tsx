import type { ReactNode } from "react";
import { Activity, AlertCircle, ChevronRight, CircleCheck, Database, FileSearch, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import type { RequestRecord, Strategy, CacheStatus } from "./types";

export const unknown = "—";
export const number = (value: number | null | undefined, digits = 0) =>
  value == null ? unknown : value.toLocaleString(undefined, {maximumFractionDigits: digits});
export const ms = (value: number | null | undefined) => value == null ? unknown : number(value, 1) + " ms";
export const percent = (value: number | null | undefined) => value == null ? unknown : number(value * 100, 1) + "%";
export const date = (value: string) => new Date(value).toLocaleString(undefined, {
  month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit",
});
export const strategies: Record<Strategy, string> = {
  resource_aware: "Resource-aware",
  manual: "Manual", ml: "Experimental ML", fixed_3b: "Fixed 3B", day2_reference: "Day 2 reference",
};
export const cacheNames: Record<CacheStatus, string> = {
  bypass: "Bypassed", miss: "Miss", exact_hit: "Exact hit", semantic_hit: "Semantic hit",
};
export const isHit = (status: CacheStatus) => status === "exact_hit" || status === "semantic_hit";
export const modelName = (value: string | null | undefined) =>
  value?.startsWith("qwen2.5:") ? "Qwen " + value.split(":")[1].toUpperCase() : value ?? unknown;

export function PageTitle({title, description, children}: {title: string; description: string; children?: ReactNode}) {
  return <header className="page-title"><div><h1>{title}</h1><p>{description}</p></div>{children}</header>;
}
export function Refresh({onClick, loading}: {onClick: () => void; loading?: boolean}) {
  return <button className="button" onClick={onClick} disabled={loading}><RefreshCw size={15}/> Refresh</button>;
}
export function Status({ok, children}: {ok?: boolean; children: ReactNode}) {
  return <span className="status"><span className={"status-dot " + (ok === undefined ? "" : ok ? "ok" : "bad")}/>{children}</span>;
}
export function Notice({message, retry}: {message: string; retry?: () => void}) {
  return <div className="notice" role="alert"><AlertCircle size={17}/><span>{message}</span>
    {retry && <button className="button" onClick={retry}>Retry</button>}</div>;
}
export function Loading({label = "Loading…"}: {label?: string}) {
  return <div className="loading" role="status">{label}</div>;
}
export function Empty({title, children, kind = "trace"}: {
  title: string; children: ReactNode; kind?: "trace" | "activity" | "cache";
}) {
  const Icon = kind === "activity" ? Activity : kind === "cache" ? Database : FileSearch;
  return <div className="empty"><span className="empty-icon"><Icon size={19}/></span><strong>{title}</strong><div>{children}</div></div>;
}
export function PanelHeading({title, detail, action}: {title: string; detail?: string; action?: ReactNode}) {
  return <div className="panel-heading"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</div>;
}
export function Metric({label, value, detail}: {label: string; value: ReactNode; detail: string}) {
  return <div className="metric"><div className="metric-label">{label}</div><strong>{value}</strong><div className="muted">{detail}</div></div>;
}
export function RequestTable({rows, compact = false, selected}: {rows: RequestRecord[]; compact?: boolean; selected?: string | null}) {
  if (!rows.length) return <Empty title="No matching requests">Try clearing your filters or run an inference in the playground.</Empty>;
  return <div className="table-wrap" tabIndex={0} role="region" aria-label="Request history"><table>
    <thead><tr><th>Request</th><th>Time</th><th>Strategy</th>{!compact && <th>Selected</th>}
      <th>Responded</th><th>Status</th><th className="numeric">Latency</th><th className="numeric">New tokens</th><th>Cache</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.request_id} className={selected === row.request_id ? "selected-row" : undefined}>
      <td><Link className="tabular row-link" aria-current={selected === row.request_id ? "true" : undefined} title={row.request_id} to={"/traces?request=" + encodeURIComponent(row.request_id)}>
        {row.request_id.slice(0, 8)}<ChevronRight size={12}/></Link></td>
      <td className="nowrap muted">{date(row.timestamp)}</td><td className="nowrap">{strategies[row.routing_strategy]}</td>
      {!compact && <td className="nowrap">{modelName(row.selected_model)}</td>}
      <td className="nowrap">{modelName(row.responding_model)}</td>
      <td><Status ok={row.status === "success"}>{row.status === "success" ? "Success" : "Failed"}</Status></td>
      <td className="numeric tabular">{ms(row.latency_ms)}</td>
      <td className="numeric tabular">{number(row.live_total_tokens)}{row.live_token_totals_complete === false ? "*" : ""}</td>
      <td className="nowrap">{cacheNames[row.cache_status]}</td>
    </tr>)}</tbody></table></div>;
}

export function Details({items}: {items: [string, ReactNode][]}) {
  return <dl className="details">{items.map(([key, value]) => <div key={key}>
    <dt>{key}</dt><dd>{value == null || value === "" ? unknown : value}</dd>
  </div>)}</dl>;
}
function DetailGroup({title, children}: {title: string; children: ReactNode}) {
  return <details className="inspector-group"><summary>{title}</summary>{children}</details>;
}

export function RequestDetails({row}: {row: RequestRecord}) {
  const confidence = row.router_confidence == null ? unknown :
    percent(row.router_confidence) + (row.confidence_calibration === "none" ? " · Uncalibrated"
      : row.confidence_calibration ? " · Calibrated" : " · Calibration unavailable");
  return <>
    {isHit(row.cache_status) && <div className="callout"><CircleCheck size={16}/> Cached response. No new model inference occurred.</div>}
    {row.error_message && <Notice message={row.error_message}/>}
    <DetailGroup title="Routing"><Details items={[
      ["Requested model", modelName(row.requested_model)], ["Strategy", strategies[row.routing_strategy]],
      ["Predicted complexity", row.predicted_complexity], ["Classifier confidence", confidence],
      ["Initially selected", modelName(row.selected_model)], ["Responding model", modelName(row.responding_model)],
      ["Routing duration", ms(row.routing_duration_ms)], ["Attempts", number(row.attempt_count)],
    ]}/>{row.routing_explanation && <p className="muted route-explanation">{row.routing_explanation}</p>}</DetailGroup>
    {row.resource && <DetailGroup title="Resource admission"><Details items={[
      ["Inference mode", row.resource.mode], ["ML recommendation", modelName(row.resource.ml_recommendation)],
      ["Requested output limit", number(row.resource.max_output_tokens)],
      ["Effective provider limit", number(row.resource.effective_provider_limit)],
      ["Estimated prompt tokens", number(row.resource.input_token_estimate)],
      ["Remaining output budget", number(row.resource.remaining_budget)],
      ["Queue outcome", row.resource.queue], ["Thermal state", row.resource.hardware?.state],
      ["Post-generation thermal state", row.resource.hardware_after?.state],
      ...Object.entries(row.resource.eligibility ?? {}).map(([model, check]): [string, string] =>
        [modelName(model), check.eligible ? (check.resident ? "Eligible / resident" : "Eligible / load required") : (check.reason ?? unknown).replaceAll("_", " ")]),
    ]}/></DetailGroup>}
    <DetailGroup title="Timing and tokens"><Details items={[
      ["Gateway request latency", ms(row.latency_ms)], ["Model load", ms(row.load_ms)],
      ["Prompt evaluation", ms(row.prompt_eval_ms)], ["Generation", ms(row.generation_ms)],
      ["Generation throughput", row.tokens_per_second == null ? unknown : number(row.tokens_per_second, 1) + " tok/s"],
      ["Final attempt input", number(row.input_tokens)], ["Final attempt output", number(row.output_tokens)],
      ["New tokens across attempts", number(row.live_total_tokens) + (row.live_token_totals_complete === false ? " · Partial" : "")],
      ["Original cached tokens", number(row.cached_original_tokens)],
    ]}/></DetailGroup>
    <DetailGroup title="Cache"><Details items={[
      ["Outcome", cacheNames[row.cache_status]], ["Semantic similarity", number(row.cache_similarity, 3)],
      ["Lookup duration", ms(row.cache_lookup_ms)], ["Embedding duration", ms(row.embedding_duration_ms)],
    ]}/></DetailGroup>
    {!!(row.escalation_reasons.length || row.fallback_reasons.length) && <DetailGroup title="Delivery controls">
      <Details items={[
        ["Quality escalation", row.escalation_reasons.join(" · ")], ["Operational fallback", row.fallback_reasons.join(" · ")],
      ]}/></DetailGroup>}
  </>;
}
