import { Activity } from "lucide-react";
import { Link } from "react-router-dom";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";
import { api } from "../lib/api";
import { useResource } from "../lib/resource";
import Architecture from "../Architecture";
import { Empty, Loading, Metric, Notice, PageTitle, PanelHeading, Refresh, RequestTable, Status,
  modelName, ms, number, percent } from "../components";

async function loadOverview(signal: AbortSignal) {
  const [summary, rows, models, cache, health] = await Promise.all([
    api.summary(signal), api.requests(100, 0, signal), api.modelMetrics(signal), api.cache(signal),
    api.health(signal).catch(() => null),
  ]);
  return {summary, rows, models, cache, health};
}

export default function Overview() {
  const {data, error, refresh, loading} = useResource(loadOverview);
  const cacheLookups = data ? data.cache.exact_hits + data.cache.semantic_hits + data.cache.misses : 0;
  const hits = data ? data.cache.exact_hits + data.cache.semantic_hits : 0;
  const resourceRequests = data?.rows.filter(row => row.routing_strategy === "resource_aware").length ?? 0;
  const buckets = new Map<number, {count: number; latency: number}>();
  for (const row of data?.rows ?? []) {
    const bucket = Math.floor(Date.parse(row.timestamp) / 300000) * 300000;
    const aggregate = buckets.get(bucket) ?? {count: 0, latency: 0};
    aggregate.count++;
    aggregate.latency += row.latency_ms;
    buckets.set(bucket, aggregate);
  }
  const points = [...buckets].sort(([a], [b]) => a - b).map(([timestamp, value]) => ({
    timestamp, count: value.count, latency: Number((value.latency / value.count).toFixed(1)),
  }));
  const tick = (value: number) => new Date(value).toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
  return <>
    <PageTitle title="Overview" description="Request activity and inference performance from your local gateway.">
      <Refresh onClick={refresh} loading={loading}/>
    </PageTitle>
    {error && <Notice message={error} retry={refresh}/>}
    {loading && !data && <Loading label="Reading live gateway metrics…"/>}
    {data && <>
      <section className="surface glass metrics" aria-label="Live metrics">
        <Metric label="Total requests" value={number(data.summary.requests)} detail={number(data.summary.successes) + " successful"}/>
        <Metric label="Mean request latency" value={ms(data.summary.mean_success_latency_ms)} detail="Successful requests · gateway time"/>
        <Metric label="New model tokens" value={number(data.summary.total_tokens)}
          detail={data.summary.attempts > data.summary.attempts_with_token_totals ? "Partial · some attempts lack totals" : "Across recorded model attempts"}/>
        <Metric label="Cache hit rate" value={percent(cacheLookups ? hits / cacheLookups : null)}
          detail={cacheLookups ? hits + (hits === 1 ? " hit / " : " hits / ") + cacheLookups + " lookups" : "No eligible cache lookups"}/>
      </section>
      <div className="overview-grid">
        <section className="surface glass trend">
          <PanelHeading title="Request activity" detail="Latest 100 live requests · grouped in five-minute intervals"
            action={<Activity size={17} className="muted"/>}/>
          {points.length > 2 ? <>
            <div className="chart-legend"><span><i/>Mean request latency</span><span><i className="dashed"/>Requests</span></div>
            <div className="chart-area" aria-label="Live request activity by five-minute interval">
              <ResponsiveContainer width="100%" height="100%"><LineChart data={points} margin={{top: 8, right: 4, left: 3, bottom: 0}}>
                <CartesianGrid stroke="var(--line)" vertical={false} strokeDasharray="3 5"/>
                <XAxis dataKey="timestamp" type="number" scale="time" domain={["dataMin", "dataMax"]} tickFormatter={tick}
                  tick={{fill:"var(--muted)", fontSize:12}} minTickGap={30} axisLine={false} tickLine={false}/>
                <YAxis yAxisId="latency" tickFormatter={value => number(value)} width={43} tick={{fill:"var(--muted)", fontSize:12}} axisLine={false} tickLine={false}/>
                <YAxis yAxisId="count" orientation="right" allowDecimals={false} width={25} tick={{fill:"var(--muted)", fontSize:12}} axisLine={false} tickLine={false}/>
                <Tooltip labelFormatter={value => tick(Number(value))} contentStyle={{background:"var(--panel)",borderColor:"var(--line)",borderRadius:6}}
                  itemStyle={{color:"var(--text)"}} labelStyle={{color:"var(--muted)"}} cursor={{stroke:"var(--chrome-dark)"}}
                  formatter={(value, name) => [name === "Latency" ? ms(Number(value)) : number(Number(value)), String(name)]}/>
                <Line yAxisId="latency" name="Latency" type="linear" dataKey="latency" stroke="var(--accent)" strokeWidth={2} dot={{r:3, fill:"var(--accent)"}} isAnimationActive={false}/>
                <Line yAxisId="count" name="Requests" type="linear" dataKey="count" stroke="var(--muted)" strokeDasharray="5 4" dot={{r:3, fill:"var(--panel)"}} isAnimationActive={false}/>
              </LineChart></ResponsiveContainer>
            </div>
          </> : points.length ? <div className="activity-snapshots">{[...points].reverse().map(point =>
            <div className="activity-snapshot" key={point.timestamp}>
              <span className="muted">{tick(point.timestamp)}</span>
              <strong>{number(point.count)} {point.count === 1 ? "request" : "requests"}</strong>
              <span className="tabular">{ms(point.latency)} mean latency</span>
            </div>)}</div> : <Empty kind="activity" title="No request activity yet"><Link to="/playground">Run an inference in Playground</Link> to populate this chart.</Empty>}
        </section>
        <section className="surface utilization">
          <PanelHeading title="Model utilization" detail="Share of recorded inference attempts"/>
          {data.models.length ? <div className="model-bars">{data.models.map(item => {
            const fraction = item.attempts / data.summary.attempts;
            return <div key={item.model}><div className="bar-label"><span>{modelName(item.model)}</span>
              <span className="tabular muted">{number(item.attempts)} · {percent(fraction)}</span></div>
              <div className="bar-track"><span style={{width: percent(fraction)}}/></div></div>;
          })}</div> : <Empty title="No model attempts">Attempt counts will appear after inference.</Empty>}
          <div className="readiness"><div><strong>System readiness</strong><Link className="quiet-link" to="/system">View system</Link></div>
            <Status ok={!!data.health}>{data.health ? "Ollama connected" : "Ollama unavailable"}</Status>
            <Status ok={data.health?.router === "ready"}>{data.health?.router === "ready" ? "Router ready" : "Router readiness unavailable"}</Status>
          </div>
        </section>
      </div>
      <Architecture/>
      <section className="surface"><PanelHeading title="Recent requests" detail={resourceRequests ? "Live application history · " + number(resourceRequests) + " resource-aware in the latest sample" : "Live application history"}
        action={<Link className="button" to="/traces">View routing traces</Link>}/>
        <RequestTable rows={data.rows.slice(0, 6)} compact/>
      </section>
    </>}
  </>;
}
