import { ArrowDown, ArrowRight, Database, Layers3, Server, Waypoints } from "lucide-react";
import { PanelHeading } from "./components";

export default function Architecture() {
  return <section className="surface architecture" aria-label="Static inference architecture">
    <PanelHeading title="Inference architecture" detail="Gateway execution order · system map"/>
    <ol className="architecture-flow">
      <li><Layers3 size={17}/><strong>Request</strong><small>Prompt and options</small></li>
      <li><Waypoints size={17}/><strong>Routing strategy</strong><small>Fixed, manual, or Experimental ML</small></li>
      <li><Database size={17}/><strong>Eligible cache lookup</strong><small>Exact, then semantic if enabled</small></li>
      <li><Server size={17}/><strong>Model attempt</strong><small>Qwen 1.5B · 3B · 7B</small></li>
    </ol>
    <div className="architecture-branches">
      <span><ArrowDown size={14}/> Cache hit skips inference</span>
      <span><ArrowRight size={14}/> Format cascade or operational fallback may add attempts</span>
    </div>
    <div className="architecture-delivery"><Database size={15}/> Persist request and attempt telemetry <ArrowRight size={14}/> Deliver response</div>
  </section>;
}
