"""Finite activity projection shared by dashboards/exports; no I/O or inference."""
from copy import deepcopy
from ._reports import walk, metrics, evidence_output


def activity(evidence, payload):
    participants=[];messages=[];tools={}
    def visit(node,parent=None):
        meta=node.get("meta") or {}
        current=parent
        if meta.get("kind") in {"agent","system","environment"} and not meta.get("internal"):
            current=node.get("execution_id")
            participants.append({"id":current,"parent_id":parent,"name":meta.get("name"),
                                 "kind":meta.get("kind"),"status":node.get("status"),
                                 "model":node.get("model"),**metrics(node)})
        owner=next((p["name"] for p in reversed(participants) if p["id"]==current),None)
        if node.get("messages") and not any(n.get("messages") for child in node.get("children") or [] for n in walk(child)):
            incoming=meta.get("input")
            if incoming is None:
                incoming=next((m.get("content") for m in node["messages"] if m.get("role")=="user"),None)
            messages.append({"owner":owner or meta.get("agent_name") or meta.get("name"),
                             "execution_id":node.get("execution_id"),"input":incoming,
                             "output":evidence_output(node),"model":node.get("model")})
        for index,event in enumerate(node.get("tool_events") or []):
            key=event.get("id") or (node.get("execution_id"),index)
            result=event.get("output")
            if meta.get("kind")=="tool" and isinstance(result,dict) and set(result)=={"data"}:
                result=result["data"]  # SDK direct-Tool envelope, preserving nested business data.
            elif isinstance(result,dict) and "kind" in result and "data" in result:
                result=result["data"]  # Provider ToolEnvelope.
            tools[key]={"id":event.get("id"),"name":event.get("name"),"owner":owner,
                        "owner_id":current,"input":event.get("input"),"output":result,
                        "ok":event.get("ok"),"error":event.get("error")}
        for child in node.get("children") or []:visit(child,current)
    visit(evidence)
    return deepcopy({"participants":participants,"messages":messages,"tools":list(tools.values()),
                     "skills":payload.get("capabilities") or [],"graphs":payload.get("graph_definitions") or []})
